"""Exercise decoded cadence with generated patterns only. Requires the bundled FFmpeg."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / '.deps'), str(HERE), str(HERE.parent)]

import numpy as np
import autonomia
import midia
from cadencia_visual import CadenciaVisual


def _synthetic(values, fps=24):
    checker = CadenciaVisual()
    old = None
    for value in values:
        frame = np.full((18, 32, 3), value, np.uint8)
        if old is not None:
            checker.observar(frame, old)
        old = frame
    return checker.resumo(fps)


def _mp4(source, filters, count):
    with tempfile.TemporaryDirectory(prefix='crossing-cadence-') as td:
        path = Path(td) / 'pattern.mp4'
        subprocess.run(midia.BASE + ['-f', 'lavfi', '-i', source, '-vf', filters,
                       '-frames:v', str(count), '-c:v', 'libx264', '-crf', '16',
                       '-pix_fmt', 'yuv420p', '-threads', '2', str(path)],
                       check=True, timeout=25, creationflags=midia.FLAGS)
        return autonomia._review(path, lambda: False)


class Cadence(unittest.TestCase):
    def test_repeat_8_to_24(self):
        qa = _mp4('testsrc2=size=512x320:rate=8', 'fps=24', 48)
        self.assertEqual(qa['quadros'], 48)
        self.assertTrue(qa['revisar'])
        timing = qa['cadencia_visual']
        self.assertEqual(timing['alertas'], ['REPETICAO_PERIODICA'])
        self.assertAlmostEqual(timing['fps_visuais_estimados'], 8, delta=1)

    def test_same_pixels_held_travelling_and_jittering(self):
        reviews = []
        for x in ('0', '2*n', r'32*mod(n\,2)'):
            reviews.append(_mp4('testsrc=size=640x240:rate=24',
                            'trim=end_frame=1,loop=loop=100:size=1:start=0,'
                            'setpts=N,fps=24,crop=400:240:' + x + ':0', 96))
        frozen, travel, jitter = reviews
        self.assertEqual([(qa['quadros'], qa['fps']) for qa in reviews], [(96, 24.)] * 3)
        self.assertTrue(frozen['revisar'])
        self.assertFalse(travel['revisar'])
        self.assertTrue(jitter['revisar'])
        self.assertGreater(jitter['variacao'], .9)
        self.assertGreater(travel['cadencia_visual']['variacao_sem_oscilacao'], .9)
        timing = jitter['cadencia_visual']
        self.assertEqual(timing['alertas'], ['OSCILACAO_ABA'])
        self.assertLess(timing['variacao_sem_oscilacao'], .15)
        self.assertGreater(timing['retornos_aba_pct'], 85)

    def test_partial_defect_index_and_filtering(self):
        timing = _synthetic(list(range(20)) + [25, 70] * 8 + list(range(80, 100)))
        self.assertEqual(timing['intervalos'], [
            dict(codigo='OSCILACAO_ABA', inicio_quadro=21, fim_quadro=36)])
        self.assertAlmostEqual(timing['variacao_sem_oscilacao'], 41 / 55, places=4)

    def test_ordinary_exposures_and_isolated_impact(self):
        self.assertFalse(_synthetic([v for v in range(30) for _ in range(2)])['alertas'])
        self.assertFalse(_synthetic([60] * 18 + list(range(20)) + [10, 50, 10, 50, 10])['alertas'])
        self.assertFalse(_synthetic([v for v in range(16) for _ in range(5)], 60)['alertas'])

    def test_regular_repetitions_localized_at_high_fps(self):
        values = list(range(40)) + [n for n in range(80, 88) for _ in range(7 + n % 2)]
        timing = _synthetic(values + list(range(100, 120)), 60)
        self.assertEqual(timing['intervalos'], [
            dict(codigo='REPETICAO_PERIODICA', inicio_quadro=41, fim_quadro=100)])


if __name__ == '__main__':
    unittest.main()
