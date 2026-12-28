"""Compare actual elapsed-time samples of generated test patterns at two frame rates."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / '.deps'), str(HERE), str(HERE.parent)]

import cv2 as cv
import numpy as np

import filme
import midia
import revisao_roteiro as review


SHOTS = [dict(plano=1, inicio=0, segundos=1), dict(plano=2, inicio=1, segundos=2)]


def _video(path, fps, channel, seconds=3):
    # Brightness encodes time, and colour identifies the source version.
    frames = np.zeros((fps * seconds, 90, 160, 3), np.uint8)
    frames[:, :, :, channel] = (50 + 60 * np.arange(len(frames)) / fps)[:, None, None]
    subprocess.run(midia.BASE + ['-f', 'rawvideo', '-s', '160x90', '-pix_fmt', 'bgr24',
                   '-r', str(fps), '-i', 'pipe:0', '-c:v', 'libx264', '-crf', '15',
                   '-threads', '2', '-pix_fmt', 'yuv420p', str(path)],
                   input=frames.tobytes(), check=True, timeout=20, creationflags=midia.FLAGS)
    return path


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='crossing-storyboard-test-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for module in (filme, midia):
            home = patch.object(module, 'HOME', self.root)
            home.start()
            self.addCleanup(home.stop)

    def test_same_instants_at_different_fps(self):
        current = _video(self.root / 'current.mp4', 24, 2)
        previous = _video(self.root / 'previous.mp4', 12, 0)
        originals = [v.read_bytes() for v in (current, previous)]
        report = review.previa(current, SHOTS, previous, lambda: False)
        self.assertEqual(originals, [v.read_bytes() for v in (current, previous)])
        self.assertTrue(report['comparativa'])
        self.assertEqual(report['ordem'], ['anterior', 'atual'])
        self.assertEqual(report['miniaturas'], 12)
        self.assertTrue(report['fonte'].startswith('gerados/revisao-'))
        jpeg = filme.recurso(report['fonte'], ('.jpg',)).read_bytes()
        sheet = cv.imdecode(np.frombuffer(jpeg, np.uint8), cv.IMREAD_COLOR)
        self.assertEqual(report['dimensoes'], list(sheet.shape[1::-1]))
        w, h, bw, bh, cols = review._layout(2, 2, 160, 90)
        times = ((1/6, 1/2, 5/6), (4/3, 2, 8/3))
        for shot, instants in enumerate(times):
            for pos, t in enumerate(instants):
                self.assertAlmostEqual(report['amostras'][shot]['tempos_s'][pos], t, places=5)
                for row, channel in enumerate((0, 2)):
                    y = shot // cols * bh + review._GAP + row * (h + review._LABEL) + review._LABEL + h // 2
                    x = shot % cols * bw + review._GAP + pos * (w + review._GAP) + w // 2
                    pixel = sheet[y, x]
                    self.assertAlmostEqual(int(pixel[channel]), 50 + 60*t, delta=7)
                    self.assertLess(int(pixel[2 - channel]), 8)

    def test_single_version(self):
        current = _video(self.root / 'only.mp4', 24, 1)
        report = review.previa(current, SHOTS, None, lambda: False)
        self.assertFalse(report['comparativa'])
        self.assertEqual(report['ordem'], ['atual'])
        self.assertEqual(report['miniaturas'], 6)

    def test_no_publication_on_error_or_cancellation(self):
        path = _video(self.root / 'short.mp4', 24, 0, seconds=1)
        with patch.object(midia, 'publicar') as publish:
            with self.assertRaises(ValueError):
                review.previa(path, SHOTS, None, lambda: False)
            with self.assertRaises(InterruptedError):
                review.previa(path, SHOTS, None, lambda: True)
            with patch.object(cv, 'imencode', wraps=cv.imencode) as encoder:
                with self.assertRaises(InterruptedError):
                    review.previa(path, SHOTS[:1], None, lambda: encoder.called)
            publish.assert_not_called()

    def test_extent_and_budget(self):
        for broken in ([], SHOTS[::-1], SHOTS * 34, [dict(inicio=0, segundos=0)]):
            with self.assertRaises(ValueError):
                review._samples(broken)
        for aspect in ((16, 9), (1, 1), (9, 16)):
            for count in (1, 4, 21, 64):
                for versions in (1, 2):
                    w, h, bw, bh, cols = review._layout(count, versions, *aspect)
                    x, y = cols * bw, ((count + cols - 1) // cols) * bh
                    self.assertLessEqual(max(x, y), 4096)
                    self.assertLessEqual(x*y, 8_000_000)
                    self.assertGreaterEqual(min(w, h), 64)

    def test_maximum_portrait_comparison(self):
        source = self.root / 'portrait.mp4'
        subprocess.run(midia.BASE + ['-f', 'lavfi', '-i', 'testsrc2=size=54x96:rate=24:duration=64',
                       '-c:v', 'libx264', '-threads', '2', '-pix_fmt', 'yuv420p', str(source)],
                       check=True, timeout=25, creationflags=midia.FLAGS)
        shots = [dict(plano=i+1, inicio=i, segundos=1) for i in range(64)]
        report = review.previa(source, shots, source, lambda: False)
        self.assertEqual(report['miniaturas'], 384)
        self.assertEqual(report['amostras'][-1]['plano'], 64)
        self.assertLessEqual(max(report['dimensoes']), 4096)


if __name__ == '__main__':
    unittest.main()
