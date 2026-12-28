"""Optional ComfyUI events over mock transports only. No socket or GPU required."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / '.deps'), str(HERE), str(HERE.parent)]

import httpx
import eventos_comfy as ev
import neural


def _message(kind, job='a1', **data):
    return json.dumps({'type': kind, 'data': dict(prompt_id=job, **data)})


class Events(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, CROSSING_COMFY_EVENTS='1', TRAVESSIA_COMFY_PORT='8310')
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop('CROSSING_COMFY_SOCKET', None)
        self.ws = MagicMock()
        self.progress = MagicMock()
        self.prompts = []
        self.queue = []
        self.history = 0
        self.defer = 0
        self.error = False
        self.http = httpx.Client(base_url='http://127.0.0.1:8310', trust_env=False,
                                 transport=httpx.MockTransport(self._reply))
        self.addCleanup(self.http.close)

    def _reply(self, req):
        if req.url.path == '/prompt':
            self.prompts.append(json.loads(req.content))
            return httpx.Response(200, json={'prompt_id': 'a1'})
        if req.url.path == '/history/a1':
            self.history += 1
            if self.history <= self.defer:
                return httpx.Response(200, json={})
            result = {'status': {'status_str': 'error'}} if self.error else {'outputs': {'7': 'verified'}}
            return httpx.Response(200, json={'a1': result})
        if req.url.path == '/queue':
            self.queue.append(json.loads(req.content))
            return httpx.Response(200)
        self.fail('Unexpected route')

    def _run(self, cancel=lambda: False):
        return neural._aguardar(self.http, dict(grafo={}, saida='7'), self.progress, cancel)

    def test_off_by_default_and_only_matching_loopback(self):
        with patch.object(ev, '_open') as connect:
            del os.environ['CROSSING_COMFY_EVENTS']
            self.assertEqual(self._run(), 'verified')
            self.assertEqual(self.prompts, [{'prompt': {}}])
            os.environ['CROSSING_COMFY_EVENTS'] = '1'
            blocked = [dict(base_url='http://127.0.0.1:8188'), dict(base_url='http://localhost:8310'),
                       dict(base_url='http://127.0.0.1:8310/api'), dict(trust_env=True),
                       dict(follow_redirects=True)]
            for changes in blocked:
                config = dict(base_url=self.http.base_url, trust_env=False, follow_redirects=False)
                config.update(changes)
                ev.Eventos(SimpleNamespace(**config))
            os.environ['CROSSING_COMFY_SOCKET'] = '/example.sock'
            ev.Eventos(self.http)
            connect.assert_not_called()

    def test_filtered_progress_and_http_confirmation(self):
        self.defer = 1
        self.ws.recv.side_effect = [
            b'preview', 'not JSON', ' ' * 65536 + _message('execution_success'),
            _message('execution_success', job='b2'), _message('execution_success', client_id='other'),
            _message('progress', max=4, value=8), _message('progress', max=4, value=2),
            _message('executing', node=None)]
        connect = MagicMock(return_value=self.ws)
        fake = {'websockets': SimpleNamespace(__version__='15.0.1'),
                'websockets.sync.client': SimpleNamespace(connect=connect)}
        with patch.dict(sys.modules, fake):
            self.assertEqual(self._run(), 'verified')
        self.assertEqual(len(self.prompts), 1)
        client = self.prompts[0]['client_id']
        self.assertRegex(client, '^[0-9a-f]{32}$')
        self.assertEqual(connect.call_args.args, (f'ws://127.0.0.1:8310/ws?clientId={client}',))
        opts = connect.call_args.kwargs
        self.assertIsNone(opts['proxy'])
        self.assertEqual(opts['max_size'], 65536)
        self.assertLessEqual(opts['open_timeout'], .5)
        self.assertEqual(self.history, 2)
        self.assertEqual(self.ws.recv.call_count, 8)
        self.progress.assert_called_with(.18, 'GPU local, etapa atual 2/4.')
        self.ws.close.assert_called_once_with()

    def test_missing_package_and_failed_handshake(self):
        with patch.dict(sys.modules, {'websockets': None}):
            self.assertEqual(self._run(), 'verified')
        with patch.object(ev, '_open', side_effect=OSError):
            self.assertEqual(self._run(), 'verified')
        self.assertEqual(self.prompts, [{'prompt': {}}] * 2)

    def test_disconnect_no_resubmission(self):
        self.defer = 1
        self.ws.recv.side_effect = OSError
        with patch.object(ev, '_open', return_value=self.ws):
            self.assertEqual(self._run(), 'verified')
        self.assertEqual(len(self.prompts), 1)
        self.assertEqual(self.history, 2)
        self.ws.close.assert_called_once_with()

    def test_socket_cannot_override_http_error(self):
        self.error = True
        self.defer = 1
        self.ws.recv.return_value = _message('execution_success')
        with patch.object(ev, '_open', return_value=self.ws), self.assertRaises(ValueError):
            self._run()
        self.assertEqual(len(self.prompts), 1)
        self.assertEqual(self.history, 2)

    def test_timeout_allows_cancellation_of_this_job(self):
        self.defer = 1
        self.ws.recv.side_effect = TimeoutError
        with patch.object(ev, '_open', return_value=self.ws), self.assertRaises(InterruptedError):
            self._run(lambda: self.ws.recv.called)
        self.assertLessEqual(self.ws.recv.call_args.kwargs['timeout'], .2)
        self.assertEqual(self.queue, [{'delete': ['a1']}])
        self.ws.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
