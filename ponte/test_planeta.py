"""Regression checks for orbital descent, depth ordering and flash clipping."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory(prefix='crossing-world-')
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
from astrofisica import Universo
from planeta import ChavePlaneta, TrajetoPlaneta, Caminho
from roteiro2d import Plano
import planos2d


class PlanetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p=Plano(tipo='planeta',duracao=15,semente=42,
                    exigencias=['terreno','lava','vulcao','nuvens','atmosfera','trajetoria'])
        cls.world=Universo(cls.p,240,135)

    def test_contract(self):
        doc=planos2d.criar_sequencia([self.p],fps=30,validar_apenas=True)
        self.assertEqual(doc['substituicoes'],[])
        self.assertNotIn('projeto',doc)
        with self.assertRaisesRegex(ValueError,'PLANO_PLANETA'):
            Plano(tipo='supernova',duracao=15,planeta={})
        with self.assertRaisesRegex(ValueError,'PLANO_PLANETA'):
            Plano(tipo='planeta',duracao=15,fundo='midia/sky.png')
        with self.assertRaisesRegex(ValueError,'PLANO_INDISPONIVEL'):
            planos2d.verificar(Plano(tipo='planeta',duracao=15,exigencias=['oceano']))

    def test_path(self):
        cfg=TrajetoPlaneta()
        with self.assertRaisesRegex(ValueError,'PLANO_TRAJETO'):
            TrajetoPlaneta(chaves=cfg.chaves[::-1])
        with self.assertRaises(ValueError):
            ChavePlaneta(progresso=0,altitude=0,latitude=0,mergulho=45)
        path=Caminho(cfg.chaves)
        for k in cfg.chaves:
            v=path.sample(k.progresso)
            np.testing.assert_allclose(v,(k.altitude,k.latitude,k.mergulho,k.inclinacao,k.campo_visual),atol=1e-8)
        samples=np.array([path.sample(t) for t in np.linspace(0,1,301)])
        self.assertTrue((np.diff(samples[:,0])<0).all())
        for k in cfg.chaves[1:-1]:
            t=k.progresso
            prev,here,nxt=[np.array(path.sample(x)) for x in (t-1e-6,t,t+1e-6)]
            np.testing.assert_allclose((nxt-here)*1e6,(here-prev)*1e6,atol=.04)

    def test_flight(self):
        with np.errstate(over='raise',divide='raise',invalid='raise'):
            a,b,c=[self.world.quadro(t) for t in (0,8,15)]
        self.assertEqual(c.shape,(135,240,3))
        self.assertEqual(c.dtype,np.uint8)
        self.assertGreater(b.mean(),a.mean()+40)
        self.assertGreater(np.std(c),18)
        self.assertGreater(c[:,:,0].mean(),1.5*c[:,:,2].mean())
        np.testing.assert_array_equal(self.world.quadro(15),c)
        view=planos2d.Palco(self.p,240,135)
        np.testing.assert_array_equal(view.quadro(0),a)
        other=Universo(self.p.model_copy(update={'semente':36}),240,135)
        self.assertFalse(np.array_equal(other.quadro(0),a))

    def test_motion_with_camera_locked(self):
        for altitude,latitude,pitch in ((.0116,-1.58,12),(.045,-4,44)):
            keys=[dict(progresso=q,altitude=altitude,latitude=latitude,mergulho=pitch) for q in (0,1)]
            world=Universo(Plano(tipo='planeta',duracao=5,planeta={'chaves':keys}),200,112)
            delta=np.abs(world.quadro(0).astype('f')-world.quadro(.61))
            self.assertGreater(float(delta.mean()),.45)

    def test_terrain_depth(self):
        motor=self.world.voo
        _,depth=motor._strip(slice(0,135),motor.path.sample(1.),15.)
        self.assertGreater(np.count_nonzero(depth<.04),6000)
        self.assertTrue(np.isfinite(depth).all())
        self.assertTrue((depth>0).all())
        # There is no sky between the summit and its base.
        sky=depth>20
        self.assertLess(np.mean(np.diff(sky.astype('i'),axis=0)>0),.001)

    def test_flash(self):
        p=Plano(tipo='supernova',duracao=7)
        u=Universo(p,320,180)
        flash=u.quadro(p.duracao*p.evento)
        self.assertLess(np.mean((flash>246).all(axis=2)),.025)
        self.assertGreater(flash.mean(),u.quadro(0).mean()*3)


if __name__=='__main__':
    unittest.main()
