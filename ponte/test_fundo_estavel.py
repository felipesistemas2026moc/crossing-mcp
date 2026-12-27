"""Regression checks for painted scenery and symbolic RIFE exports."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

import unittest
from types import SimpleNamespace
import numpy as np
import acabamento_acao as post
import rife3d


class Paint(unittest.TestCase):
    def setUp(self):
        self.a=np.full((64,96,3),40,np.uint8)
        self.a[:,::7]=105
        self.b=self.a.copy()
        self.b[20:38,55:68]=210

    def test_anchor_lines_outside_hands(self):
        mask=post.fundo_estavel(self.a,self.b)
        self.assertEqual(mask[27,21],255)
        self.assertEqual(mask[27,54],0)
        self.assertEqual(mask[27,60],0)
        generated=np.full_like(self.a,120)
        frame=post.ancorar(generated,self.a,mask)
        np.testing.assert_array_equal(frame[:,:40],self.a[:,:40])
        self.assertTrue((frame[27,60]==120).all())
        self.assertTrue((generated==120).all())
        self.assertIs(post.ancorar(generated,self.a,None),generated)

    def test_pan_and_color_change(self):
        moved=np.roll(self.a,2,axis=1)
        self.assertFalse(post.fundo_estavel(self.a,moved)[10,22])
        blue=self.a.copy()
        blue[:,:,0]+=17
        self.assertFalse(post.fundo_estavel(self.a,blue).any())

    def test_same_value_color_cut(self):
        a=np.full_like(self.a,(0,0,100))
        b=np.full_like(self.b,(0,51,0))
        self.assertEqual(post.campos(a,b)[1],'corte')

    def test_unrelated_texture_same_palette(self):
        rng=np.random.default_rng(66)
        a,b=[rng.integers(66,159,self.a.shape[:2],dtype=np.uint8).repeat(3).reshape(self.a.shape) for _ in range(2)]
        self.assertIn(post.campos(a,b)[1],('corte','oclusao'))

    def test_tensao_e_movimento_rigido(self):
        y,x=np.mgrid[:64,:96].astype('f')
        ativos=np.ones_like(x,bool)
        mask=np.ones_like(x)
        for dx,dy in [(0*x+8,0*y),(x*.2,y*.2),(-y-x,x-y)]:
            r=post.tensao_local(np.stack([dx,dy],axis=-1),mask,ativos)
            self.assertLess(r[0],.16)
        self.assertGreater(post.tensao_local(np.stack([1.4*x,0*y],axis=-1),mask,ativos)[0],.8)

    def test_punho_com_correspondencia_incerta(self):
        y,x=np.mgrid[:64,:96].astype('f')
        mov=np.stack([1.5*x,0*y],axis=-1)
        good=np.ones_like(x)
        bad=np.zeros_like(x)
        a=self.a.copy()
        b=np.roll(a,3,axis=1)
        for mask,reason in [(good,'fluxo'),(bad,'distorcao')]:
            for extra in [(),(a,b,None)]:
                data=extra+(mov,mov,mask,mask)
                expected,actual=post.proteger_intervalo(a,b,data,'fluxo')
                self.assertEqual(actual,reason)
                self.assertIs(expected,None if reason=='distorcao' else data)
        for motivo in ('corte','oclusao','protegido','pausa'):
            self.assertEqual(post.proteger_intervalo(a,b,None,motivo),(None,motivo))

    def test_symbolic_channels_must_be_rgb_at_runtime(self):
        def meta(name,shape):return SimpleNamespace(name=name,shape=shape,type='tensor(float)')
        session=SimpleNamespace(
            get_inputs=lambda:[meta(k,[1,3,'h','w']) for k in ['a','b']],
            get_outputs=lambda:[meta('out',['batch','channels','h','w'])],
            run=lambda _,d:[d['a']])
        model=rife3d.Modelo(session)
        np.testing.assert_array_equal(model.quadro(self.a,self.b,.5),self.a)
        for bad in (np.zeros((1,1,64,96),'f'),np.zeros((1,3,64,96),'d'),np.full((1,3,64,96),np.nan,'f')):
            session.run=lambda _,d:[bad]
            with self.assertRaises(ValueError):model.quadro(self.a,self.b,.5)
        session.get_outputs=lambda:[meta('out',[1,4,'h','w'])]
        with self.assertRaises(ValueError):rife3d.Modelo(session)


if __name__ == '__main__':
    unittest.main()
