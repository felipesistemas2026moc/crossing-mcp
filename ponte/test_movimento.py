"""Medições repetíveis em MP4 sintéticos, isolados da biblioteca."""
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import cv2 as cv
import numpy as np
import cinema
import filme
import midia
import montagem
import movimento


def clipe(pasta,tipo):
    rng=np.random.default_rng(47)
    textura=cv.GaussianBlur(rng.integers(0,256,(180,320),dtype=np.uint8),(5,5),1.2)
    y,x=np.mgrid[:180,:320].astype(np.float32)
    quadros=[]
    for n in range(36):
        dx={'parado':0,'tremor':2.2*(-1)**n,'pan':n*.85,
            'elastico':np.sin(y*.052+n*1.85)*4.5}[tipo]
        im=cv.remap(textura,x+dx,y,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT_101)
        quadros.append(im.tobytes())
    cmd=midia.BASE+['-f','rawvideo','-pix_fmt','gray','-s','320x180','-r','24','-i','pipe:0',
                    '-an','-c:v','libx264','-threads','2','-crf','11','-pix_fmt','yuv420p',
                    str(pasta/(tipo+'.mp4'))]
    subprocess.run(cmd,input=b''.join(quadros),check=True,timeout=35,creationflags=midia.FLAGS)


def plano(*nomes):
    return filme.Filme(nome='Teste',resolucao='rascunho',fade=0,cenas=[
        filme.Cena(fonte='midia/'+n+'.mp4',duracao=1.5) for n in nomes])


class Movimento(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack=ExitStack()
        cls.addClassCleanup(stack.close)
        cls.home=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='travessia-movimento-'))).resolve()
        for mod in (filme,midia,montagem):
            stack.enter_context(patch.object(mod,'HOME',cls.home))
        pasta=cls.home/'midia'
        pasta.mkdir()
        for tipo in ('parado','pan','tremor','elastico'):
            clipe(pasta,tipo)

    def test_temporal(self):
        p=plano('pan','parado','tremor','elastico')
        progresso=[]
        r=movimento.analisar(p,progress=lambda x,s:progresso.append(x))
        json.dumps(r,allow_nan=False)
        pan,parado,tremor,elastico=r['cenas']
        self.assertFalse(pan['tremor'],pan)
        self.assertGreater(parado['travamento_s'],1.3)
        self.assertTrue(tremor['estabilizavel'],tremor)
        self.assertTrue(elastico['deformacao'],elastico)
        self.assertFalse(elastico['estabilizavel'])
        self.assertEqual(tremor['cadencias_quadros'],[1,3])
        self.assertEqual(progresso[-1],1)
        self.assertEqual(progresso,sorted(progresso))
        novo=movimento.corrigir(p,r)
        self.assertFalse(any(c.estabilizar for c in p.cenas))
        self.assertEqual([c.estabilizar for c in novo.cenas],[False,False,True,False])

    def test_medicao_pos_render(self):
        p=plano('tremor')
        r=movimento.analisar(p)
        estabilizado=movimento.corrigir(p,r)
        saida=montagem.render(estabilizado,lambda *_:None,lambda:False)
        self.assertTrue(any('Estabilização' in m for m in saida['metodos']))
        verificar=plano('tremor')
        verificar.cenas[0].fonte=saida['fonte']
        depois=movimento.analisar(verificar)
        a,b=r['cenas'][0]['tremor_pct'],depois['cenas'][0]['tremor_pct']
        self.assertLess(b,a*.45)
        print('Deslocamento relativo antes/depois da exportação',a,b)
        self.assertEqual(saida['quadros'],36)

    def test_recusa(self):
        p=plano('tremor')
        r=movimento.analisar(p)
        p.cenas[0].ajuste='conter'
        self.assertFalse(movimento.corrigir(p,r).cenas[0].estabilizar)
        self.assertFalse(movimento.analisar(p)['cenas'][0]['estabilizavel'])
        self.assertIsNone(movimento.trajetoria(p.cenas[0],640,360,24,36,lambda:False))
        p=plano('pan')
        self.assertIsNone(movimento.trajetoria(p.cenas[0],640,360,24,36,lambda:False))

    def test_cancelamento(self):
        with self.assertRaises(InterruptedError):
            movimento.analisar(plano('tremor'),lambda:True)
        self.assertEqual(len(movimento._janelas(1440,24)),3)
        self.assertEqual(movimento._janelas(1440,24)[-1][0]+movimento._janelas(1440,24)[-1][1],1440)

    def test_acabamento(self):
        for valor in (0,255):
            im=np.full((96,128,3),valor,np.uint8)
            self.assertTrue(np.array_equal(cinema.acabamento(im),im))
        im=np.full((160,240,3),64,np.uint8)
        mascara=np.zeros(im.shape[:2],np.float32)
        mascara[:,100:140]=1
        a=cinema.acabamento(im)
        b=cinema.acabamento(im,'dourada',mascara)
        self.assertGreater(float(a.mean()),float(im.mean()))
        self.assertGreater(float(np.mean(np.abs(a.astype(float)-b))),.5)
        p=filme.Filme(nome='Foto',cenas=[filme.Cena(fonte='@5',duracao=.5,acabamento=True)])
        with montagem.Pista(p,True) as pista:
            pixels=pista.frame(.2)[0]
            self.assertEqual(pixels.shape,(360,640,3))
            self.assertIn('Sombras por profundidade',pista.methods)


if __name__=='__main__':
    unittest.main(verbosity=2)
