"""Small synthetic inputs. No archive or GPU required."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import cosmos_voo as voo
from cosmos_render import quadros


def plan():
    return {
        "planos": [
            {
                "motor": "tunel",
                "texto": "cabine e buraco de minhoca",
                "semente": 11,
                "quadros": 4,
                "avisos": [],
            },
            {
                "motor": "tunel",
                "texto": "travessia do buraco de minhoca",
                "semente": 91,
                "quadros": 8,
                "avisos": [],
            },
        ]
    }


class Flight(unittest.TestCase):
    def test_opt_in(self):
        for args in (
            ("observacional", "automatico", None, False, None),
            ("automatico", "desligado", None, False, None),
            ("automatico", "automatico", ["original"] * 2, False, None),
            ("automatico", "automatico", None, True, None),
            ("automatico", "automatico", None, False, ["a", "b"]),
        ):
            p = plan()
            voo.planejar(p, *args)
            self.assertEqual(p, plan())
        p = plan()
        p["planos"][0]["texto"] = "túnel"
        voo.planejar(p, "automatico", "automatico", None, False, None)
        self.assertNotIn("viagem", p["planos"][0])

    def test_one_clock(self):
        p = plan()
        voo.planejar(p, "automatico", "automatico", None, False, None)
        a, b = p["planos"]
        self.assertEqual(a["viagem"]["seed"], b["viagem"]["seed"])
        self.assertAlmostEqual(b["viagem"]["step"], 8 / 11)
        self.assertAlmostEqual(b["viagem"]["step"] + b["viagem"]["span"], 2)
        frames = list(quadros(a, 160, 90, 24, False))
        self.assertEqual(len(frames), 4)
        self.assertTrue(np.array_equal(frames[2], next(quadros(a, 160, 90, 24, True))))
        self.assertFalse(np.array_equal(frames[0], frames[3]))

    def test_assets(self):
        p = plan()
        s = dict(
            p["planos"][0],
            motor="globo",
            mundo="exoplaneta",
            texto="nascer do sol",
            exoplaneta={"pl_name": "Test b", "pl_rade": 1.2},
            mapas=[{"tema": "marte", "sha": "test"}],
        )
        p["planos"].append(s)
        voo.planejar(p, "automatico", "automatico", None, False, None)
        self.assertEqual(s["viagem"]["kind"], "aurora")
        with patch.object(voo, "textura", return_value=np.ones((32, 64, 3), np.uint8)):
            frame = next(quadros(s, 100, 180, 24, True))
        self.assertEqual(frame.shape, (180, 100, 3))
        before = frame.copy()
        voo._escort(frame, 0.2)
        self.assertFalse(np.array_equal(before, frame))


if __name__ == "__main__":
    unittest.main()
