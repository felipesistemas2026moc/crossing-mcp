"""Avalia contatos em coordenadas de mundo e continuidade em movimentos capturados."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]

import numpy as np
import acao
import cinetica as c
import coreografia
import duelo


def deslizamento(poses):
    total = 0.
    for nome in ('tornozelo','tornozelo2'):
        pe = np.asarray([p[nome] for p in poses])
        apoio = np.abs(pe[:,1]+.051)<.003
        total += abs(np.diff(pe[:,0]))[apoio[1:]&apoio[:-1]].sum()
    return total


def captura():
    p = np.zeros((60,18,3))
    for i in (0,1,2,3,4,5,6,7,8,9,10,11,12,13):
        p[:,i] = [200,200+i*10,.97]
    p[:,10,:2] = [212,330]+np.random.default_rng(3).uniform(-1.,1.,(60,2))
    return p


class Cinetica(unittest.TestCase):
    def test_travas_e_cotovelo(self):
        for lado in (0,1,-1):
            if lado:
                avaliar = lambda t:duelo.ator(t,lado,0,(0.,1.,0.))
                antes = lambda t:duelo._ator(t,lado,0,(0.,1.,0.))
            else:
                avaliar = lambda t:acao.pose(t,0,0,(0.,1.,0.))
                antes = lambda t:acao._pose(t,0,0,(0.,1.,0.))
            tempos = np.arange((9 if lado else 8)*120)/120
            depois = [avaliar(t) for t in tempos]
            bruto = [antes(t) for t in tempos]
            self.assertLess(deslizamento(depois),deslizamento(bruto)*.51)
            for nome in ('joelho','joelho2','ponta','ponta2'):
                self.assertLess(max(p[nome][1] for p in depois),-.015)
            for nome in ('cotovelo','cotovelo2'):
                cot = np.asarray([p[nome] for p in depois])
                self.assertLess(np.max(np.linalg.norm(np.diff(cot,axis=0),axis=1)),.12)

    def test_pouso(self):
        for a,b,pe in ((5.35,5.48,'tornozelo'),(5.55,5.95,'tornozelo2')):
            amostras = [acao.pose(t,0,0,(0.,1.,0.))[pe] for t in np.linspace(a,b,24)]
            self.assertLess(np.ptp(amostras,axis=0).max(),.002)

    def test_tecido(self):
        x = np.linspace(0.,-425.,44)
        y = 22*np.sin(x*.017)
        a,b = c.tecido(x,y,np.linspace(0,1,44),(0.,0.,-.75,.75,-.31,.61))
        self.assertEqual((x[0],y[0]),(a[0],b[0]))
        self.assertGreater(abs(y[-1]-b[-1]),15.)
        np.testing.assert_allclose(np.hypot(np.diff(x),np.diff(y)),np.hypot(np.diff(a),np.diff(b)))
        p = acao.pose(5.34,640,360)
        acao.pose(2.,640,360)
        self.assertEqual(p,acao.pose(5.34,640,360))
        self.assertEqual(p['inercia'],acao.pose(5.34,1920,1080)['inercia'])

    def test_perda_temporaria(self):
        p = captura()
        p[15:17,1] = 0.
        p[25:39,3] = 0.
        antes = p.copy()
        corrigido,mov,piso,cortes = c.tratar(p,350.,30.)
        self.assertTrue(np.array_equal(antes,p))
        self.assertTrue((corrigido[15:17,1,2]>.15).all())
        self.assertTrue((corrigido[25:39,3,2]==0.).all())
        self.assertTrue(np.isfinite(mov).all())
        self.assertFalse(cortes.any())
        self.assertAlmostEqual(piso,330.,delta=1.)
        self.assertLess(np.ptp(corrigido[:,10,0]),.01)

    def test_corte(self):
        p = captura()
        p[30:,:14,0] += 300
        q,mov,_,cortes = c.tratar(p,350.,30.)
        self.assertTrue(cortes[30])
        self.assertTrue((mov[30]==0.).all())
        self.assertGreater(q[30,1,0]-q[29,1,0],290.)

    def test_interpolacao_sem_extrapolacao(self):
        p = captura()
        p[:,4,0] += np.sin(np.arange(60)*.34)*72.
        vel = c.tangentes(p)
        a,b = p[:-1],p[1:]
        for k in np.linspace(0.,1.,21):
            x = coreografia.amostrar(a,b,vel[:-1],vel[1:],k)
            self.assertTrue((x<=np.maximum(a,b)+1.e-9).all())
            self.assertTrue((x>=np.minimum(a,b)-1.e-9).all())


if __name__=='__main__':
    unittest.main(verbosity=2)
