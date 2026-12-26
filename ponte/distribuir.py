"""Cooperação opt-in. Somente quadros RGB de geradores nativos passam pelo SSH."""
from __future__ import annotations

from contextlib import suppress
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import uuid
import zlib

HERE = Path(__file__).resolve().parent
if __name__ == '__main__':
    sys.path[:0] = [str(HERE / '.deps'), str(HERE), str(HERE.parent)]

import numpy as np
import cosmos

SSH = ('ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
       '-o', 'ClearAllForwardings=yes', '-o', 'ForwardAgent=no',
       '-o', 'ConnectTimeout=10', '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=2',
       'travessia-host', 'sh', 'travessia/ponte/iniciar.sh', 'colaborador')
PREFIXO = 'travessia-pc-' + hashlib.sha256(str(HERE).encode()).hexdigest()[:12] + '-'
RES = {(x, y) for w, h in ((640, 360), (1280, 720), (1920, 1080), (3840, 2160))
       for x, y in ((w, h), (h, w), (h, h))}
MOVIMENTOS = ('manual', 'aproximar', 'afastar', 'lateral', 'orbita', 'foco')
CAMPOS = ('fonte', 'duracao', 'intensidade', 'semente', 'camera', 'movimento')
ERROS = (OSError, ValueError, TypeError, OverflowError, RecursionError, zlib.error)


def _versao():
    digest = hashlib.sha256(b'Travessia-RGB-1')
    for caminho in (HERE/'cosmos.py', HERE/'cinema.py', HERE.parent/'desktop'/'engine_fx.py'):
        digest.update(caminho.read_bytes().replace(b'\r\n', b'\n'))
    return digest.hexdigest()[:24]


def _exigir(condicao):
    if not condicao:
        raise ValueError('Mensagem inválida ou versões do motor incompatíveis.')


def _validar(j):
    """Contrato fechado nos dois lados. Não existe operação de arquivo ou comando."""
    _exigir(type(j) is dict and set(j) == {*CAMPOS, 'n', 'w', 'h', 'fps'})
    _exigir(j['fonte'] in ('@aneis', '@mundo', '@voo') and j['movimento'] in MOVIMENTOS)
    _exigir(all(type(j[k]) is int for k in ('n', 'w', 'h', 'fps', 'semente')))
    _exigir((j['w'], j['h']) in RES and j['fps'] in (24, 25, 30, 50, 60))
    _exigir(0 <= j['semente'] < 2**31)
    _exigir(type(j['duracao']) in (float, int) and .1 <= j['duracao'] <= 180)
    _exigir(0 <= j['n'] < round(j['duracao'] * j['fps']))
    _exigir(type(j['intensidade']) in (float, int) and 0 <= j['intensidade'] <= 2)
    _exigir(type(j['camera']) is list and len(j['camera']) == 8)
    limites = [(0, 1)] * 4 + [(.15, 1.8)] * 2 + [(-180, 180)] * 2
    for x, (a, b) in zip(j['camera'], limites):
        _exigir(type(x) in (float, int) and a <= x <= b)
    return j


def _pedido(c, n, w, h, fps):
    j = {k: getattr(c, k) for k in CAMPOS}
    j.update(camera=list(c.camera), n=n, w=w, h=h, fps=fps)
    return _validar(j)


def _json(obj):
    return json.dumps(obj, separators=(',', ':'), allow_nan=False).encode('ascii') + b'\n'


def _ler(stream):
    linha = stream.readline(2049)
    if not linha:
        raise EOFError('Canal SSH encerrado.')
    _exigir(len(linha) <= 2048 and linha.endswith(b'\n'))
    j = json.loads(linha)
    _exigir(type(j) is dict)
    return j


def _enviar(stream, obj, bloco=b''):
    stream.write(_json(obj))
    if bloco:
        stream.write(bloco)
    stream.flush()


def _decodificar(bloco, w, h):
    tamanho = 3*w*h
    descompressor = zlib.decompressobj()
    rgb = descompressor.decompress(bloco, tamanho + 1)
    _exigir(len(rgb) == tamanho and descompressor.eof and not descompressor.unused_data)
    return np.frombuffer(rgb, np.uint8).reshape(h, w, 3)


def _privado(p):
    info = p.lstat()
    return stat.S_ISDIR(info.st_mode) and (os.name == 'nt' or (
        info.st_uid == os.getuid() and info.st_mode & 0o077 == 0))


def _vivo(p):
    try:
        return _privado(p) and -1 <= time.time() - (p/'ativo').lstat().st_mtime < 15
    except OSError:
        return False


def _localizar():
    with suppress(OSError):
        for p in Path(tempfile.gettempdir()).glob(PREFIXO+'*'):
            if _vivo(p):
                return p
    return None


def ativo():
    return _localizar() is not None


def _publicar(p, dados):
    tmp = p.with_suffix('.parte')
    try:
        with tmp.open('xb') as arquivo:
            arquivo.write(dados)
        tmp.replace(p)
    finally:
        with suppress(OSError):
            tmp.unlink()


class Equipe:
    """Antecipa a segunda metade de blocos curtos enquanto o servidor calcula a primeira."""
    def __init__(self, solicitado, cancelar, *, destino=None, teste=False):
        self.relatorio = dict(solicitado=bool(solicitado), conectado=False, remotos=0,
                              locais=0, descartados=0, motivo='Desativado')
        self.cancelar = cancelar
        self.destino = destino
        self.teste = teste
        self.pendentes = {}
        self.pasta = None
        self.seq = self.falhas = 0
        self.custo = None

    def __enter__(self):
        if self.relatorio['solicitado']:
            self.destino = self.destino or _localizar()
            self.relatorio['motivo'] = 'Nenhum PC conectado'
            if self.destino and _vivo(self.destino):
                try:
                    self.pasta = tempfile.TemporaryDirectory(prefix='lote-', dir=self.destino,
                                                             ignore_cleanup_errors=True)
                    self.relatorio.update(conectado=True, motivo='PC disponível')
                except OSError:
                    self.relatorio['motivo'] = 'Fila indisponível'
        return self

    def __exit__(self, *args):
        self._fechar()

    def _fechar(self):
        self.relatorio['descartados'] += len(self.pendentes)
        self.pendentes.clear()
        if self.pasta:
            with suppress(OSError):
                self.pasta.cleanup()
            self.pasta = None

    def _agendar(self, i, c, n, w, h, fps):
        limite = 2 if w*h > 3_000_000 else 3
        if n % (2*limite):
            return
        _exigir(_vivo(self.destino))
        fim = min(n + 2*limite, round(c.duracao*fps))
        for alvo in range(n+limite, fim):
            if len(self.pendentes) >= limite:
                break
            j = _pedido(c, alvo, w, h, fps)
            self.seq += 1
            chave = f'{self.seq:08x}' + uuid.uuid4().hex[:24]
            p = Path(self.pasta.name) / (chave+'.pedido')
            _publicar(p, _json(j))
            self.pendentes[i, alvo] = p

    def _receber(self, p, w, h):
        pronto = p.with_suffix('.rgb')
        # Primeiro bloco pode demandar aquecimento de texturas. Depois disso, não
        # esperar mais que uma fração do custo medido para gerar o quadro aqui.
        espera = .45 if not self.relatorio['remotos'] else min(.16, max(.012, .55*(self.custo or .04)))
        limite = time.monotonic() + (5 if self.teste else espera)
        try:
            while not pronto.is_file():
                if time.monotonic() >= limite or self.cancelar() or not p.parent.exists():
                    return None
                time.sleep(.004)
            with pronto.open('rb') as arquivo:
                return _decodificar(arquivo.read(3*w*h + 32768), w, h)
        finally:
            for arq in (p, pronto):
                with suppress(OSError):
                    arq.unlink()

    def quadro(self, i, c, n, w, h, fps):
        if self.pasta:
            try:
                self._agendar(i, c, n, w, h, fps)
                p = self.pendentes.pop((i, n), None)
                if p:
                    try:
                        rgb = self._receber(p, w, h)
                    except ERROS:
                        self.relatorio['descartados'] += 1
                        raise
                    if rgb is not None:
                        self.falhas = 0
                        self.relatorio['remotos'] += 1
                        self.relatorio['motivo'] = 'Cooperação ativa'
                        return rgb
                    self.relatorio['descartados'] += 1
                    self.falhas += 1
                    if self.falhas >= 3:
                        self.relatorio['motivo'] = 'PC atrasado, retomada local'
                        self._fechar()
            except ERROS:
                self.relatorio['motivo'] = 'Canal interrompido ou quadro inválido, retomada local'
                self._fechar()
        self.relatorio['locais'] += 1
        if not self.pasta:
            return cosmos.quadro(c, n/fps, w, h)
        inicio = time.monotonic()
        pixels = cosmos.quadro(c, n/fps, w, h)
        custo = time.monotonic() - inicio
        self.custo = custo if self.custo is None else .65*self.custo + .35*custo
        return pixels


def _prova(destino, resultado):
    c = SimpleNamespace(fonte='@voo', duracao=.5, semente=42, movimento='orbita',
                        camera=(.5, .5, .5, .5, 1, .82, 0, 0), intensidade=1.)
    with Equipe(True, lambda: False, destino=destino, teste=True) as equipe:
        for n in range(12):
            rgb = equipe.quadro(0, c, n, 640, 360, 24)
            _exigir(rgb.shape == (360, 640, 3) and rgb.max() > rgb.min())
    resultado.update(equipe.relatorio)


def _trabalho(destino, entrada, saida):
    for p in sorted(destino.glob('lote-*/*.pedido')):
        if not re.fullmatch('[0-9a-f]{32}', p.stem):
            continue
        try:
            if not _privado(p.parent) or not stat.S_ISREG(p.lstat().st_mode):
                continue
            with p.open('rb') as arquivo:
                j = _validar(_ler(arquivo))
        except FileNotFoundError:
            continue
        _enviar(saida, {'quadro': j})
        cab = _ler(entrada)
        _exigir(set(cab) == {'bytes'} and type(cab['bytes']) is int)
        _exigir(0 < cab['bytes'] <= j['w']*j['h']*3 + 32768)
        bloco = entrada.read(cab['bytes'])
        _exigir(len(bloco) == cab['bytes'])
        # O produtor pode ter cancelado ou assumido o quadro enquanto o PC trabalhava.
        with suppress(FileNotFoundError, PermissionError):
            if p.exists():
                _publicar(p.with_suffix('.rgb'), bloco)
                p.unlink(missing_ok=True)
        return True
    return False


def servidor(entrada, saida, *, encerrar=None, renovar=None):
    if renovar:
        renovar()
    ola = _ler(entrada)
    _exigir(set(ola) == {'motor', 'teste'} and ola['motor'] == _versao() and type(ola['teste']) is bool)
    prefixo = 'travessia-prova-' if ola['teste'] else PREFIXO
    with tempfile.TemporaryDirectory(prefix=prefixo, ignore_cleanup_errors=True) as d:
        destino = Path(d)
        _enviar(saida, {'pronto': True})
        (destino/'ativo').touch()
        prova, resultado = None, {}
        if ola['teste']:
            prova = threading.Thread(target=_prova, args=(destino, resultado), daemon=True)
            prova.start()
        ultimo = pulso = time.monotonic()
        while time.monotonic() - ultimo < 600:
            if renovar:
                renovar()
            if encerrar and encerrar():
                break
            if prova and not prova.is_alive():
                prova.join()
                break
            if _trabalho(destino, entrada, saida):
                ultimo = pulso = time.monotonic()
                (destino/'ativo').touch()
            elif time.monotonic() - pulso > 4:
                _enviar(saida, {'ping': True})
                _exigir(_ler(entrada) == {'pong': True})
                pulso = time.monotonic()
                (destino/'ativo').touch()
            else:
                time.sleep(.012 if time.monotonic() - ultimo < 1 else .08)
        _enviar(saida, {'fim': resultado})


def cliente(entrada, saida, teste=False):
    _enviar(saida, {'motor': _versao(), 'teste': teste})
    _exigir(_ler(entrada) == {'pronto': True})
    if not teste:
        print('PC disponível. Ctrl+C encerra. Saída automática após 10 min sem tarefas.', flush=True)
    total = 0
    while True:
        msg = _ler(entrada)
        if msg == {'ping': True}:
            _enviar(saida, {'pong': True})
        elif set(msg) == {'fim'}:
            r = msg['fim']
            if teste:
                _exigir(type(r) is dict and 0 < r.get('remotos', 0) <= total
                        and r['locais'] > 0 and r['locais'] + r['remotos'] == 12)
            return r
        else:
            _exigir(set(msg) == {'quadro'})
            j = _validar(msg['quadro'])
            c = SimpleNamespace(**{k: j[k] for k in CAMPOS})
            rgb = cosmos.quadro(c, j['n']/j['fps'], j['w'], j['h'])
            bloco = zlib.compress(np.ascontiguousarray(rgb), 1)
            _enviar(saida, {'bytes': len(bloco)}, bloco)
            del rgb, bloco
            total += 1
            if not teste and (total == 1 or total % 12 == 0):
                print(f'Quadros enviados pelo PC: {total}', flush=True)


def main(args):
    import cv2 as cv
    cv.setNumThreads(min(4, max(1, (os.cpu_count() or 2)//2)))
    if args == ['--servidor']:
        # O servidor Linux é um processo dedicado à sessão SSH. Um canal mudo
        # não pode deixar a leitura bloqueada para sempre com a fila aberta.
        renovar = None
        if os.name == 'posix':
            import signal
            def desligar(*_):
                raise TimeoutError('Sessão interrompida ou sem resposta.')
            def renovar():
                signal.alarm(60)
            for sig in (signal.SIGALRM, signal.SIGHUP, signal.SIGTERM):
                signal.signal(sig, desligar)
        try:
            servidor(sys.stdin.buffer, sys.stdout.buffer, renovar=renovar)
        finally:
            if renovar:
                signal.alarm(0)
        return
    _exigir(args in ([], ['--testar']))
    with subprocess.Popen(SSH, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            resultado = cliente(proc.stdout, proc.stdin, bool(args))
            if args:
                print(json.dumps(resultado, ensure_ascii=True))
        finally:
            with suppress(OSError):
                proc.stdin.close()
            proc.stdout.close()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.terminate()
        _exigir(proc.returncode == 0)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        print('Participação encerrada.', file=sys.stderr)
    except ERROS + (EOFError,) as erro:
        print(f'Não foi possível cooperar. Confira o SSH e a versão do motor. {erro}', file=sys.stderr)
        sys.exit(1)
