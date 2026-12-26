"""Provas de articulação com um sinal de teste e legendas de tempo conhecido."""
from contextlib import ExitStack
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'), str(HERE), str(HERE.parent)]
import numpy as np
from PIL import Image
import distribuir
import filme
import labial
import midia
import montagem
import revisao


def plano(**op):
    cfg=dict(nome='Lume',cenas=[filme.Cena(fonte='@apresentador',duracao=1.6,semente=42)],
             voz='midia/teste.wav',inicio_voz=.1,legendas='midia/tempo.srt',fade=0,resolucao='rascunho')
    return filme.Filme(**{**cfg,**op})


class Articulacao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack=ExitStack()
        cls.addClassCleanup(stack.close)
        cls.home=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='travessia-lume-'))).resolve()
        for mod in (filme,midia,montagem):
            stack.enter_context(patch.object(mod,'HOME',cls.home))
        d=cls.home/'midia'
        d.mkdir()
        with wave.open(str(d/'teste.wav'),'wb') as f:
            f.setparams((1,2,16000,0,'NONE',''))
            t=np.arange(24000)/16000
            x=((t>.2)&(t<.65)) | ((t>.85)&(t<1.3))
            sinal=x*(.24*np.sin(2*np.pi*223*t)+.11*np.sin(2*np.pi*446*t))
            f.writeframes((sinal*32767).astype('<i2').tobytes())
        (d/'tempo.srt').write_text('1\n00:00:00,200 --> 00:00:00,650\nPa\n\n'
                                   '2\n00:00:00,850 --> 00:00:01,300\nOu\n', encoding='utf-8')

    def test_visemas(self):
        self.assertEqual(labial.visemas('mamãe!'), ['pbm','a','pbm','a','e'])
        self.assertEqual(labial.visemas('Voz.'), ['fv','o','s'])
        self.assertEqual(labial.visemas('chá'), ['ch','a'])
        with montagem.Pista(plano(),True) as pista:
            pista.frame(.35)
            b=pista.fala.boca
            for t in (.02,.19,.8,.86,1.5,9.):
                self.assertEqual(b(t).abertura,0)
            self.assertGreater(b(.36).energia,.5)
            self.assertEqual(b(.36).visema,'pbm')
            self.assertEqual(b(.36).abertura,0)
            self.assertEqual(b(.53).visema,'a')
            self.assertGreater(b(.53).abertura,.65)
            self.assertEqual(b(1.05).visema,'o')
            self.assertLess(b(1.05).largura,b(.53).largura)

    def test_envoltoria(self):
        fala=labial.Fala(plano(legendas=None),[])
        self.assertGreater(fala.boca(.38).abertura,.5)
        self.assertEqual(fala.boca(.81).abertura,0)
        self.assertGreater(fala.boca(1.14).abertura,.5)
        with self.assertRaises(InterruptedError):
            labial.Fala(plano(),[],lambda:True)

    def test_repouso(self):
        for p in (plano(voz=None),plano(volume_voz=0)):
            fala=labial.Fala(p,[])
            self.assertEqual(fala.boca(.36),labial.Boca())
            self.assertEqual(fala.boca(.59),labial.Boca())

    def test_geometria(self):
        c=plano().cenas[0]
        def gerar(b):
            return labial.quadro(c,.7,.3,640,360,b)
        a=gerar(labial.Boca())
        b=gerar(labial.Boca(1,1,.6,.7,'a'))
        self.assertTrue(np.array_equal(a,gerar(labial.Boca())))
        self.assertGreater(np.count_nonzero(a!=b),900)
        self.assertGreater(float(np.abs(a[160:225,280:360].astype(float)-b[160:225,280:360]).mean()),4.)
        for forma, tamanho in [('vertical',(360,640)),('horizontal',(640,360)),('quadrado',(360,360))]:
            self.assertEqual(Image.open(io.BytesIO(montagem.previa(plano(formato=forma),.6))).size,tamanho)

    def test_relogio_absoluto(self):
        p=plano(cenas=[filme.Cena(fonte='@voo',duracao=.5),filme.Cena(fonte='@apresentador',duracao=1.1)])
        with montagem.Pista(p,True) as pista, patch.object(labial,'quadro',wraps=labial.quadro) as render:
            pista.imagem(1,1)
            t=render.call_args.args[1]
            self.assertAlmostEqual(t,.5+1.5/p.fps)
            self.assertEqual(render.call_args.args[-1].visema,'a')

    def test_exportacao_local(self):
        p=plano()
        with patch.object(distribuir.Equipe,'quadro',side_effect=AssertionError('Envio indevido')):
            resultado=montagem.render(p,lambda *_:None,lambda:False,distribuir=True)
        self.assertEqual(resultado['cache']['gravadas'],0)
        self.assertEqual(resultado['cache']['acertos'],0)
        self.assertEqual(resultado['distribuicao']['remotos'],0)
        self.assertEqual(resultado['distribuicao']['locais'],0)
        self.assertTrue(resultado['audio'])
        self.assertTrue(any('Visemas' in m for m in resultado['metodos']))
        r=revisao.inspecionar(p,resultado['fonte'])
        self.assertFalse(r['erros'],r)
        self.assertGreater(r['metricas']['variacao_media'],.15)


if __name__=='__main__':
    unittest.main(verbosity=2)
