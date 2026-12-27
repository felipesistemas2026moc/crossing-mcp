"""Numerical fixtures only. No private library or artwork is needed."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rede_plano as r


class TestRedePlano(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='crossing-diretor-mlp-')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.data = self.home/'direcao'
        self.data.mkdir()
        self.model = self.data/r.ARQUIVO

    def fixture(self, n=12):
        entries = []
        for i in range(n):
            sha = f'{i:064x}'
            sections, rows = [], []
            for j in range(10):
                v = 3.5 if j%2 else .04
                sections.append(dict(fase='ataque' if j%2 else 'reação', quadros=[10*j,10*j+10]))
                rows.extend([[0, 0, 0, v, 0, 2*v, 20]]*10)
            entries.append(dict(fps=24,sha256=sha,trechos=sections))
            (self.data/('ritmo-'+sha+'.json')).write_text(json.dumps(
                dict(versao=1, sha=sha, dados=rows, largura=224, altura=126)))
        # Duplicated entries must never inflate coverage or leak between folds.
        (self.data/'fontes-v1.json').write_text(json.dumps(dict(versao=1, fontes=entries*2)))

    def test_treino_e_inferencia(self):
        self.fixture()
        stats, net = r.treinar(self.home)
        self.assertEqual((stats['trechos'], stats['fontes'], stats['medidas']), (120,12,1080))
        self.assertEqual((stats, net), r.treinar(self.home))
        self.assertTrue(r._approved(stats))
        self.assertFalse(self.model.exists())
        self.model.write_text(json.dumps(net))
        slow = r.sugerir(self.home, 'reação')
        fast = r.sugerir(self.home, 'golpe')
        self.assertEqual(fast, r.sugerir(self.home, 'ataque'))
        self.assertGreater(fast['camera'], slow['camera'])
        self.assertGreater(fast['movimento'], slow['movimento'])

    def test_invalidacao_e_isolamento(self):
        self.fixture()
        _, net = r.treinar(self.home)
        self.assertIsNone(r.sugerir(self.home, 'avanco'))
        self.model.write_text(json.dumps(net))
        guess = r.sugerir(self.home, 'avanço')
        self.assertTrue(guess)
        with patch.object(Path, 'read_bytes', side_effect=AssertionError):
            self.assertEqual(guess, r.sugerir(self.home, 'avanco'))
            self.assertIsNone(r.sugerir(self.home/'outra', 'avanco'))
        net['pesos'][0][0][0] += 100.
        for content in (json.dumps(net), 'null', '[[', '3'*65537):
            self.model.write_text(content)
            self.assertIsNone(r.sugerir(self.home, 'avanco'))

    def test_cortes_e_sem_fluxo(self):
        frames = np.zeros((10,7))
        self.assertIsNone(r._alvos(frames,24,224))
        frames[:,6] = 10
        frames[:4,3:6] = 100
        frames[1,2] = 1
        frames[2,6] = 1
        frames[3,3] = np.nan
        y, count = r._alvos(frames,24,224)
        self.assertEqual(count,6)
        np.testing.assert_array_equal(y,[0.,0.])

    def test_menos_fontes(self):
        self.fixture(11)
        with self.assertRaisesRegex(ValueError,'fontes'):
            r.treinar(self.home)

    def test_fontes_em_folds_disjuntos(self):
        x = np.repeat(np.eye(12),10,axis=0)
        g = np.repeat(np.arange(12),10)
        y = np.ones((120,2))*.5
        seen = []
        def check(z, train):
            test_groups = set(z.argmax(axis=1))
            self.assertFalse(test_groups & train)
            seen.extend(test_groups)
            return np.full((len(z),2), .5)
        with (patch.object(r,'_fit',side_effect=lambda a,b:set(a.argmax(axis=1))),
              patch.object(r,'_predict',side_effect=check)):
            stats = r._validate(x,y,g)
        self.assertEqual(sorted(seen), list(range(12)))
        self.assertFalse(r._approved(stats))

    def test_veto_por_cabeca(self):
        x = np.zeros((120,r._DIM[0]))
        y = np.zeros((120,2))
        g = np.repeat(np.arange(12),10)
        bad = dict(fontes=12,trechos=120,grupos=6,mse_media=[.2,.2],mse_rede=[.01,.21])
        with (patch.object(r,'_samples',return_value=(x,y,g,120,1200)),
              patch.object(r,'_validate',return_value=bad)):
            _, candidate = r.treinar(self.home)
        self.assertIsNone(candidate)
        self.assertFalse(self.model.exists())


if __name__=='__main__':
    unittest.main()
