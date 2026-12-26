"""Exportador Blender. Os testes sem Blender verificam o intercâmbio binário."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import blender_rig
import bloqueio
import exportar3d
import figurino3d
import filme
import luta3d


class TestRig(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='Crossing-rig-test-')
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name).resolve()
        destino = patch.object(filme,'HOME',self.raiz/'Filmes')
        destino.start()
        self.addCleanup(destino.stop)
        self.cena = luta3d.criar(24)
        self.cena['quadros'] = self.cena['quadros'][:6]
        self.cena['eventos'] = []
        self.exp = [dict(ator=0,segundo=0.,boca=0.),dict(ator=0,segundo=.2,boca=.96)]
        self.progresso = []

    def _preparar(self):
        return exportar3d._preparar(self.cena,self.exp,1.,self.raiz,
                                     lambda v,m:self.progresso.append(v),lambda:False)

    def test_stream_e_ossos(self):
        doc = self._preparar()
        self.assertEqual((doc['atores'],doc['quadros']),(2,6))
        self.assertEqual(self.progresso,sorted(self.progresso))
        amostras = [json.loads(l) for l in (self.raiz/'poses.jsonl').read_text().splitlines()]
        bones = blender_rig._bones(amostras[0][0])
        fim = blender_rig._bones(amostras[-1][0])
        self.assertGreater(len(bones),35)
        self.assertNotEqual(bones['Jaw'][2][2],fim['Jaw'][2][2])
        for k,(pai,a,b) in bones.items():
            self.assertTrue(pai is None or pai in bones)
            self.assertGreater(np.linalg.norm(a-b),0.)
            self.assertIn(k,fim)
        for i,obj in enumerate(doc['objetos']):
            v = np.fromfile(self.raiz/f'malha-{i}.bin',dtype='<f4')
            self.assertEqual(v.size,6*3*obj['vertices'])
            v = v.reshape(6,-1,3)
            self.assertGreater(np.abs(v[0]-v[-1]).sum(),0)
            self.assertGreater(v[0,:,2].max(),1.)
            ids = blender_rig._weights(v[0],blender_rig._bones(amostras[0][i]))
            self.assertTrue((ids>0).all())
            self.assertGreater(len(set(ids)),18)
            faces = np.load(self.raiz/f'faces-{i}.npy',allow_pickle=False)
            self.assertEqual(faces.shape,(obj['faces'],3))
            self.assertLess(faces.max(),obj['vertices'])

    def test_inversao_de_pele(self):
        # Uma matriz por osso. Depois da correção e da deformação, a superfície
        # precisa coincidir com a posição simulada, sem aplicar o movimento duas vezes.
        v = np.float32([[.2,.8,1.],[.1,-.4,0.],[-.8,.2,.4]])
        ids = np.array([1,0,1])
        transforms = np.array([np.eye(4),np.eye(4)])
        transforms[1,:3,:] = [[0,-1,0,.2],[1,0,0,1.],[0,0,1,-.35]]
        corrigido = blender_rig._correct(v,ids,np.linalg.inv(transforms))
        resultado = blender_rig._correct(corrigido,ids,transforms)
        np.testing.assert_allclose(resultado,v,atol=1e-6)

    def test_cancelamento_e_ausencia(self):
        with self.assertRaises(InterruptedError):
            exportar3d.executar(self.cena,[],1,cancel=lambda:True)
        with patch.object(bloqueio,'_blender',return_value=None):
            with self.assertRaisesRegex(ValueError,'CROSSING_BLENDER'):
                exportar3d.executar(self.cena,[],1.)
        self.assertFalse((filme.HOME/'gerados').exists())

    def test_topologia_inconstante(self):
        original = figurino3d.Actor.mesh
        def diferente(self,*args):
            v,f,c = original(self,*args)
            return (v,f[::-1],c) if args[1]>0 else (v,f,c)
        with patch.object(figurino3d.Actor,'mesh',diferente):
            with self.assertRaisesRegex(ValueError,'ordem'):
                self._preparar()

    def test_exportacao_isolada(self):
        pastas = []
        def substituir(exe,raiz,cancel):
            pastas.append(raiz)
            self.assertEqual(exe,'selecionado')
            self.assertEqual(json.loads((raiz/'rig.json').read_bytes())['atores'],2)
            p = raiz/'rig.blend'
            p.write_bytes(b'BLENDER'+bytes(1024))
            return p
        with patch.object(bloqueio,'_blender',return_value='selecionado'),patch.object(exportar3d,'_blender',substituir):
            r = exportar3d.executar(self.cena,self.exp,1.)
        self.assertTrue(r['blend'].startswith('gerados/bloqueio-'))
        self.assertEqual((filme.HOME/r['blend']).stat().st_size,1031)
        self.assertFalse(pastas[0].exists())

    @unittest.skipUnless(bloqueio._blender(),'Ative CROSSING_BLENDER para o teste de integração.')
    def test_blender_real(self):
        r = exportar3d.executar(self.cena,self.exp,1.)
        with (filme.HOME/r['blend']).open('rb') as fp:
            self.assertEqual(fp.read(7),b'BLENDER')
        self.assertGreater(r['bytes'],10000)


if __name__=='__main__':
    unittest.main(verbosity=2)
