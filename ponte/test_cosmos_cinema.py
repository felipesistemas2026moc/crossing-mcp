"""All projection and planning regressions run offline with generated test fixtures."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import cv2 as cv

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import cosmos_cinema as cinema
from cosmos_qualidade import Audit
from cosmos_render import quadros


class Cinema(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.enterContext(patch.dict(os.environ, CROSSING_COSMOS_ARCHIVE=str(self.root)))
        self.enterContext(patch("cosmos_cinema.resumo", side_effect=dict))
        self.maps = {k: dict(tema=k, sha=k) for k in cinema.PLANETAS}
        self.enterContext(
            patch("cosmos_cena3d.textura", side_effect=lambda _: np.full((96, 192, 3), 128, np.uint8))
        )

    def plan(self, s, style="automatico"):
        return cinema.planejar(s, style, "automatico", False, self.maps)

    def frames(self, p, n=3):
        p.update(quadros=n, semente=42, intensidade=1.0)
        return list(quadros(p, 256, 144, 24, False))

    def test_recipes(self):
        with patch("cosmos_cinema.asset", return_value=None):
            for key, prompt in cinema.SCENES.items():
                with self.subTest(prompt=prompt):
                    p = self.plan(prompt)
                    self.assertEqual(key, p["direcao"]["cena"])
                    if p["direcao"]["atlas"]:
                        continue
                    a, b, c = self.frames(p)
                    self.assertEqual(a.shape, (144, 256, 3))
                    self.assertEqual(c.dtype, np.uint8)
                    self.assertFalse(np.array_equal(a, c))

    def test_no_asset(self):
        for k in ["modelo", "aterrissagem", "terreno"]:
            with self.assertRaisesRegex(ValueError, "COSMOS_ATLAS"):
                self.plan(cinema.SCENES[k])

    def test_controlled(self):
        for s in [
            "Black hole seen from above",
            "Choque de dois asteroides com fragmentos",
            "Experimento de dupla fenda em laboratório 3D",
        ]:
            first = self.frames(self.plan(s))
            second = self.frames(self.plan(s))
            for a, b in zip(first, second):
                np.testing.assert_array_equal(a, b)

    def test_view(self):
        for name in ("Buraco negro", "Satélite 3D sobre a Terra"):
            a = self.frames(self.plan(name + " de cima"))
            b = self.frames(self.plan(name + " de perfil"))
            for j, k in zip(a, b):
                self.assertGreater(cv.absdiff(j, k).mean(), 1.0)

    def test_unsafe_requests(self):
        for s in [
            "Pouso em Júpiter",
            "pousar na superfície de Saturno",
            "Buraco negro de perfil e de cima",
            "nave decola na Lua entre nuvens",
            "experimento de dupla fenda em laboratório 3D fotorrealista",
        ]:
            with self.subTest(s=s), self.assertRaises(ValueError):
                self.plan(s)

    def test_legacy(self):
        for s in [
            "Interferência de dupla fenda",
            "Supernova",
            "Satélite 3D sobre a Terra",
            "Voo entre nuvens de Vênus",
        ]:
            self.assertIsNone(self.plan(s))
        self.assertIsNone(self.plan("Juno passa perto de Júpiter", "observacional"))

    def test_path(self):
        d = self.plan(
            "Uma nave atravessa os anéis de Saturno, desvia de grandes blocos de gelo e mergulha na atmosfera do planeta"
        )["direcao"]
        self.assertEqual(d["etapas"], ["aproximacao", "passagem", "desvio", "atmosfera"])

    def test_audit(self):
        a = Audit(12)
        for _ in range(12):
            a.add(np.zeros((92, 164, 3), np.uint8))
        self.assertEqual(a.report(dict(motor="foto", quadros=12))["maior_sequencia"], 11)
        with self.assertRaisesRegex(ValueError, "congelado"):
            a.report(dict(motor="cinema", quadros=12))

    def test_tampered(self):
        base = self.root / "cinema-v1"
        base.mkdir()
        (base / "index.json").write_text('{"lua.png":"x"}')
        (base / "lua.png").write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "alterado"):
            cinema.asset("lua")

    def test_sound(self):
        import wave
        from cosmos_propulsao import propulsao

        p = self.plan("Foguete decola da Terra com som de propulsão")
        p.update(quadros=24, semente=42)
        f = propulsao(dict(fps=24, planos=[p]), self.root)
        with wave.open(str(f)) as fp:
            self.assertEqual(fp.getnframes(), 48000)
            self.assertGreater(np.std(np.frombuffer(fp.readframes(48000), dtype="<i2")), 50)
        self.assertIsNone(
            propulsao(dict(fps=24, planos=[self.plan("Foguete decola da Terra sem som")]), self.root)
        )

    def test_motion_metrics(self):
        from cosmos_qualidade import features

        samples = [np.roll(np.eye(90, 160, dtype=np.uint8) * 255, i, axis=1) for i in range(10)]
        self.assertTrue(np.all(np.isfinite(features(samples))))

    def test_composite(self):
        p = self.plan(
            "Uma nave atravessa os anéis de Saturno, desvia dos blocos de gelo e entra na atmosfera"
        )
        seq = self.frames(p, 8)
        self.assertTrue(all(cv.absdiff(a, b).mean() > 0.05 for a, b in zip(seq, seq[1:])))


if __name__ == "__main__":
    unittest.main()
