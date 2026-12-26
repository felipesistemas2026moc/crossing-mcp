"""Verifica a ilustração em memória, sem arquivos pessoais ou modelos externos."""
import math
from pathlib import Path
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import numpy as np
from PIL import Image
import personagem


def quadro(t=.3,boca=.3,**config):
    tela=Image.new('RGBA',(1080,1440))
    personagem.desenhar(tela,config,t,boca)
    return np.asarray(tela)


def mudou(a,b,limites):
    x,y,u,v=limites
    return np.count_nonzero(np.any(a[y:v,x:u]!=b[y:v,x:u],axis=2))


class Hana(unittest.TestCase):
    def test_transparencia(self):
        a=quadro()
        self.assertEqual(a.shape,(1440,1080,4))
        self.assertTrue((a[:8,:,3]==0).all())
        self.assertEqual(a[500,540,3],255)
        self.assertEqual(a[890,278,3],255)
        self.assertEqual(a[890,790,3],255)
        self.assertEqual(a[-1,545,3],255)
        self.assertTrue(np.any((a[:,:,3]>0)&(a[:,:,3]<255)))
        tela=Image.new('RGBA',(540,720),'#315977')
        config={'pose':'peito'}
        self.assertIsNone(personagem.desenhar(tela,config,1,0))
        self.assertEqual(tela.getpixel((0,0)),(49,89,119,255))
        self.assertNotEqual(tela.getpixel((270,300)),(49,89,119,255))
        self.assertEqual(config,{'pose':'peito'})

    def test_pose(self):
        repouso=quadro(pose='repouso')
        for pose,limites in [('acenar',(12,627,303,1060)),('apontar',(790,547,1070,1068)),
                              ('peito',(240,939,592,1256))]:
            with self.subTest(pose=pose):
                gesto=quadro(pose=pose)
                self.assertGreater(mudou(repouso,gesto,limites),30000)
                self.assertEqual(mudou(repouso,gesto,(320,390,713,605)),0)

    def test_expressao_e_fala(self):
        anterior=quadro(boca=0)
        for expr in ('neutra','alegre','surpresa','determinada','triste'):
            with self.subTest(expressao=expr):
                fechado=quadro(boca=0,expressao=expr)
                aberto=quadro(boca=1,expressao=expr)
                self.assertGreater(mudou(fechado,aberto,(430,587,673,732)),700)
                if expr!='neutra':
                    self.assertGreater(mudou(fechado,anterior,(312,316,766,673)),2500)
                anterior=fechado
        self.assertTrue(np.array_equal(quadro(boca=1),quadro(boca=2)))
        self.assertTrue(np.array_equal(quadro(boca=-1),quadro(boca=0)))

    def test_olhar_e_piscada(self):
        esquerda,direita=quadro(olhar=-1),quadro(olhar=1)
        self.assertGreater(mudou(esquerda,direita,(331,423,738,536)),5500)
        instante=2.77-.48*math.pi*42/389
        aberto=quadro(t=instante-.17)
        fechado=quadro(t=instante)
        def branco(im):
            return np.count_nonzero(np.min(im[426:530,346:719,:3],axis=2)>239)
        self.assertGreater(branco(aberto),branco(fechado)+2800)

    def test_animacao_e_repeticao(self):
        base=quadro(t=.15,semente=17,pose='acenar')
        novo=quadro(t=.78,semente=17,pose='acenar')
        self.assertTrue(np.array_equal(base,quadro(t=.15,semente=17,pose='acenar')))
        self.assertFalse(np.array_equal(base,quadro(t=.15,semente=35,pose='acenar')))
        self.assertGreater(mudou(base,novo,(1,570,170,810)),2200)
        self.assertGreater(mudou(base,novo,(710,434,935,826)),3000)
        self.assertGreater(mudou(base,novo,(192,1000,876,1300)),3000)

    def test_cores(self):
        base=quadro()
        for nome,limites in [('olhos',(342,430,746,563)),('roupa',(30,990,1060,1380)),
                             ('lenco',(321,795,764,1120)),('cabelo',(215,120,817,356))]:
            self.assertGreater(mudou(base,quadro(**{nome:'#6d4a88'}),limites),3200)
        self.assertTrue(np.array_equal(base,quadro(cabelo='inválido')))


if __name__=='__main__':
    unittest.main()
