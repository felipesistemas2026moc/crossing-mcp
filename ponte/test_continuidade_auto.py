"""No weights or private materials needed."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

import cv2 as cv
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import continuidade_auto as c


def cena(i):
    a = np.full((128,224,3),96,np.uint8)
    # Give DIS enough distinct stationary corners for bidirectional alignment.
    rng = np.random.default_rng(36)
    for x,y in rng.integers((0,0),(224,128),size=(64,2)):
        cv.circle(a,(int(x),int(y)),2,(180,160,94),-1)
    cv.circle(a,(50+i*4,64),18,(60,200,230),-1)
    return a


class TestContinuidade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='crossing-test-continuity-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve(strict=True)
        self.video = self.root/'wan.mp4'
        self.anchor = self.root/'ancora.png'
        self.ctrl = self.root/'controle'

    def write(self,n=17,fps=16,cut=False):
        writer = cv.VideoWriter(str(self.video),cv.VideoWriter_fourcc(*'mp4v'),fps,(224,128))
        self.assertTrue(writer.isOpened())
        try:
            for i in range(n):
                frame = cena(i)
                if cut and i==n-1:
                    frame[:] = 238
                writer.write(frame)
        finally:
            writer.release()

    def test_noise_reduction_preserves_edges_and_motion(self):
        frames = list(map(cena,range(6)))
        source = frames[-1].copy()
        rng = np.random.default_rng(0)
        frames[-1] = (source+rng.integers(-4,5,source.shape)).astype('uint8')
        out,count,_ = c._estabilizar(frames,lambda:False)
        self.assertGreaterEqual(count,3)
        self.assertLess(cv.absdiff(out,source).mean(),cv.absdiff(frames[-1],source).mean())
        self.assertLessEqual(cv.absdiff(out,frames[-1]).max(),3)
        edges = cv.Canny(source,30,70) > 0
        np.testing.assert_array_equal(out[edges],frames[-1][edges])

    def test_flash_keeps_exact_endpoint_excludes_history(self):
        self.write(cut=True)
        result = c.condicionar(self.video,self.anchor,lambda:False,controle=self.ctrl)
        self.assertEqual(result['quadro_terminal'],16)
        self.assertEqual(result['metodo'],'ultimo_quadro')
        self.assertEqual(result['sobreposicao'],0)
        self.assertFalse(self.ctrl.exists())
        last = c._janela(self.video,lambda:False)[0][-1]
        np.testing.assert_array_equal(cv.imread(str(self.anchor)),last)

    def test_experimental_prefix_in_chronological_order(self):
        self.write()
        r = c.condicionar(self.video,self.anchor,lambda:False,controle=self.ctrl)
        self.assertEqual(r['sobreposicao'],4)
        files = sorted(self.ctrl.glob('*.png'))
        self.assertEqual(len(files),5)
        self.assertEqual(hashlib.sha256(b''.join(p.read_bytes() for p in files)).hexdigest(),
                         r['controle_sha256'])
        frames,index = c._janela(self.video,lambda:False)
        self.assertEqual((index,len(frames)),(16,6))
        for f,a in zip(files[:4],frames[-5:-1]):
            np.testing.assert_array_equal(cv.imread(str(f)),a)
        self.assertEqual(files[-1].read_bytes(),self.anchor.read_bytes())

    def test_single_anchor_default(self):
        self.write()
        r = c.condicionar(self.video,self.anchor,lambda:False)
        self.assertEqual(r['sobreposicao'],0)
        self.assertIsNone(r['controle_sha256'])
        self.assertTrue(self.anchor.is_file())

    def test_invalid_window(self):
        for n,fps in [(16,16),(17,24)]:
            self.write(n,fps)
            with self.assertRaisesRegex(ValueError,'JANELA'):
                c.condicionar(self.video,self.anchor,lambda:False)
            self.assertFalse(self.anchor.exists())

    def test_cancel_during_prefix(self):
        self.write()
        with self.assertRaises(InterruptedError):
            c.condicionar(self.video,self.anchor,lambda:any(self.ctrl.glob('*.png')),controle=self.ctrl)
        self.assertFalse(self.ctrl.exists())
        self.assertFalse(self.anchor.exists())

    def test_never_replace_output(self):
        self.write()
        self.anchor.write_bytes(b'keep')
        with self.assertRaises(FileExistsError):
            c.condicionar(self.video,self.anchor,lambda:False,controle=self.ctrl)
        self.assertEqual(self.anchor.read_bytes(),b'keep')
        self.assertFalse(self.ctrl.exists())


if __name__ == '__main__':
    unittest.main()
