"""Private frame interpolation regressions using synthetic artwork."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

from types import SimpleNamespace as Obj
import unittest

import cv2 as cv
import numpy as np

import interpolacao_cel as cel


def fixture(face=True):
    img=np.zeros((192,192,4),'uint8')
    # Textured ink, shifted by four pixels. No changes in topology.
    yy,xx=np.indices(img.shape[:2])
    iris=np.exp(-((xx-92)**2+(yy-88)**2)/3000)
    fill=np.uint8(130+(30+55*iris)*np.sin(.18*xx)*np.cos(.33*yy))
    img[:,:,:3]=fill[:,:,None]
    img[:,:,3]=255
    shifted=np.roll(img,4,axis=1)
    def key(i,j):
        return Obj(segundo=i/24,celula=j,curva='segurar' if face else 'linear',
                   acao='reacao 1' if face else 'passada',inverter_vista=False,
                   pivo=(.5,.95),pontos=[])
    source=Obj(papel='plano' if face else 'ator',pai=None,instancias=[],nome='A',
               grade=(2,1),atraso=0,fim=None,poses=[key(0,1),key(4 if face else 2,2)])
    class Stage:
        def quadro(self,t):
            return self.camadas[0].layer.img.copy()
    stage=Stage()
    stage.camadas=[Obj(c=source,img=np.hstack([img,shifted]))]
    stage.p=Obj(contatos=[],cadeias=[],camera=[])
    return stage


class Intercalar(unittest.TestCase):
    def run_stage(self,stage,hit=None,cancel=False):
        self.rel={}
        return cel.intercalar(stage,9,hit,lambda:cancel,self.rel)

    def test_distinct_nearby_drawings(self):
        stage=fixture()
        layer=stage.camadas[0]
        native=layer.img.copy()
        layer.img.setflags(write=False)
        frame=self.run_stage(stage)
        for i in (0,1,4,5,8):
            self.assertIsNone(frame(i))
        first,second=frame(2),frame(3)
        self.assertEqual(self.rel.get('expressao'),2)
        # Intermediate drawings should recover the known sub-frame positions.
        for out,dx in ((first,1),(second,3)):
            expected=np.roll(native[:,:192],dx,axis=1)
            self.assertLess(cv.absdiff(out,expected)[:,15:-15].mean(),6.)
        np.testing.assert_array_equal(native,layer.img)
        np.testing.assert_array_equal(frame(2),first)

    def test_sustained_focus(self):
        stage=fixture()
        a,b=stage.camadas[0].c.poses
        a.acao,b.acao='ataque0','ataque1'
        b.segundo=30/24
        report={}
        fn=cel.intercalar(stage,54,None,lambda:False,report)
        self.assertTrue(all(fn(i) is None for i in (0,24,26,30,53)))
        seq=[fn(i) for i in range(27,30)]
        self.assertEqual(report.get('expressao'),3)
        self.assertFalse(np.array_equal(seq[0],seq[1]))
        self.assertFalse(np.array_equal(seq[1],seq[2]))

    def test_protected_frames(self):
        stage=fixture()
        self.assertIsNone(self.run_stage(stage,4)(3))
        stage.p.camera=[Obj(segundo=3/24,corte=True)]
        self.assertIsNone(self.run_stage(stage)(3))
        stage.p.camera.clear()
        stage.camadas[0].c.poses[-1].inverter_vista=True
        self.assertIsNone(self.run_stage(stage)(3))
        self.assertEqual(self.rel,{})

    def test_unsupported_pair(self):
        stage=fixture()
        stage.camadas[0].img[:,192:]=255
        frame=self.run_stage(stage)
        self.assertIsNone(frame(2))
        self.assertEqual(self.rel,dict(cel_protegida=1))

    def test_cancel(self):
        stage=fixture(False)
        with self.assertRaises(InterruptedError):
            self.run_stage(stage,cancel=True)(1)
        stage.camadas[0].c.poses[0].curva='segurar'
        self.assertIsNone(self.run_stage(stage,cancel=True)(1))

    def test_bound_prop_and_multiple_actors(self):
        stage=fixture(False)
        stage.camadas.append(Obj(c=Obj(papel='efeito',pai='A')))
        self.assertIsNone(self.run_stage(stage,cancel=True)(1))
        stage.camadas[-1].c.papel='ator'
        self.assertIsNone(self.run_stage(stage,cancel=True)(1))


if __name__ == '__main__':
    unittest.main()
