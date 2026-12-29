"""Offline lab tests. Isolate all catalogs and use only synthetic data."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2 as cv
import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import cosmos_biblioteca as lab
from cosmos_catalogo import catalogo_cosmos
from cosmos_diretor import produzir_cosmos
from cosmos_gerar_laboratorio import importar, produzir
from cosmos_laboratorio import _barrier, preparar
from cosmos_render import quadros


class Lab(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name).resolve()
        env = patch.dict(
            os.environ, CROSSING_COSMOS_ARCHIVE=str(self.root), CROSSING_COSMOS_INDEX=str(self.root)
        )
        env.start()
        self.addCleanup(env.stop)
        cv.setNumThreads(1)

    def test_search_and_pagination(self):
        first = catalogo_cosmos("mecânica quântica", limite=10)["laboratorio"]
        self.assertEqual(first["encontrados"], 20)
        other = catalogo_cosmos("quantum", limite=10, inicio=first["proximo"])["laboratorio"]
        self.assertIsNone(other["proximo"])
        self.assertEqual(len({p["id"] for p in first["itens"] + other["itens"]}), 20)
        self.assertEqual(catalogo_cosmos("Rabi")["laboratorio"]["itens"][0]["id"], "rabi")
        self.assertFalse(catalogo_cosmos("double slit", classe="imagem")["laboratorio"]["itens"])
        self.assertEqual(catalogo_cosmos("roteiros")["encontrados"], len(lab.SEQUENCIAS))
        self.assertFalse(catalogo_cosmos("dupla fenda", classe="filmagem")["itens"])

    def test_bilingual_plans(self):
        for j in (1, 2):
            script = " | ".join(row[j] for row in lab.ITENS.values())
            plan = produzir_cosmos(script, camera_fixa=True, segundos_por_cena=2)
            self.assertTrue(plan["pronto"], plan["erros"])
            self.assertEqual([p["tema"] for p in plan["planos"]], list(lab.ITENS))
            self.assertTrue(all(p["motor"] == "laboratorio" for p in plan["planos"]))
        self.assertEqual(lab.reconhecer("dupla fenda com detector de caminho"), "which")
        self.assertEqual(lab.reconhecer("Efeito túnel"), "barrier")
        self.assertIsNone(lab.reconhecer("Pulsaridade"))
        self.assertIsNone(lab.plano("Lente gravitacional do buraco negro", "automatico", "automatico"))

    def test_no_silent_replacement(self):
        for text, kwargs in [
            ("filmagem real de dupla fenda", {}),
            ("dupla fenda", {"estilo": "observacional"}),
            ("dupla fenda", {"estilo": "filmagem"}),
            ("dupla fenda", {"estilo": "acervo"}),
            ("pulsar", {"efeitos": ["imersao"]}),
            ("anel de Einstein", {"efeitos": ["rotacao"]}),
            ("oscilação de Rabi e tunelamento quântico", {}),
            ("satélite 3D sobre a Terra", {}),
            ("trânsito de exoplaneta Kepler 186 f", {}),
            ("foto real de orbital 2p", {}),
            ("dupla fenda", {"fontes": ["f" * 64]}),
        ]:
            p = produzir_cosmos(text, **kwargs)
            self.assertFalse(p["pronto"], (text, kwargs))
            self.assertTrue(p["erros"])

    def test_internal_motion(self):
        for key in lab.ITENS:
            for w, h in ((336, 192), (192, 336), (192, 192)):
                with self.subTest(key=key, size=(w, h)):
                    p = {"motor": "laboratorio", "tema": key, "semente": 5, "quadros": 12}
                    frames = list(quadros(p, w, h, 24, False))
                    self.assertEqual(len(frames), 12)
                    self.assertTrue(all(f.shape == (h, w, 3) and f.dtype == np.uint8 for f in frames))
                    self.assertGreaterEqual(len({f.tobytes() for f in frames}), 5)
                    first = preparar(p, w, h)(0)
                    self.assertTrue(np.array_equal(first, frames[0]))
                    self.assertTrue(
                        np.array_equal(next(quadros(p, w, h, 24, True)), frames[int(0.59 * len(frames))])
                    )

    def test_reflected_and_transmitted(self):
        p = abs(_barrier()) ** 2
        self.assertLess(np.ptp(p.sum(axis=1)) / p[0].sum(), 0.01)
        for part in np.split(p[-1, :-1], 2):
            self.assertGreater(part.sum() / p[0].sum(), 0.1)

    def test_clip_round_trip(self):
        import json

        stage = self.root / "stage"
        stage.mkdir()
        row = produzir(stage, "bell")
        (stage / "manifest.json").write_text(json.dumps([row]), encoding="utf-8")
        importar(stage, self.root, ["bell"])
        from contextlib import closing
        import sqlite3

        with closing(sqlite3.connect(self.root / "catalogo.sqlite")) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "delete")
        items = catalogo_cosmos("Bell", classe="animacao")
        self.assertEqual(items["encontrados"], 1)
        self.assertEqual(items["itens"][0]["sha"], row["sha"])
        kwargs = {"fontes": [row["sha"]]}
        self.assertFalse(produzir_cosmos("Bell", estilo="observacional", **kwargs)["pronto"])
        self.assertFalse(produzir_cosmos("Bell", segundos_por_cena=7, **kwargs)["pronto"])
        p = produzir_cosmos("Correlações de Bell", estilo="acervo", formato="vertical")
        self.assertTrue(p["pronto"], p["erros"])
        self.assertEqual(p["duracao"], 6)
        shot = p["planos"][0]
        self.assertEqual(shot["motor"], "animacao")
        self.assertEqual(shot["midia"]["sha"], row["sha"])
        image = next(quadros(shot, 192, 336, 24, True))
        self.assertEqual(image.shape, (336, 192, 3))
        self.assertGreater(image.max(), 100)
        target = self.root / row["sha"][:2] / (row["sha"] + ".mp4")
        target.write_bytes(b"incomplete")
        self.assertFalse(produzir_cosmos("Bell", **kwargs)["pronto"])


if __name__ == "__main__":
    unittest.main()
