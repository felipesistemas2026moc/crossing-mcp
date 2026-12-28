"""Optional loopback ComfyUI hints. Only the HTTP history can confirm a result."""
from __future__ import annotations

import json
import os
import time
from uuid import uuid4


_LIMIT = 65536


def _open(port, client_id):
    # The audited sync client in websockets 15 rejects handshake redirects.
    # Other versions and installations without this optional package use HTTP.
    import websockets
    if not websockets.__version__.startswith('15.'):
        return None
    from websockets.sync.client import connect
    return connect(f'ws://127.0.0.1:{port}/ws?clientId={client_id}',
                   proxy=None, compression=None, open_timeout=.5, close_timeout=.2,
                   max_size=_LIMIT, max_queue=4)


class Eventos:
    def __init__(self, http):
        self._ws = None
        self.cliente = {}
        if os.getenv('CROSSING_COMFY_EVENTS') != '1' or 'CROSSING_COMFY_SOCKET' in os.environ:
            return
        try:
            port = int(os.getenv('TRAVESSIA_COMFY_PORT', '8188'))
            if (not 1024 <= port <= 65535 or http.trust_env or http.follow_redirects
                    or str(http.base_url) not in (f'http://127.0.0.1:{port}', f'http://127.0.0.1:{port}/')):
                return
            client_id = uuid4().hex
            self._ws = _open(port, client_id)
            if self._ws is not None:
                self.cliente = {'client_id': client_id}
        except Exception:
            # Never retry the prompt or forward a transport exception to a client.
            self.fechar()

    def fechar(self):
        ws, self._ws = self._ws, None
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass

    def esperar(self, job, deadline, cancel, progress):
        # During active event delivery, verify history at least every five seconds.
        # Once disconnected, resume the original one-second HTTP poll interval.
        end = min(deadline, time.monotonic() + (5 if self._ws is not None else 1))
        next_update = 0.
        for _ in range(256):
            if cancel():
                raise InterruptedError('Geração local cancelada.')
            wait = min(.2, end - time.monotonic())
            if wait <= 0:
                return
            if self._ws is None:
                time.sleep(wait)
                continue
            try:
                raw = self._ws.recv(timeout=wait)
            except TimeoutError:
                continue
            except Exception:
                self.fechar()
                return
            if not isinstance(raw, str) or len(raw) > _LIMIT:
                continue
            try:
                event = json.loads(raw)
            except (ValueError, RecursionError):
                continue
            data = event.get('data') if isinstance(event, dict) else None
            if not isinstance(data, dict):
                continue
            client = self.cliente['client_id']
            if data.get('sid', client) != client or data.get('client_id', client) != client:
                continue
            if data.get('prompt_id') != job:
                continue
            kind = event.get('type')
            if (kind in ('execution_success', 'execution_error', 'execution_interrupted')
                    or (kind == 'executing' and 'node' in data and data['node'] is None)):
                self.fechar()
                return
            if kind == 'progress' and time.monotonic() >= next_update:
                done, total = data.get('value'), data.get('max')
                if type(done) is int and type(total) is int and 0 <= done <= total <= 1_000_000 and total:
                    # Per-node progress cannot measure the whole render.
                    progress(.18, f'GPU local, etapa atual {done}/{total}.')
                    next_update = time.monotonic() + .5
        # Bound work on malformed or noisy streams and fall back to history.
        self.fechar()
