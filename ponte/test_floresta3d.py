"""Spatial and temporal checks for the woodland stage."""
from pathlib import Path
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'), str(HERE)]
import floresta3d
import objetiva3d


def camera(angle=0.):
    return objetiva3d.Camera(288, 162, np.array([0., 1., 0.]), 5., angle, .12, 0., np.float64(39.))


class ForestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events = [dict(segundo=.5, contato=True, ponto=[0., 1.12, 0.])]
        cls.forest = floresta3d.Floresta(1.2, cls.events, 42)

    def test_impact_wake(self):
        cam = camera()
        def sample(t):
            self.forest.depth = np.zeros((cam.h, cam.w), np.float32)
            img = np.zeros((cam.h, cam.w, 3), np.uint8)
            self.forest._wake(img, cam, t)
            return img
        self.assertFalse(sample(.49).any())
        self.assertTrue(sample(.79).any())
        self.assertFalse(sample(1.56).any())
        self.assertFalse(np.array_equal(sample(.61), sample(.97)))

    def test_segment_and_roll(self):
        cam = camera(.19)
        cam.offset = cam.offset.astype(np.float64)
        expected = self.forest.draw(cam, 1.13, [], None)
        z = self.forest.depth.copy()
        self.assertTrue(np.isfinite(z).all())
        self.assertGreater(float(np.ptp(z)), .03)
        self.forest.draw(camera(1.8), .09, [], None)
        np.testing.assert_array_equal(self.forest.draw(cam, 1.13, [], None), expected)
        np.testing.assert_array_equal(self.forest.depth, z)
        # A fresh process rendering just the suffix must produce the same picture.
        new = floresta3d.Floresta(1.2, self.events, 42)
        np.testing.assert_array_equal(new.draw(cam, 1.13, [], None), expected)

    def test_wind_and_fracture(self):
        a = self.forest._geometry(.04)
        b = self.forest._geometry(.39)
        self.assertGreater(np.max(abs(a-b)), .02)
        self.assertTrue(self.forest.broken)
        branch = next(iter(self.forest.broken))
        start, end = self.forest.branches[branch][:2]
        self.assertGreater(a[start:end, :, 1].max(), 1.5)
        for t in (3., 12.):
            self.assertLess(self.forest._geometry(t)[start:end, :, 1].max(), .1)

    def test_splash_history(self):
        def actor(y):
            return dict(ankle_l=[.2, y, 0.], ankle_r=[-.2, .09, 0.])
        frames = [[actor(.2)], [actor(.09)], [actor(.08)]]
        steps = list(floresta3d._steps(frames, 30))
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0][0], 1/30)
        np.testing.assert_array_equal(steps[0][1], [.2, 0., 0.])

    def test_parallax_and_flight(self):
        a = self.forest.draw(camera(), .1, [], None)
        b = self.forest.draw(camera(1.9), .1, [], None)
        self.assertGreater(float(abs(a.astype(float)-b).mean()), 7.)
        image = np.zeros_like(a)
        self.forest.depth.fill(0.)
        self.forest._birds(image, camera(), 1.42)
        self.assertTrue(image.any())

    def test_actors_occluded_by_foreground(self):
        # At these coordinates the known branch lies between camera and target.
        camera_x = objetiva3d.Camera(288, 162, np.array([-4., 1.38, 0.]), 2., 0., 0., 0., 39.)
        def check(z):
            v = np.array([[-4.08, 1.33, z], [-3.92, 1.33, z], [-4., 1.44, z]])
            mesh = v, np.array([[0, 1, 2]]), np.array([0xe94f37])
            _, seen = objetiva3d.compose(camera_x, [mesh], self.forest, 0.,
                                         [{}], None, [], 1, lambda: False)
            return seen[0]
        self.assertTrue(check(1.))
        self.assertFalse(check(-.55))


if __name__ == '__main__':
    unittest.main()
