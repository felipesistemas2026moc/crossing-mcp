"""Integração local de duas pontas por pipes, sem SSH, contas ou portas."""
from contextlib import ExitStack, contextmanager
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import uuid
import zlib

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]
import numpy as np
import cosmos
import distribuir as d
import filme
import midia
import montagem


def cena(fonte='@voo', **opcoes):
    return filme.Cena(fonte=fonte, duracao=.5, movimento='orbita', **opcoes)


@contextmanager
def sessao():
    """Cada ponta usa um par stdin/stdout real do SO."""
    with ExitStack() as stack:
        def canal():
            a, b = os.pipe()
            return stack.enter_context(os.fdopen(a, 'rb')), stack.enter_context(os.fdopen(b, 'wb'))
        srv_in, pc_out = canal()
        pc_in, srv_out = canal()
        falhas = []
        sair = threading.Event()

        def servir():
            try:
                d.servidor(srv_in, srv_out, encerrar=sair.is_set)
            except EOFError:
                pass
            except Exception as exc:
                falhas.append(exc)
            finally:
                srv_in.close()
                srv_out.close()

        t = threading.Thread(target=servir, daemon=True)
        t.start()
        try:
            yield pc_in, pc_out
        finally:
            sair.set()
            t.join(7)
            if t.is_alive():
                raise AssertionError('O servidor não liberou o canal.')
            if falhas:
                raise falhas[0]


class Distribuicao(unittest.TestCase):
    def setUp(self):
        self.p = patch.object(d, 'PREFIXO', 'travessia-teste-' + uuid.uuid4().hex + '-')
        self.p.start()
        self.addCleanup(self.p.stop)

    def test_schema(self):
        pedido = d._pedido(cena(titulo='Privado', legenda='Sigilo'), 1, 640, 360, 24)
        self.assertNotIn('Privado', str(pedido))
        self.assertNotIn('Sigilo', str(pedido))
        for mudanca in (dict(fonte='midia/algo'), dict(fonte='@1'), dict(anexo='extra'),
                        dict(w=640000), dict(intensidade=float('nan')), dict(camera=[1]*10),
                        dict(fps=100), dict(movimento='teste'), dict(n=-1), dict(n=12),
                        dict(semente=True), dict(duracao=500), dict(n=0.0)):
            with self.assertRaises(ValueError):
                d._validar(dict(pedido, **mudanca))
        with self.assertRaises(ValueError):
            d._ler(io.BytesIO(b' '*2050+b'{}\n'))

    def test_rgb(self):
        rgb = cosmos.quadro(cena(), .25, 640, 360)
        z = zlib.compress(rgb.tobytes())
        np.testing.assert_array_equal(rgb, d._decodificar(z, 640, 360))
        for corrompido in (z[:-1], z + b'B', zlib.compress(b'\0'*1_000_000)):
            with self.assertRaises(ValueError):
                d._decodificar(corrompido, 640, 360)

    def test_local(self):
        self.assertFalse(d.ativo())
        for ativar in (False, True):
            with d.Equipe(ativar, lambda: False) as equipe:
                a = equipe.quadro(0, cena(), 0, 640, 360, 24)
                np.testing.assert_array_equal(a, cosmos.quadro(cena(), 0, 640, 360))
                self.assertFalse(equipe.relatorio['conectado'])
                self.assertEqual(equipe.relatorio['locais'], 1)

    def test_cancelamento(self):
        with tempfile.TemporaryDirectory(prefix=d.PREFIXO) as tmp:
            p = Path(tmp)
            (p/'ativo').touch()
            with d.Equipe(True, lambda: True) as equipe:
                for n in range(6):
                    equipe.quadro(0, cena(), n, 640, 360, 24)
            self.assertEqual(equipe.relatorio['descartados'], 3)
            self.assertEqual(equipe.relatorio['locais'], 6)
            self.assertFalse(list(p.glob('lote-*')))
            os.utime(p/'ativo', (0, 0))
            self.assertFalse(d.ativo())

    def test_prova(self):
        with sessao() as (entrada, saida):
            r = d.cliente(entrada, saida, teste=True)
        self.assertEqual((r['locais'], r['remotos'], r['descartados']), (6, 6, 0))

    def test_processo(self):
        cmd = [sys.executable, '-I', '-B', str(HERE/'distribuir.py'), '--servidor']
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as processo:
            try:
                r = d.cliente(processo.stdout, processo.stdin, teste=True)
                self.assertEqual(processo.wait(timeout=6), 0)
                self.assertEqual((r['locais'], r['remotos']), (6, 6))
            finally:
                if processo.poll() is None:
                    processo.terminate()

    def test_retomada(self):
        with tempfile.TemporaryDirectory(prefix=d.PREFIXO) as tmp:
            p = Path(tmp)
            (p/'ativo').touch()
            c = cena()
            with d.Equipe(True, lambda: False) as equipe:
                equipe.quadro(0, c, 0, 640, 360, 24)
                alvo = equipe.pendentes[0, 3]
                alvo.with_suffix('.rgb').write_bytes(b'quadro quebrado')
                a = equipe.quadro(0, c, 3, 640, 360, 24)
                np.testing.assert_array_equal(a, cosmos.quadro(c, 3/24, 640, 360))
                self.assertIsNone(equipe.pasta)
                self.assertEqual(equipe.relatorio['descartados'], 3)
            self.assertFalse(list(p.glob('lote-*')))

    def test_exportar(self):
        with tempfile.TemporaryDirectory(prefix='travessia-equipe-') as tmp, ExitStack() as stack:
            for modulo in (filme, midia, montagem):
                stack.enter_context(patch.object(modulo, 'HOME', Path(tmp).resolve()))
            with sessao() as (entrada, saida):
                erros = []
                def cooperar():
                    try:
                        d.cliente(entrada, saida)
                    except Exception as exc:
                        erros.append(exc)
                t = threading.Thread(target=cooperar, daemon=True)
                t.start()
                limite = time.monotonic() + 3
                while not d.ativo() and time.monotonic() < limite:
                    time.sleep(.01)
                self.assertTrue(d.ativo())
                filme3d = filme.Filme(nome='Teste', resolucao='rascunho', look='cinema',
                    cenas=[cena('@mundo', luz='dourada', transicao='dissolver', fusao=.125),
                           cena('@aneis'), cena()])
                r = montagem.render(filme3d, lambda *args: None, lambda: False, distribuir=True)
                self.assertEqual(r['quadros'], 33)
                self.assertEqual(midia.sondar(filme.recurso(r['fonte']))['altura'], 360)
                contagem = r['distribuicao']
                self.assertGreater(contagem['remotos'], 0)
                self.assertGreater(contagem['locais'], 0)
                self.assertEqual(contagem['remotos'] + contagem['locais'], 36)
                print('MP4 validado', contagem)
            t.join(3)
            self.assertEqual(erros, [])
            self.assertFalse(t.is_alive())
            self.assertFalse(d.ativo())


if __name__ == '__main__':
    unittest.main(verbosity=2)
