"""Deterministic checks for offline animation inbetweening."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here/'.deps'),str(here),str(here.parent)]
import cv2 as cv
import numpy as np
import intercalacao_revisada as ir


class Cels(unittest.TestCase):
    def setUp(self):
        self.a=np.random.default_rng(834).integers(0,256,(176,240,3),dtype=np.uint8)
        self.b=cv.warpAffine(self.a,np.float32([[1,0,3],[0,1,-2]]),(240,176))
        self.frames=[self.a,self.b]

    def test_translation_without_rescaling(self):
        before=self.b.copy()
        aligned,xy=ir.registrar(self.frames,[(0.,0.,.94,.97)])
        np.testing.assert_allclose(xy[1],[-3,2],atol=.15)
        np.testing.assert_array_equal(self.b,before)
        self.assertEqual(aligned[0].shape,aligned[1].shape)
        self.assertLess(cv.absdiff(self.a,aligned[1])[6:-6,6:-6].mean(),3)

    def test_no_anchor_no_change(self):
        output,d=ir.registrar(self.frames,[])
        self.assertEqual(d,[(0,0),(0,0)])
        self.assertIs(output[1],self.b)
        with self.assertRaises(ValueError):
            ir.registrar(self.frames,[(0,0,1,2)])

    def test_bad_detail_or_local_expansion(self):
        soft=cv.GaussianBlur(self.a,(9,9),2)
        self.assertEqual(ir.conferir(self.a,self.b,soft,.5),'nitidez')
        x=np.float32([(i,j) for i in range(12,111,10) for j in range(10,91,10)])
        size=(len(x),1)
        p=x.copy()
        p[::2,0]+=1.85
        p[1::2,0]-=1.85
        output=(p.reshape(-1,1,2),np.ones(size),np.zeros(size))
        with patch.object(ir,'_tracks',return_value=(x,x)),patch.object(cv,'calcOpticalFlowPyrLK',return_value=output):
            self.assertEqual(ir.conferir(self.a,self.b,self.a,.5),'proporcao')

    def test_protected_contact_never_calls_model(self):
        frames,used,log=ir.intercalar(None,self.frames,[1,2],[0,3],5,[0])
        self.assertEqual(used,[1,1,1,4,4])
        self.assertEqual([row['metodo'] for row in log],['desenho','exposicao','exposicao','desenho','exposicao'])
        self.assertIs(frames[3],self.b)
        with self.assertRaises(ValueError):
            ir.intercalar(None,self.frames,[1,2],[0,0],5)

    def test_no_reverse_after_rejection(self):
        class Predictor:
            def quadro(self,x,y,t):
                return x
        art=[self.a,np.clip(self.a.astype(int)+12,0,255).astype('uint8')]
        with patch.object(ir,'conferir',side_effect=[None,'proporcao',None]):
            _,used,marks=ir.intercalar(Predictor(),art,[4,5],[0,4],6)
        self.assertEqual(used,[1,1,1,4,5,5])
        self.assertEqual(marks[1]['motivo'],'evitar_recuo')
        self.assertEqual(marks[2]['motivo'],'proporcao')
        self.assertEqual(marks[3]['metodo'],'rife')


if __name__=='__main__':
    unittest.main()
