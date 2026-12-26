"""Enquadramento, projeção do chão, efeitos e repetibilidade do anfiteatro."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE)]

import numpy as np
from PIL import Image
from arena import Arena, _Visor


class ArenaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arena = Arena(640,360,42)

    def test_projecao(self):
        v = _Visor(640,360,1.25,180.,292.,None)
        self.assertEqual(v.ponto(1.25,0,0),(320,292))
        self.assertEqual(v.ponto(2.25,1,0),(500,112))
        self.assertEqual(v.ponto(2.25,1,2)[0],410)
        self.assertGreater(v.ponto(1.25,0,-.2)[1],292)

    def test_extremos(self):
        for x,a,solo in [(-3.,.3,.68),(0.,.55,.85),(2.,.96,1.5),(3.,.3,1.5),(-3.,.96,.68)]:
            img = self.arena.quadro(4.25,x,360*a,360*solo,0)
            self.assertIsInstance(img,Image.Image)
            self.assertEqual(img.size,(640,360))
            self.assertEqual(img.mode,'RGB')
            self.assertGreater(np.asarray(img).std(),30.)
            self.assertGreater(np.asarray(img).max(axis=2).min(),0)

    def test_movimento_e_energia(self):
        frame = lambda t,f: np.asarray(self.arena.quadro(t,0,200.,290.,f),np.float32)
        original = frame(0.,0)
        tempo = frame(1.25,0)
        self.assertGreater(np.abs(original[100:200]-tempo[100:200]).mean(),1.)
        self.assertGreater(frame(0.,1)[290,320,0],original[290,320,0])
        self.assertTrue(np.array_equal(original,frame(0.,0)))

    def test_chao(self):
        a,b = [np.asarray(self.arena.quadro(1.,x,200,285,0),np.float32) for x in (0,.2)]
        # Na profundidade zero o movimento da câmera equivale a 40 pixels.
        correto = np.abs(a[284:287,40:]-b[284:287,:-40]).mean()
        inverso = np.abs(a[284:287,:-40]-b[284:287,40:]).mean()
        self.assertLess(correto,inverso*.7)

    @unittest.skipUnless((HERE.parent/'exemplos/eclipse.png').exists(),'Panorama opcional ausente')
    def test_panorama(self):
        arena = Arena(640,360,42,HERE.parent/'exemplos/eclipse.png')
        a = np.asarray(arena.quadro(2,0,200,292,0))
        import cv2
        # Projeção do plano distante para esta abertura e altura de câmera.
        z=1.053+.052*200/360
        mat=np.float32([[z,0,320*(1-z)],[0,z,180*(1-z)+.021*(292-.8*360)]])
        fundo=cv2.warpAffine(arena.panorama,mat,(640,360))
        diferenca = np.abs(a[15:103,270:370].astype(float)-fundo[15:103,270:370])
        self.assertLess(diferenca.mean(),1.)


if __name__ == '__main__':
    unittest.main(verbosity=2)
