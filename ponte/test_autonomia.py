"""Autonomous director tests. No API, production artwork or neural weights required."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

import tempfile
import unittest
from unittest.mock import patch
import cv2 as cv
import numpy as np
import autonomia as a

READY=dict(wan=True,wan_foto=True,cast_cpu=True,pranchas=True,imagem=True,gpu=[])

def plan(text,video=False,n=0,**kwargs):
    return a.planejar(text,video,n,10,recursos=kwargs.pop('recursos',READY),**kwargs)

class Director(unittest.TestCase):
    def test_no_replacement(self):
        self.assertEqual(plan('Duelo de anime com Hana e Vesper na arena do eclipse')['motor'],'duelo')
        for text in ('Hana vs Alba','Duelo entre Ana e Vera','Supernova no interior de uma nave'):
            self.assertEqual(plan(text)['motor'],'wan')
            with self.assertRaises(a.Pedido):plan(text,recursos={})
        with self.assertRaises(a.Pedido):plan('troque os dois personagens',True,1)
        with self.assertRaises(a.Pedido):plan('substitua os personagens')
        with self.assertRaises(a.Pedido):plan('Supernova com narração')

    def test_cast(self):
        for n in (1,2):
            self.assertEqual(plan('trocar personagens',True,n)['motor'],'scail-cpu')
        for n in (0,3,4,5,6):
            with self.assertRaises(a.Pedido):plan('trocar personagens',True,n)
        with self.assertRaises(a.Pedido):plan('trocar personagens',True,1,motor='scail-2')
        with self.assertRaises(a.Pedido):plan('trocar personagens',True,2,motor='wan')
        self.assertEqual(plan('refaça a luta',True,2,recursos=dict(READY,gpu=['multianimate']))['motor'],'multianimate')
        with self.assertRaises(a.Pedido):plan('refaça a luta',True,2,recursos={})

    def test_sheets(self):
        self.assertEqual(plan('animar prancha 3x4',False,1)['grade'],[3,4])
        self.assertEqual(plan('interpolar fotos',False,3)['grade'],[1,1])
        for s in ('prancha 0x1','prancha 10x11','animar prancha','foto @image2'):
            with self.assertRaises(a.Pedido):plan(s,False,1)
        with self.assertRaises(a.Pedido):plan('Crie uma corrida',False,3)
        self.assertFalse(plan('Veleiro em movimento',False,1)['desenhar'])
        self.assertTrue(plan('Veleiro em movimento')['desenhar'])

    def test_cut_grid(self):
        opts=plan('Supernova com colapso e onda de choque | Buraco negro com disco de acreção | Estrela com superfície turbulenta')
        self.assertEqual(opts['tipos'],['supernova','buraco_negro','estrela'])
        for d in (4,7,10,17,30):
            for p in (opts,plan('voo de uma águia')):
                shots=list(a._shots(p,None,d,0,lambda:False))
                self.assertEqual(sum(v[2] for v in shots),d)
                self.assertTrue(all(0<v[2]<=5 for v in shots if v[0]=='wan'))

    def test_neural_review(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'sample.avi'
            for static,blank in ((True,False),(False,True),(False,False)):
                v=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),16,(160,90))
                try:
                    for n in range(16):
                        img=np.full((90,160,3),64 if static else 16+5*n,np.uint8)
                        if not blank:cv.circle(img,(25 if static else 25+n*6,45),19,(250,210,50),-1)
                        v.write(img)
                finally:v.release()
                review=a._review(path,lambda:False,True)
                self.assertEqual(review['revisar'],static or blank)
                self.assertEqual(review['sem_contornos'],blank)
                with self.assertRaises(InterruptedError):a._review(path,lambda:True)

    def test_retry_never_publish_invalid(self):
        op=dict(prompt='ondas em movimento',segundos=4,formato='16:9')
        with patch.object(a,'capacidades',return_value=dict(READY,imagem=False)), \
             patch.object(a,'_wan',return_value=Path('unused')) as generate, \
             patch.object(a,'_join') as join,patch.object(a,'_review',return_value=dict(revisar=True,sem_contornos=False)):
            with self.assertRaisesRegex(a.Pedido,'Pouco movimento'):a.produzir(op,lambda *args:None,lambda:False)
            self.assertEqual([c.args[7] for c in generate.call_args_list],[42,43])
            join.assert_not_called()

if __name__=='__main__':unittest.main()
