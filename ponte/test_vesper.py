"""Validação do rival em memória, sem dependência da montagem da luta."""
from math import atan2
from pathlib import Path
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE)]

import cv2 as cv
import numpy as np
from PIL import Image

from vesper import desenhar


def posicao():
    pontos=dict(s=540.,quadril=(376.,335.),peito=(425.5,203.6),cabeca=(466.,134.3),
                ombro=(399.,225.),cotovelo=(328.,267.),mao=(274.,206.),
                ombro2=(447.,204.),cotovelo2=(504.,265.),mao2=(572.,217.),
                joelho=(487.,397.),tornozelo=(505.,524.),ponta=(561.,542.),
                joelho2=(298.,438.),tornozelo2=(195.,375.),ponta2=(195.,434.),
                rosto=.08)
    pontos['angulo']=atan2(49.5,131.4)
    return pontos


def quadro(p=None,t=.35,vento=.56,forca=.27):
    tela=Image.new('RGB',(720,600))
    desenhar(tela,p or posicao(),t,vento,forca)
    return np.asarray(tela)


class Vesper(unittest.TestCase):
    def test_silhueta_e_articulacoes(self):
        p=posicao()
        original=p.copy()
        a=quadro(p)
        self.assertEqual(original,p)
        visivel=np.any(a,axis=2).astype('uint8')
        self.assertGreater(visivel.sum(),37000)
        self.assertFalse(np.any(visivel[[0,-1],:]))
        for nome,valor in p.items():
            if isinstance(valor,tuple):
                x,y=map(round,valor)
                self.assertTrue(visivel[y,x],nome)
        _,_,stats,_=cv.connectedComponentsWithStats(visivel)
        self.assertEqual(np.count_nonzero(stats[1:,cv.CC_STAT_AREA]>12),1)

    def test_vento_expressao_e_repeticao(self):
        a=quadro()
        b=quadro(t=.84)
        c=quadro(vento=1)
        d=quadro(forca=1)
        self.assertTrue(np.array_equal(a,quadro()))
        self.assertGreater(np.count_nonzero(a[40:142,335:518]!=b[40:142,335:518]),800)
        self.assertGreater(np.count_nonzero(a[:300,:306]!=c[:300,:306]),7500)
        self.assertGreater(np.count_nonzero(a[102:170,461:521]!=d[102:170,461:521]),110)
        self.assertTrue(np.array_equal(a[468:],d[468:]))

    def test_punhos_e_bota(self):
        p=posicao()
        base=quadro(p)
        for nome,xy in [('mao',(267,324)),('mao2',(575,305)),('ponta',(544,568))]:
            with self.subTest(nome=nome):
                x,y=xy
                movido=quadro(dict(p,**{nome:xy}))
                # O punho próximo cruza o tecido do manto.
                self.assertFalse(np.array_equal(base[y,x],movido[y,x]))
                self.assertTrue(np.any(movido[y,x]))
                self.assertTrue(np.array_equal(base[:115],movido[:115]))

    def test_composicao_e_limites(self):
        p=posicao()
        fundo=np.random.default_rng(65).integers(0,256,(600,720,3),'uint8')
        img=Image.fromarray(fundo)
        self.assertIsNone(desenhar(img,p,.71,1.,.1))
        novo=np.asarray(img)
        self.assertTrue(np.array_equal(fundo[:,600:],novo[:,600:]))
        self.assertFalse(np.array_equal(fundo[100:154,426:500],novo[100:154,426:500]))
        fora={k:(v[0]-1200,v[1]) if isinstance(v,tuple) else v for k,v in p.items()}
        self.assertFalse(np.any(quadro(fora)))
        self.assertFalse(np.any(quadro(dict(p,s=0))))
        self.assertTrue(np.array_equal(quadro(vento=1,forca=0),quadro(vento=2,forca=-1)))


if __name__=='__main__':
    unittest.main()
