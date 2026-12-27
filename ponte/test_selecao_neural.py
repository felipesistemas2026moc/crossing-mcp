"""Pose ranking tests use numeric fixtures and artificial silhouettes only."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import numpy as np
from PIL import Image

import atlas
import filme as f
import selecao_neural as sn


def fixture():
    a = np.zeros((120,84),np.uint8)
    a[10:25,34:50]=255
    a[25:60,30:55]=255
    a[60:100,29:39]=255
    a[60:100,44:54]=255
    a[99:104,44:60]=255
    return a


class Seletor(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='crossing-silhueta-')
        self.addCleanup(tmp.cleanup)
        home=patch.object(f,'HOME',Path(tmp.name).resolve())
        home.start()
        self.addCleanup(home.stop)

    def test_ancoras(self):
        a=fixture()
        out=sn.analisar(a)
        self.assertFalse(out['neural'])
        self.assertAlmostEqual(out['cabeca'][0],.5,delta=.06)
        self.assertAlmostEqual(out['cabeca'][1],.17,delta=.05)
        self.assertAlmostEqual(out['apoio'][0],52/84)
        self.assertTrue(all(0<=out[k]<=1 for k in sn.SAIDAS))
        a[117:119,8:9]=255
        self.assertEqual(out,sn.analisar(a))
        self.assertAlmostEqual(sn.analisar(a[:,::-1])['apoio'][0],1.-out['apoio'][0])

    def test_invalido(self):
        for alpha in [np.zeros((3,2,2)),np.zeros((0,0)),np.zeros((3,4))]:
            with self.assertRaisesRegex(ValueError,'POSE_ALFA'):
                sn.analisar(alpha)
        with self.assertRaisesRegex(ValueError,'POSE_TREINO'):
            sn._ajustar(np.zeros((8,sn.N)),np.zeros((8,3)),42)
        with self.assertRaisesRegex(ValueError,'POSE_TESTE'):
            sn._avaliar(np.zeros((8,3)),np.zeros((8,3)))

    def test_pesos_locais(self):
        self.assertIsNone(sn.carregar())
        path=f.HOME/'direcao'/sn.ARQUIVO
        path.parent.mkdir()
        doc=dict(versao=1,saidas=list(sn.SAIDAS),validacao=dict(aprovado=True),
                 w1=np.zeros((sn.N,sn.H)).tolist(),b1=[0.]*sn.H,
                 w2=np.zeros((sn.H,3)).tolist(),b2=[2.,0.,-2.],
                 media=[0.]*sn.N,escala=[1.]*sn.N)
        path.write_text(json.dumps(doc))
        out=sn.analisar(fixture(),sn.carregar())
        self.assertTrue(out['neural'])
        self.assertGreater(out['corrida'],out['close'])
        self.assertLess(out['firme'],out['close'])
        for changes in [dict(versao=0),dict(w1=[]),dict(escala=[0.]*sn.N),
                        dict(validacao=dict(aprovado=False)),dict(b2=[0.,float('nan'),0.])]:
            path.write_text(json.dumps({**doc,**changes}))
            self.assertIsNone(sn.carregar())
        path.write_text('{')
        self.assertIsNone(sn.carregar())

    def test_treino_separado_por_ator(self):
        cast,labels,rows={},{},{}
        for i in range(5):
            name='actor'+str(i)
            a=fixture()
            a[16,42]=190+i
            image=Image.new('RGBA',(a.shape[1]*4,a.shape[0]))
            image.putalpha(Image.fromarray(np.hstack([a]*4)))
            path=f.pasta('midia')/(name+'.png')
            image.save(path)
            sha=hashlib.sha256(path.read_bytes()).hexdigest()
            cast[name]=[dict(atlas=name)]
            rows[name]=dict(fonte='midia/'+path.name,grade=(4,1),sha256=sha)
            labels[sha]=[[1,1,0],[0,0,1]]*2
        reserved={'actor3','actor4'}
        with patch.object(atlas,'consultar_atlas',side_effect=lambda atlas:rows[atlas]):
            doc=sn.treinar(cast,labels,reserved)
            self.assertEqual((doc['validacao']['treino'],doc['validacao']['teste']),(12,8))
            self.assertEqual(doc['teste_por_prancha'],sorted(rows[k]['sha256'] for k in reserved))
            self.assertFalse(doc['validacao']['aprovado'])
            self.assertIsNone(sn.carregar())
            for actor in reserved:
                labels[rows[actor]['sha256']].reverse()
            second=sn.treinar(cast,labels,reserved)
            for key in sn._pesos(doc):
                self.assertEqual(doc[key],second[key])
            cast['actor3'].append(cast['actor1'][0])
            with self.assertRaisesRegex(ValueError,'identidade'):
                sn.treinar(cast,labels,reserved)


if __name__=='__main__':
    unittest.main()
