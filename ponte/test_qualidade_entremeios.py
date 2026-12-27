"""Deterministic ink fixtures, with no training, media import or file writes."""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE), str(HERE.parent)]

import cv2 as cv
import numpy as np

import qualidade_entremeios as q


def drawing(x=48):
    ink = np.full((80, 100, 3), 249, np.uint8)
    cv.rectangle(ink, (x-2, 8), (x+2, 71), (8, 15, 35), -1)
    return ink


class Metrics(unittest.TestCase):
    def setUp(self):
        self.a, self.truth, self.b = drawing(32), drawing(), drawing(64)

    def score(self, image):
        return q.avaliar(image, self.truth, self.a, self.b)

    def test_perfect_middle_beats_two_baselines(self):
        result = self.score(self.truth)
        self.assertEqual(result['alertas'], [])
        self.assertEqual(result['rede'], q.medir(self.truth, self.truth))
        self.assertEqual(result['rede']['mae'], 0.)
        self.assertEqual(result['rede']['f1_contornos'], 1.)
        self.assertEqual(result['rede']['erro_nitidez'], 0.)
        self.assertEqual(result['rede']['nitidez'], result['nitidez_referencia'])
        for baseline in ('repetir', 'dissolucao'):
            self.assertGreater(result[baseline]['mae'], 0.)
            self.assertLess(result[baseline]['f1_contornos'], 1.)
        json.dumps(result, allow_nan=False)

    def test_ghost_and_missing_are_distinct(self):
        ghost = self.score(np.minimum(self.truth, self.b))
        self.assertIn('linhas_fantasmas_possiveis', ghost['alertas'])
        self.assertAlmostEqual(ghost['rede']['linhas_fantasmas'], .5)
        self.assertEqual(ghost['rede']['contornos_ausentes'], 0.)
        self.assertEqual(ghost['rede']['erro_nitidez'], 0.)
        blank = self.score(np.full_like(self.truth, 249))
        self.assertIn('contornos_ausentes', blank['alertas'])
        self.assertEqual(blank['rede']['linhas_fantasmas'], 0.)
        self.assertEqual(blank['rede']['contornos_ausentes'], 1.)
        self.assertEqual(blank['rede']['f1_contornos'], 0.)

    def test_blur_loses_ink_energy(self):
        blurred = self.score(cv.GaussianBlur(self.truth, (7, 7), 1.5))
        self.assertIn('perda_de_nitidez', blurred['alertas'])
        self.assertLess(blurred['rede']['nitidez'], blurred['nitidez_referencia'])

    def test_smooth_input_and_rgb_mae(self):
        white = np.full_like(self.truth, 255)
        cyan = white.copy()
        cyan[:, :, 0] = 0
        out = q.avaliar(cyan, white, white, white)
        self.assertEqual(out['rede']['mae'], 85)
        self.assertEqual(out['rede']['f1_contornos'], 1.)
        self.assertIn('referencia_sem_contornos', out['alertas'])
        self.assertIn('mae_pior_que_base', out['alertas'])
        json.dumps(out, allow_nan=False)

    def test_temporal_weight_and_worse_prediction(self):
        quarter = cv.addWeighted(self.a, .75, self.b, .25, 0)
        scored = q.avaliar(self.truth, quarter, self.a, self.b, np.float32(.25))
        self.assertEqual(scored['dissolucao']['mae'], 0.)
        self.assertEqual(scored['dissolucao']['f1_contornos'], 1.)
        self.assertIn('contornos_piores_que_base', scored['alertas'])

    def test_alignment_tolerance_and_read_only_arrays(self):
        shifted = drawing(49)
        shifted.flags.writeable = False
        stats = q.medir(shifted, self.truth)
        self.assertEqual(stats['f1_contornos'], 1.)
        self.assertGreater(stats['mae'], 0.)
        view = shifted[:, :, ::-1]
        self.assertEqual(q.medir(view, view.copy())['mae'], 0.)
        np.testing.assert_array_equal(shifted, drawing(49))

    def test_rejects_invalid_input(self):
        for image in (None, self.a[:-1], self.a[:, :, 0], self.a.astype('f'), self.a[:1]):
            with self.assertRaisesRegex(ValueError, 'ENTREMEIO_RGB'):
                self.score(image)
        for t in (0, 1, None, .0, float('nan'), -1, 3):
            with self.assertRaisesRegex(ValueError, 'INSTANTE'):
                q.avaliar(self.truth, self.truth, self.a, self.b, t)


if __name__ == '__main__':
    unittest.main()
