"""Testes locais da geometria articulada. Todos os quadros ficam em memória."""
from math import atan2
from pathlib import Path
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE)]

import cv2 as cv
import numpy as np
from PIL import Image
from corpo_acao import desenhar


FUNDO=(123,157,201)


def exemplo():
    # Pose de corrida. Todos os pontos são centros em pixels, inclusive as mãos.
    p=dict(s=520.,quadril=(379.1,341.7),peito=(442.4,228.8),cabeca=(491.2,163.5),
           ombro=(422.,247.),cotovelo=(349.,280.),mao=(302.,214.),
           ombro2=(466.,230.),cotovelo2=(505.,295.),mao2=(578.,264.),
           joelho=(488.,404.),tornozelo=(504.,528.),ponta=(558.,545.),
           joelho2=(303.,439.),tornozelo2=(195.,376.),ponta2=(194.,434.),
           rosto=.12)
    p['angulo']=atan2(p['peito'][0]-p['quadril'][0],p['quadril'][1]-p['peito'][1])
    return p


def quadro(p=None,t=.5,vento=.6,forca=.28):
    tela=Image.new('RGB',(760,600),FUNDO)
    desenhar(tela,p or exemplo(),t,vento,forca)
    return np.asarray(tela)


class CorpoAcao(unittest.TestCase):
    def test_centros_e_silhueta(self):
        p=exemplo()
        original=p.copy()
        img=quadro(p)
        self.assertEqual(p,original)
        mascara=np.any(img!=FUNDO,axis=2).astype('uint8')
        self.assertEqual(mascara[0].sum(),0)
        self.assertEqual(mascara[-1].sum(),0)
        self.assertGreater(mascara.sum(),30000)
        for nome,pos in p.items():
            if isinstance(pos,tuple):
                x,y=map(round,pos)
                self.assertTrue(mascara[y,x],nome)
        _,_,areas,_=cv.connectedComponentsWithStats(mascara)
        self.assertEqual(np.count_nonzero(areas[1:,cv.CC_STAT_AREA]>14),1)

    def test_repetibilidade_e_tempo(self):
        a=quadro(t=.41)
        b=quadro(t=.73)
        self.assertTrue(np.array_equal(a,quadro(t=.41)))
        self.assertGreater(np.count_nonzero(a[:235,:385]!=b[:235,:385]),5000)
        self.assertGreater(np.count_nonzero(a[70:196,346:508]!=b[70:196,346:508]),400)
        self.assertTrue(np.array_equal(a[400:],b[400:]))

    def test_vento_e_forca(self):
        a=quadro(vento=0,forca=0)
        b=quadro(vento=1,forca=0)
        c=quadro(vento=1,forca=1)
        self.assertGreater(np.count_nonzero(a[:240]!=b[:240]),9000)
        self.assertGreater(np.count_nonzero(b[123:195,490:550]!=c[123:195,490:550]),120)
        self.assertTrue(np.array_equal(a[395:],c[395:]))
        self.assertTrue(np.array_equal(c,quadro(vento=1.5,forca=1.1)))

    def test_punho_articulado(self):
        p=exemplo()
        a=quadro(p)
        p['mao']=(280.,322.)
        b=quadro(p)
        self.assertGreater(np.count_nonzero(a[233:361,241:366]!=b[233:361,241:366]),5000)
        self.assertTrue(np.array_equal(a[:,400:],b[:,400:]))
        self.assertTrue(np.any(b[322,280]!=FUNDO))

    def test_recorte_nas_bordas(self):
        p=exemplo()
        tela=Image.new('RGB',(360,350),FUNDO)
        self.assertIsNone(desenhar(tela,p,.5,.6,.28))
        # A suavização de um traço cortado usa vizinhos só de dentro da tela.
        # Ela pode mudar a linha e a coluna extremas em um recorte.
        self.assertTrue(np.array_equal(np.asarray(tela)[:-1,:-1],quadro(p)[:349,:359]))
        fora={k:(v[0]+1000,v[1]) if isinstance(v,tuple) else v for k,v in p.items()}
        self.assertFalse(np.any(quadro(fora)!=FUNDO))
        self.assertFalse(np.any(quadro(dict(p,s=0))!=FUNDO))


if __name__=='__main__':
    unittest.main()
