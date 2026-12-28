"""Isolated measurements and simulated Linux accounting without GPU access."""
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import metricas_producao as metricas


class Metricas(unittest.TestCase):
    def test_elapsed_cpu_and_independent_peak_rss(self):
        def sample(user, system, kib):
            return SimpleNamespace(ru_utime=user, ru_stime=system, ru_maxrss=kib)
        snapshots = iter([sample(2, .5, 1024), sample(8, .5, 16384), sample(4, .75, 8192)])
        resource = SimpleNamespace(RUSAGE_SELF=0, RUSAGE_CHILDREN=-1,
                                   getrusage=lambda who: next(snapshots))
        with patch.object(metricas.sys, 'platform', 'linux'), patch.object(metricas, 'resource', resource), \
             patch.object(metricas.time, 'monotonic', side_effect=[10, 910]), \
             patch.object(metricas.time, 'process_time', side_effect=[2, 3.25]), \
             patch.dict(os.environ, CROSSING_COST_PER_HOUR='2.40'):
            m = metricas.Medidor()
            os.environ['CROSSING_COST_PER_HOUR'] = '99'
            r = m.resumo()
        self.assertEqual(r['duracao_s'], 900)
        self.assertEqual(r['cpu_processo_s'], 1.25)
        self.assertEqual(r['cpu_filhos_s'], 2.25)
        self.assertEqual(r['pico_rss_processo_mib'], 16)
        self.assertEqual(r['pico_rss_maior_filho_mib'], 8)
        self.assertEqual(r['custo']['estado'], 'estimado')
        self.assertEqual(r['custo']['valor'], .60)
        self.assertEqual(r['gpu']['estado'], 'indisponivel')
        json.dumps(r, allow_nan=False)

    def test_unsupported_resource_and_missing_tariff(self):
        with patch.dict(os.environ), patch.object(metricas, 'resource', None):
            os.environ.pop('CROSSING_COST_PER_HOUR', None)
            r = metricas.Medidor().resumo()
        self.assertEqual(r['custo'], {'estado':'indisponivel'})
        self.assertIsNone(r['cpu_filhos_s'])
        self.assertIsNone(r['pico_rss_processo_mib'])
        self.assertIsNone(r['pico_rss_maior_filho_mib'])
        self.assertGreaterEqual(r['cpu_processo_s'], 0)

    def test_bad_rate_and_resource_failure_cannot_break_job_record(self):
        with patch.object(metricas, 'resource') as resource:
            resource.getrusage.side_effect = OSError('private path')
            for bad in ('', 'abc', '-7', 'nan', 'inf', '1e999'):
                with self.subTest(bad=bad), patch.dict(os.environ, CROSSING_COST_PER_HOUR=bad):
                    r = metricas.Medidor().resumo()
                    self.assertEqual(r['custo'], {'estado':'indisponivel'})
                    self.assertIsNone(r['pico_rss_processo_mib'])
                    self.assertNotIn('private', json.dumps(r, allow_nan=False))

    def test_real_clocks(self):
        with patch.dict(os.environ, CROSSING_COST_PER_HOUR='0'):
            m = metricas.Medidor()
            if sys.platform.startswith('linux'):
                subprocess.run([sys.executable, '-IB', '-c', 'sum(range(300000))'], check=True, timeout=15)
            r = m.resumo()
        self.assertGreaterEqual(r['duracao_s'], 0)
        self.assertGreaterEqual(r['cpu_processo_s'], 0)
        self.assertEqual(r['custo']['valor'], 0)
        if sys.platform.startswith('linux'):
            self.assertGreater(r['pico_rss_processo_mib'], 0)
            self.assertGreater(r['pico_rss_maior_filho_mib'], 0)
            self.assertGreater(r['cpu_filhos_s'], 0)


if __name__ == '__main__':
    unittest.main()
