"""Testes locais de reaproveitamento sem usar a área de filmes do usuário."""
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]

from PIL import Image
import cache_cenas as modulo
import cosmos
import filme
import midia
import montagem


def cena(fonte='@voo', **op):
    return filme.Cena(fonte=fonte, duracao=.25, **op)


def plano(*cenas, **op):
    return filme.Filme(nome='Teste', cenas=list(cenas), resolucao='rascunho', fade=0, **op)


def exportar(p, usar=True):
    return montagem.render(p, lambda *_: None, lambda: False, reutilizar=usar)


def quadros(p, usar=True):
    h = hashlib.sha256()
    with montagem.Pista(p) as pista, modulo.Cache(pista, usar, lambda: False) as cache:
        pista.cache = cache
        for n in range(pista.frames):
            h.update(pista.frame(n/pista.fps)[0].tobytes())
    return h.digest(), cache.relatorio


class CacheCenas(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.home = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='travessia-cenas-'))).resolve()
        for mod in (filme, midia, montagem):
            stack.enter_context(patch.object(mod, 'HOME', self.home))
        stack.enter_context(patch.dict(os.environ, TRAVESSIA_CACHE_MIB='32'))
        stack.enter_context(patch.object(modulo.assets, 'MODELS', self.home/'modelos-teste'))
        self.midia = self.home/'midia'
        self.midia.mkdir()

    def pasta(self):
        return next(self.home.glob('.cache-cenas-*'))

    def test_exportacoes_e_economia(self):
        p = plano(cena(semente=1), cena(semente=2))
        with patch.object(cosmos, 'quadro', wraps=cosmos.quadro) as gerador:
            a = exportar(p)
            # Three independent draft frames per scene must run even on full cache hits.
            amostras=len(a['controle_visual']['amostras'])
            self.assertEqual(amostras,6)
            self.assertEqual(gerador.call_count-amostras, 12)
            self.assertEqual(a['cache']['gravadas'], 2)
            gerador.reset_mock()
            recarregado, _ = filme.abrir(filme.salvar(p)['projeto'])
            b = exportar(recarregado)
            self.assertEqual(b['cache']['acertos'], 2)
            self.assertEqual(b['cache']['quadros_reutilizados'], 12)
            self.assertEqual(gerador.call_count-amostras, 0)
            self.assertEqual(b['controle_visual']['assinatura'],a['controle_visual']['assinatura'])
            gerador.reset_mock()
            self.assertEqual(filme.recurso(a['fonte']).read_bytes(), filme.recurso(b['fonte']).read_bytes())
            recarregado.cenas[1].semente = 72
            c = exportar(recarregado)
            self.assertEqual(gerador.call_count-amostras, 6)
            self.assertNotEqual(c['controle_visual']['assinatura'],a['controle_visual']['assinatura'])
            self.assertEqual(c['cache']['quadros_reutilizados'], 6)
            self.assertEqual(c['cache']['acertos'], 1)
            print('Chamadas ao gerador para original, repetição e edição de 1 cena:', 12, 0, gerador.call_count-amostras)

    def test_dono_explicito_e_criacao_exclusiva(self):
        p=self.home/'nova'
        modulo._criar_pasta(p)
        modulo._criar_pasta(p)
        modulo._verificar(p,modulo._usuario(),pasta=True)
        arq=p/'dummy'
        with modulo._exclusivo(arq) as stream:stream.write(b'1')
        modulo._verificar(arq,modulo._usuario())
        with self.assertRaises(FileExistsError):modulo._exclusivo(arq)
        self.assertEqual(arq.read_bytes(),b'1')

    def test_composicao(self):
        p = plano(cena('@aneis'), cena('@5'))
        a, _ = quadros(p)
        p.cenas[0].transicao = 'dissolver'
        p.cenas[0].fusao = .125
        p.cenas[0].legenda = 'Legenda nova'
        p.cenas[1].titulo = 'Plano dois'
        p.cor = '#0055CC'
        p.fade = .08
        p.nome = 'Edição'
        b, r = quadros(p)
        self.assertEqual(r['acertos'], 2)
        self.assertEqual(r['quadros_reutilizados'], 12)
        self.assertNotEqual(a, b)
        self.assertEqual(b, quadros(p, False)[0])

    def test_invalida_fonte_por_conteudo(self):
        p = self.midia/'cor.png'
        Image.new('RGB', (80, 64), '#CC2200').save(p, compress_level=0)
        st = p.stat()
        plano1 = plano(cena('midia/cor.png'))
        a, _ = quadros(plano1)
        Image.new('RGB', (80, 64), '#11DD00').save(p, compress_level=0)
        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertEqual(st.st_size, p.stat().st_size)
        b, r = quadros(plano1)
        self.assertNotEqual(a, b)
        self.assertEqual(r['acertos'], 0)
        self.assertEqual(quadros(plano1)[1]['acertos'], 1)

    def test_modelos(self):
        with patch.object(modulo.assets, 'MODELS', self.home):
            c = plano(cena('@5', camadas=True))
            def chave():
                with montagem.Pista(c) as pista, modulo.Cache(pista, True, lambda: False) as cache:
                    return cache._chave(0)
            sem = chave()
            arq = self.home/'u2netp.onnx'
            arq.write_bytes(b'teste1')
            a = chave()
            self.assertNotEqual(sem, a)
            arq.write_bytes(b'teste2')
            self.assertNotEqual(a, chave())

    def test_parametros(self):
        p = plano(cena('@voo'))
        quadros(p)
        self.assertEqual(quadros(p)[1]['acertos'], 1)
        for propriedade, valor in [('look', 'noturno'), ('fps', 30), ('formato', 'vertical'),
                                   ('referencia_cor', '@2')]:
            setattr(p, propriedade, valor)
            self.assertEqual(quadros(p)[1]['acertos'], 0)
        p.cenas[0].luz = 'contraluz'
        self.assertEqual(quadros(p)[1]['acertos'], 0)

    def test_video_corrompido(self):
        base = exportar(plano(cena('@voo')), False)
        p = plano(cena(base['fonte']))
        a, _ = quadros(p)
        self.assertEqual(quadros(p)[1]['acertos'], 1)
        tvc = next(self.pasta().glob('*.tvc'))
        with tvc.open('r+b') as fp:
            fp.seek(-len(modulo.FIM)-6, 2)
            original = fp.read(1)
            fp.seek(-1, 1)
            fp.write(bytes([original[0] ^ 1]))
        b, r = quadros(p)
        self.assertEqual(a, b)
        self.assertEqual(r['falhas'], 1)
        self.assertEqual(r['quadros_reutilizados'], 5)
        self.assertEqual(r['quadros_calculados'], 1)
        self.assertFalse(tvc.exists())

    def test_desligar(self):
        p = plano(cena())
        a = exportar(p, False)
        self.assertFalse(a['cache']['ativo'])
        with patch.dict(os.environ, TRAVESSIA_CACHE_MIB='0'):
            self.assertFalse(quadros(p)[1]['ativo'])
        self.assertFalse(list(self.home.glob('.cache-cenas-*')))

    def test_limite_e_limpeza(self):
        p = plano(cena(semente=3))
        _, r = quadros(p)
        tvc = next(self.pasta().glob('*.tvc'))
        alheio = self.pasta()/('cena-'+'a'*64+'.tvc')
        alheio.write_bytes(b'conteudo alheio')
        outro = self.pasta()/'nao-tocar.txt'
        outro.write_bytes(b'outro arquivo')
        velho = time.time()-modulo.VALIDADE-90
        for arq in (alheio, outro, tvc):
            os.utime(arq, (velho, velho))
        with patch.dict(os.environ, TRAVESSIA_CACHE_MIB='1'):
            _, r = quadros(plano(cena(semente=7), cena(semente=2)))
        self.assertLessEqual(r['bytes_em_disco'], modulo.MIB)
        self.assertGreaterEqual(r['removidas'], 1)
        self.assertFalse(tvc.exists())
        self.assertEqual(alheio.read_bytes(), b'conteudo alheio')
        self.assertEqual(outro.read_bytes(), b'outro arquivo')

    def test_falha_de_escrita(self):
        p = plano(cena())
        with patch.object(modulo.zlib, 'compress', side_effect=OSError('Sem espaço')):
            a, r = quadros(p)
        self.assertEqual(r['falhas'], 1)
        self.assertFalse(list(self.pasta().glob('*.tvc')))
        self.assertEqual(a, quadros(p, False)[0])

    def test_usuario_e_concorrencia(self):
        p = plano(cena())
        a, _ = quadros(p)
        with montagem.Pista(p) as pista, modulo.Cache(pista, True, lambda: False):
            b, r = quadros(p)
            self.assertFalse(r['ativo'])
            self.assertEqual(a, b)
        usuario = modulo._usuario()
        with patch.object(modulo, '_usuario', side_effect=lambda path=None: usuario if path is None else 'estranho'):
            b, r = quadros(p)
            self.assertFalse(r['ativo'])
            self.assertEqual(a, b)

    def test_cancelamento_nao_publica_cena_parcial(self):
        p = plano(cena())
        with montagem.Pista(p) as pista, modulo.Cache(pista, True, lambda: False) as cache:
            pista.cache = cache
            pista.frame(0)
        self.assertFalse(list(self.pasta().glob('*.tvc')))
        self.assertEqual(quadros(p)[1]['acertos'], 0)

    def test_fonte_substituida_durante_montagem(self):
        img = self.midia/'p.png'
        Image.new('RGB', (160, 90), '#112233').save(img)
        p = plano(cena('midia/p.png'))
        with montagem.Pista(p) as pista, modulo.Cache(pista, True, lambda: False) as cache:
            pista.cache = cache
            pista.frame(0)
            Image.new('RGB', (160, 90), '#122334').save(img)
            for n in range(1, pista.frames):
                pista.frame(n/pista.fps)
        self.assertEqual(cache.relatorio['gravadas'], 0)
        self.assertFalse(list(self.pasta().glob('*.tvc')))

    def test_nao_ler_nem_apagar_vinculo(self):
        p = plano(cena())
        a, _ = quadros(p)
        tvc = next(self.pasta().glob('*.tvc'))
        copia = self.midia/'outro'
        os.link(tvc, copia)
        b, r = quadros(p)
        self.assertEqual(a, b)
        self.assertEqual(r['acertos'], 0)
        self.assertTrue(tvc.samefile(copia))


if __name__ == '__main__':
    unittest.main(verbosity=2)
