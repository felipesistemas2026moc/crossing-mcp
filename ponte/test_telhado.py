"""Validação do palco noturno. Nenhum quadro é salvo em disco."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE)]

from telhado import Palco


class Cobertura(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.palco = Palco(640,360,42)

    def test_camera_e_salto(self):
        for t,x,a,chao in [(0,0,1.7,1.7),(1,3,.69,.81),(3.6,13,.54,1.88),
                            (5.2,16,.34,.76),(8,27,.91,.93)]:
            f = self.palco.quadro(t,x,a*360,chao*360,.4)
            self.assertIsInstance(f,Image.Image)
            self.assertEqual(f.mode,'RGB')
            self.assertEqual(f.size,(640,360))
            rgb = np.asarray(f)
            self.assertGreater(rgb.std(),26.)
            self.assertGreater(rgb.max(axis=2).min(),0)

    def test_ordem_independente(self):
        gerar = lambda: self.palco.quadro(2,5,195,285,0)
        a = gerar()
        self.palco.quadro(6,20,340,370,.9)
        self.assertTrue(np.array_equal(a,gerar()))
        a.paste('red',(0,0,640,360))
        self.assertFalse(np.array_equal(a,gerar()))

    def test_paralaxe_e_piso(self):
        # Na linha dos pés a mudança de câmera é de 40 pixels para a
        # esquerda. As fachadas distantes e a lua devem se deslocar menos.
        a,b = [np.asarray(self.palco.quadro(1,x,200,300,0),np.float32) for x in (3.,3.2)]
        delta = np.abs(a-b)
        self.assertGreater(delta[166:225].mean(),delta[:65].mean()*4)
        certo = np.abs(a[298:302,40:]-b[298:302,:-40]).mean()
        errado = np.abs(a[298:302,:-40]-b[298:302,40:]).mean()
        self.assertLess(certo,errado)

    def test_energia(self):
        a,b = [np.asarray(self.palco.quadro(.5,6,220,290,k),np.float32) for k in (0,1)]
        self.assertTrue(np.array_equal(a[:170],b[:170]))
        ganho = (b-a)[290,320]
        self.assertGreater(ganho[1],70)
        self.assertGreater(ganho[2],70)
        self.assertEqual(ganho[0],0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
