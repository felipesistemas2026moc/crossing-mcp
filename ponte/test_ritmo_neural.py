"""Synthetic reference metrics only. Do not require a production library."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ritmo_neural as r


class TestRitmoNeural(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='crossing-ritmo-')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.data = self.home/'direcao'
        self.data.mkdir()
        self.model = self.data/r.ARQUIVO

    def fixture(self, n=12):
        entries = []
        for i in range(n):
            sha = f'{i:064x}'
            rows, sections = [], []
            # The exact same "guard" is shorter and busier between attacks
            # than between reactions, so phase alone does not explain timing.
            names = ['ataque','guarda','ataque','olhar','reação','guarda','reação','olhar']*2
            for j,name in enumerate(names):
                short = (j%8)<3
                start = len(rows)
                rows.extend([[8 if short else .1, 0, 0, 0, 0, 0, 0]]*(12 if short else 24))
                sections.append(dict(fase=name, quadros=[start,len(rows)]))
            entries.append(dict(fps=24,sha256=sha,trechos=sections))
            (self.data/('ritmo-'+sha+'.json')).write_bytes(
                json.dumps(dict(versao=1, sha=sha, dados=rows)).encode())
        # Files listed twice must remain in one split, without duplicate labels.
        (self.data/'fontes-v1.json').write_bytes(json.dumps(dict(versao=1, fontes=entries*2)).encode())

    def test_measurements(self):
        rows = np.zeros((24,7))
        rows[:,0] = 5.
        rows[0,:3] = [50,0,1]       # incoming cut is never scored
        rows[5,:3] = [52,-49,1]     # exposure flash, not a second shot
        rows[12:14,:3] = [40,0,1]   # adjacent marks represent just one cut
        rows[23,:3] = [32,0,1]      # too near the edge
        tempo, activity = r._alvo(rows,24)
        self.assertAlmostEqual(np.exp(tempo), .5)
        self.assertEqual(activity, 1.)
        self.assertAlmostEqual(np.exp(r._alvo(rows,30)[0]), .4)
        rows[:,2] = 1
        self.assertIsNone(r._alvo(rows,24))
        self.assertIsNone(r._alvo(rows[:2],24))

    def test_train_and_predict(self):
        self.fixture()
        stats,net = r.treinar(self.home)
        self.assertEqual((stats['fontes'],stats['trechos']),(12,192))
        self.assertTrue(r._approved(stats))
        self.assertFalse(self.model.exists())
        self.assertEqual((stats,net),r.treinar(self.home))
        self.model.write_bytes(json.dumps(net).encode())
        fast = r.sugerir(self.home,'guarda','golpe','golpe')
        slow = r.sugerir(self.home,'guarda','reação','reacao')
        self.assertGreater(slow['fator'],fast['fator'])
        self.assertGreater(fast['atividade'],slow['atividade'])
        self.assertTrue(.65 <= fast['fator'] <= slow['fator'] <= 1.35)
        self.assertEqual(fast['modelo'],net['id'][:16])
        self.assertIsNone(r.sugerir(self.home,'indefinido'))

    def test_optional_and_private(self):
        self.fixture()
        _,net = r.treinar(self.home)
        self.assertIsNone(r.sugerir(self.home,'ataque'))
        self.model.write_bytes(json.dumps(net).encode())
        result = r.sugerir(self.home,'ataque')
        self.assertIsNotNone(result)
        with patch.object(Path,'read_bytes',side_effect=AssertionError):
            self.assertEqual(result,r.sugerir(self.home,'ataque'))
            self.assertIsNone(r.sugerir(self.home/'another','ataque'))
        net['pesos'][1][0] += .1
        for bad in ('null','{}','9'*65537,json.dumps(net)):
            self.model.write_bytes(bad.encode())
            self.assertIsNone(r.sugerir(self.home,'ataque'))

    def test_reject_invalid_source(self):
        self.fixture(11)
        with self.assertRaisesRegex(ValueError,'fontes'):
            r.treinar(self.home)
        path = self.data/'fontes-v1.json'
        obj = json.loads(path.read_bytes())
        obj['fontes'][0]['trechos'][1]['quadros'][0] = 0
        path.write_bytes(json.dumps(obj).encode())
        with self.assertRaisesRegex(ValueError,'sobrepostos'):
            r.treinar(self.home)

    def test_no_group_leakage_or_automatic_acceptance(self):
        x = np.repeat(np.eye(12),10,axis=0)
        g = np.repeat(np.arange(12),10)
        y = np.ones((120,2))*.5
        seen = []
        def predict(test,train):
            ids = set(test.argmax(axis=1))
            self.assertFalse(ids & train)
            seen.extend(ids)
            return np.full((len(test),2),.5)
        with (patch.object(r,'_samples',return_value=(x,y,g,120)),
              patch.object(r.rp,'_fit',side_effect=lambda a,b:set(a.argmax(axis=1))),
              patch.object(r.rp,'_predict',side_effect=predict)):
            stats, net = r.treinar(self.home)
        self.assertEqual(sorted(seen),list(range(12)))
        self.assertIsNone(net)
        self.assertFalse(r._approved(stats))

    def test_both_heads_and_baselines_required(self):
        metrics = dict(fontes=12,trechos=120,grupos=4,mse_media=[.3,.4],
                       mse_fase=[.15,.3],mse_rede=[.1,.2],vitorias_vs_media=[8,7])
        self.assertTrue(r._approved(metrics))
        for change in [dict(mse_rede=[.15,.1]),dict(mse_fase=[.2,.15]),
                       dict(mse_media=[.1,.5]),dict(vitorias_vs_media=[6,12])]:
            self.assertFalse(r._approved({**metrics,**change}))


if __name__=='__main__':
    unittest.main()
