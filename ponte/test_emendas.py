"""Synthetic MP4 boundary tests. Uses no production files or model weights."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

import cv2 as cv
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from emendas import avaliar


def solid(value):
    return np.full((144,256,3),value,np.uint8)


class TestEmendas(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix="CrossingEmendas-")
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.texture=cv.GaussianBlur(np.random.default_rng(90).integers(
            0,256,(144,256,3),dtype=np.uint8),(3,3),.65)

    def clip(self,side,frames):
        target=self.root/(side+".mp4")
        out=cv.VideoWriter(str(target),cv.VideoWriter_fourcc(*"mp4v"),24,(256,144))
        self.assertTrue(out.isOpened())
        try:
            for item in frames:
                out.write(item)
        finally:
            out.release()
        return target

    def evaluate(self,first,second):
        result=avaliar(self.clip("a",first),self.clip("b",second))
        self.assertNotIn(str(self.root),json.dumps(result,allow_nan=False))
        return result

    def test_extreme_light(self):
        res=self.evaluate([solid(245)]*12+[solid(30)]*6,[solid(202)]*8)
        self.assertTrue(res["revisar"])
        self.assertIn("luz",res["motivo"])
        self.assertGreater(res["metricas"]["fronteira"]["luz"],140)
        self.assertIsNone(res["metricas"]["fronteira"]["fundo_px"])

    def test_extreme_chroma_at_similar_luma(self):
        res=self.evaluate([solid((0,0,210))]*8,[solid((0,107,0))]*8)
        self.assertTrue(res["revisar"])
        self.assertIn("cor",res["motivo"])
        self.assertLess(res["metricas"]["fronteira"]["luz"],6)

    def test_extreme_content_same_histogram(self):
        a=solid(10)
        a[:,:128]=235
        b=solid(10)
        b[:72,:]=235
        res=self.evaluate([a]*10,[b]*10)
        self.assertTrue(res["revisar"])
        self.assertIn("conteúdo",res["motivo"])

    def test_flash_is_not_a_persistent_jump(self):
        normal=[solid(31)]*8
        for first,second in ((normal, [solid(254)]+normal),(normal+[solid(254)], normal)):
            res=self.evaluate(first,second)
            self.assertFalse(res["revisar"])
            self.assertGreater(res["metricas"]["fronteira"]["luz"],180)
            self.assertLess(res["metricas"]["persistente"]["luz"],3)

    def test_unbroken_pan(self):
        frames=[np.roll(self.texture,i*5,axis=1) for i in range(18)]
        res=self.evaluate(frames[:9],frames[9:])
        self.assertFalse(res["revisar"],res)
        self.assertAlmostEqual(res["metricas"]["fronteira"]["fundo_px"],5,delta=1)

    def test_background_jump(self):
        res=self.evaluate([self.texture]*9,[np.roll(self.texture,35,axis=1)]*9)
        self.assertTrue(res["revisar"],res)
        self.assertIn("fundo",res["motivo"])
        self.assertAlmostEqual(res["metricas"]["vetor_fundo_px"][0],35,delta=1)

    def test_small_shift(self):
        res=self.evaluate([self.texture]*8,[np.roll(self.texture,4,axis=1)]*8)
        self.assertFalse(res["revisar"],res)

    def test_high_contrast_translation(self):
        tex=np.random.default_rng(22).choice(np.uint8([16,228]),(144,256,1))
        img=np.repeat(tex,3,axis=2)
        res=self.evaluate([img]*8,[np.roll(img,2,axis=1)]*8)
        self.assertFalse(res["revisar"],res)
        self.assertLess(res["metricas"]["fronteira"]["conteudo"],10)

    def test_fast_pan_is_normal_in_context(self):
        frames=[np.roll(self.texture,i*30,axis=1) for i in range(16)]
        res=self.evaluate(frames[:8],frames[8:])
        self.assertFalse(res["revisar"],res)
        self.assertAlmostEqual(res["metricas"]["vizinhos_p80"]["fundo_px"],30,delta=1)

    def test_cancel_before_and_midway(self):
        a=self.clip("a",[self.texture]*7)
        b=self.clip("b",[self.texture]*7)
        for limit in (1,4,16):
            calls=iter([False]*(limit-1)+[True])
            with self.assertRaises(InterruptedError):
                avaliar(a,b,lambda:next(calls))

    def test_short_clip(self):
        res=self.evaluate([solid(0)],[solid(255)]*4)
        self.assertFalse(res["revisar"])
        self.assertEqual(res["estado"],"inconclusivo")

    def test_invalid_source(self):
        with self.assertRaises(ValueError):
            avaliar(self.root/"missing.mp4",self.root/"other.mp4")


if __name__=="__main__":
    unittest.main()
