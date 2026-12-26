"""Rehearsal, cameras, cloth, collisions and renderer to MP4, without a graphics driver."""
import asyncio
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import captura3d, encenacao3d as studio, figurino3d as rig, filme, midia, objetiva3d, palco3d, servidor


class StageTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        ctx=patch.object(filme,'HOME',Path(folder.name).resolve())
        ctx.start()
        self.addCleanup(ctx.stop)
        media=patch.object(midia,'HOME',filme.HOME)
        media.start()
        self.addCleanup(media.stop)
        self.plan=studio.coreografar_3d([studio.Golpe(acao='gancho',ator=0,segundo=.8)],24)
        self.data=captura3d.importar(self.plan['fonte'])
        self.actors=[{k:np.array(p) for k,p in a.items()} for a in self.data['quadros'][0]]

    def test_schema(self):
        names={v.name for v in asyncio.run(servidor.mcp.list_tools())}
        self.assertLessEqual({'filmar_3d','capturar_3d','avaliar_atores_3d','exportar_rig_3d',
                              'coreografar_3d','redesenhar_video'},names)
        report=studio.avaliar_atores_3d(self.plan['fonte'])
        self.assertEqual(len(report['atores']),2)
        self.assertEqual(report['quadros'],39)

    def test_cut(self):
        keys=[x.model_dump() for x in [studio.Plano(),studio.Plano(segundo=.4,corte=True,azimute=-68)]]
        def eye(t):
            return objetiva3d.camera(320,180,t,self.actors,keys).eye
        np.testing.assert_allclose(eye(0),eye(.399))
        self.assertGreater(np.linalg.norm(eye(.4)-eye(0)),1)
        self.assertRaises(ValueError,studio.filmar_3d,self.plan['fonte'],camera=keys[::-1])
        self.assertRaises(ValueError,studio.filmar_3d,self.plan['fonte'],expressoes=[{'ator':0,'segundo':3.}])

    def test_rope_and_face(self):
        p=self.actors[0]
        def mesh(k):
            return rig.Actor(0).mesh(p,0.,1/30,[],[dict(ator=0,segundo=0.,**k)])
        a,i,c=mesh(dict(piscar=0.))
        b,j,d=mesh(dict(piscar=1.,boca=.8))
        self.assertGreater(np.abs(a-b).max(),.005)
        np.testing.assert_array_equal(i,j)
        np.testing.assert_array_equal(c,d)
        chain=rig.Chain(np.array([0.,.25,0.]),rig.X,6,.64)
        for _ in range(18):
            points=chain.step(chain.root,1./30,-rig.UP*9.81,[],1)
        self.assertGreater(points[-1,2],0.)
        self.assertGreaterEqual(points[:,1].min(),.014)
        self.assertLess(abs(np.linalg.norm(np.diff(points,axis=0),axis=1)-chain.d).max(),.018)

    def test_depth(self):
        cam=objetiva3d.Camera(160,90,np.array([0,0,0]),5,0,0,0,40)
        def triangle(z):
            return np.array([[-1,-1,z],[1,-1,z],[0,1,z]],np.float32),np.array([[0,1,2]]),np.array([0xff1234])
        _,depth,label=objetiva3d.raster(cam,[triangle(.5),triangle(-.5)])
        self.assertEqual(label[45,80],1)
        self.assertAlmostEqual(float(depth[45,80]),1./4.5,places=5)

    def test_props(self):
        pos=self.actors[1]['wrist_r']+.09*rig.X
        sim=palco3d.Props([studio.Objeto(centro=tuple(pos),velocidade=(-2,0,0)).model_dump()])
        sim.step(self.actors,1/30,0.)
        self.assertTrue(sim.hits)
        self.assertEqual(sim.hits[0]['ator'],1)
        self.assertGreater(np.linalg.norm(sim.v),0)

    def test_render(self):
        with patch.object(studio.tarefas,'iniciar',side_effect=lambda k,o:o):
            op=studio.filmar_3d(self.plan['fonte'],ambiente='lago',resolucao='rascunho',
                               objetos=[studio.Objeto(centro=(0.,2.,1.))],inicio=3,fim=7)
        self.assertRaises(InterruptedError,studio.executar,'filmagem3d',op,lambda *a:None,lambda:True)
        result=studio.executar('filmagem3d',op,lambda *a:None,lambda:False)
        meta=midia.sondar(filme.recurso(result['fonte']))
        self.assertEqual((meta['largura'],meta['altura']),(640,360))
        self.assertEqual(result['quadros_visiveis'],[4,4])
        self.assertAlmostEqual(meta['duracao'],4/24,delta=.02)


if __name__=='__main__':
    unittest.main(verbosity=2)
