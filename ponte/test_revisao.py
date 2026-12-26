"""Provas de revisão com imagens, áudio sintético e MP4 em diretório descartável."""
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]
import numpy as np
from PIL import Image
import filme
import midia
import montagem
import revisao


def plano(fonte='midia/foto.png', duracao=1, **op):
    return filme.Filme(nome='Teste de revisão', resolucao='rascunho',
                       cenas=[filme.Cena(fonte=fonte, duracao=duracao)], **op)


class Revisao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        cls.home = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='travessia-revisao-'))).resolve()
        for mod in (filme, midia, montagem):
            stack.enter_context(patch.object(mod, 'HOME', cls.home))
        base = cls.home/'midia'
        base.mkdir()
        Image.new('RGB', (160, 90), '#303438').save(base/'foto.png')
        Image.new('RGB', (640, 360), '#000000').save(base/'preto.png')
        for nome, ganho in [('sinal', .16), ('mudo', 0.)]:
            with wave.open(str(base/(nome+'.wav')), 'wb') as arq:
                arq.setparams((1, 2, 48000, 0, 'NONE', ''))
                onda = np.sin(np.arange(72000)*2*np.pi*282/48000)*ganho*32767
                arq.writeframes(onda.astype('<i2').tobytes())
        (base/'frase.srt').write_text('1\n00:00:00,000 --> 00:00:00,800\nOlá\n\n'
                                      '2\n00:00:00,500 --> 00:00:01,700\nMundo\n', encoding='utf-8')
        (base/'sem.srt').write_text('Legenda quebrada', encoding='utf-8')
        (base/'parcial.srt').write_text('1\n00:00:00,000 --> 00:00:00,200\nVálida\n\n'
                                        '2\n00:00:00,600 --> 00:00:00,300\nInvertida\n', encoding='utf-8')
        (base/'ruim.mp4').write_bytes(b'Arquivo de teste')
        cls.plano_voz = plano('@voo', 1.5, voz='midia/sinal.wav', fade=0)
        cls.mp4 = montagem.render(cls.plano_voz, lambda *_: None, lambda: False)['fonte']

    def test_vozes(self):
        p = plano(voz='midia/sinal.wav', inicio_voz=.25, fade=.25)
        original = p.model_dump()
        antes = set(self.home.rglob('*'))
        novo, r = revisao.analisar(p)
        self.assertEqual(p, novo)
        self.assertIsNot(p.cenas[0], novo.cenas[0])
        self.assertFalse(r['alteracoes'])
        self.assertTrue(any('ultrapassa' in s for s in r['avisos']))
        novo, r = revisao.analisar(p, True)
        self.assertFalse(r['erros'], r)
        self.assertEqual(novo.resumo()['duracao'], 2)
        self.assertEqual(p.model_dump(), original)
        self.assertEqual(len(r['alteracoes']), 1)
        self.assertEqual(set(self.home.rglob('*')), antes)
        self.assertFalse(revisao.analisar(novo, True)[1]['alteracoes'])
        filme.Filme.model_validate(novo.model_dump())

    def test_limites(self):
        for p in (plano('@voo', .5, voz='midia/sinal.wav'),
                  plano(duracao=180, inicio_voz=179.9, voz='midia/sinal.wav'),
                  plano(duracao=.5, voz='midia/sinal.wav', volume_voz=0)):
            novo, r = revisao.analisar(p, True)
            self.assertEqual(novo, p)
            self.assertFalse(r['alteracoes'])
            self.assertTrue(r['avisos'])

    def test_clipe(self):
        p = plano(self.mp4, 2)
        self.assertTrue(revisao.analisar(p)[1]['erros'])
        novo, r = revisao.analisar(p, True)
        self.assertFalse(r['erros'], r)
        self.assertEqual(novo.cenas[0].velocidade, .75)
        self.assertEqual(p.cenas[0].velocidade, 1)
        with montagem.Pista(novo) as pista:
            for n in range(pista.frames):
                pista.frame(n/novo.fps)
        for dur, inicio in ((10, 0), (1, 2)):
            p.cenas[0].duracao, p.cenas[0].inicio = dur, inicio
            novo, r = revisao.analisar(p, True)
            self.assertTrue(r['erros'])
            self.assertEqual(novo, p)

    def test_legendas(self):
        p = plano(legendas='midia/frase.srt')
        p.cenas[0].legenda = 'Outra frase'
        _, r = revisao.analisar(p)
        self.assertFalse(r['erros'])
        for trecho in ('sobreposição', 'simultâneos', 'depois do filme', 'amplia'):
            self.assertTrue(any(trecho in a for a in r['avisos']), r)
        self.assertTrue(revisao.analisar(plano(legendas='midia/sem.srt'))[1]['erros'])

    def test_mixagem(self):
        p = plano(self.mp4, 1.5, voz='midia/sinal.wav', ambiente='midia/sinal.wav', volume_ambiente=1)
        p.cenas[0].som_efeito = 'midia/sinal.wav'
        p.cenas[0].instante_efeito = .75
        _, r = revisao.analisar(p)
        self.assertFalse(r['erros'])
        self.assertGreaterEqual(len(r['avisos']), 3)

    def test_srt_parcial(self):
        p = plano(legendas='midia/parcial.srt')
        novo, r = revisao.analisar(p, True)
        self.assertEqual(novo, p)
        self.assertFalse(r['erros'])
        self.assertTrue(any('intervalo inválido' in a for a in r['avisos']))

    def test_efeito_estendido(self):
        p = plano(voz='midia/sinal.wav', fade=.35)
        p.cenas[0].som_efeito = 'midia/sinal.wav'
        p.cenas[0].instante_efeito = .1
        _, antes = revisao.analisar(p)
        _, depois = revisao.analisar(p, True)
        self.assertTrue(any('corta o fim' in a for a in antes['avisos']))
        self.assertFalse(any('corta o fim' in a for a in depois['avisos']))

    def test_inspecao(self):
        r = revisao.inspecionar(self.plano_voz, self.mp4)
        self.assertFalse(r['erros'], r)
        self.assertEqual(r['amostras'], 3)
        self.assertEqual(r['metricas']['fps'], 24)
        self.assertEqual(len(r['metricas']['quadros']), 3)
        self.assertGreater(r['metricas']['variacao_media'], .1)
        self.assertTrue(-30 < r['metricas']['pico_dbfs'] < -10)
        self.assertAlmostEqual(r['metricas']['duracao_audio'], 1.5, delta=.05)
        json.dumps(r, allow_nan=False)

    def test_artistico(self):
        p = plano('midia/preto.png', .5, voz='midia/mudo.wav', fade=0)
        mp4 = montagem.render(p, lambda *_: None, lambda: False)['fonte']
        r = revisao.inspecionar(p, mp4)
        self.assertFalse(r['erros'], r)
        self.assertTrue(any('escuros' in a for a in r['avisos']))
        self.assertTrue(any('silenciosa' in a for a in r['avisos']))

    def test_falta_som(self):
        p = plano('@voo', .5)
        mp4 = montagem.render(p, lambda *_: None, lambda: False)['fonte']
        self.assertFalse(revisao.inspecionar(p, mp4)['erros'])
        p.voz = 'midia/sinal.wav'
        self.assertTrue(revisao.inspecionar(p, mp4)['erros'])

    def test_defeitos(self):
        p = plano(self.mp4, 1)
        p.fps = 30
        p.formato = 'vertical'
        self.assertGreaterEqual(len(revisao.inspecionar(p, self.mp4)['erros']), 3)
        for fonte in ('midia/ruim.mp4', 'midia/../teste.mp4', 'midia/foto.png'):
            self.assertTrue(revisao.inspecionar(p, fonte)['erros'])
        with self.assertRaises(InterruptedError):
            revisao.inspecionar(p, self.mp4, lambda: True)

    def test_instantes(self):
        for dur in [.1, .2, .5, 11, 32, 180]:
            p = plano('@mundo', dur)
            pontos = revisao._instantes(p)
            self.assertEqual(pontos, sorted(set(pontos)))
            self.assertGreaterEqual(len(pontos), min(3, p.resumo()['quadros']))
            self.assertLessEqual(len(pontos), 8)
            self.assertLess(max(pontos), p.resumo()['quadros'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
