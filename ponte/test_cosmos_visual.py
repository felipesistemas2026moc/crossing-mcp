"""Regression tests with synthetic embeddings. No network or personal assets."""

from pathlib import Path
import json
import sys
import tempfile
import unittest

import numpy as np

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here / ".deps"), str(here), str(here.parent)]

import cosmos_visual as vis
import cosmos_indexar as idx
import cosmos_busca as search


class Visual(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(
                sha=f"{i:016x}" + "0" * 48,
                tema=("sol", "terra", "marte")[i % 3],
                titulo="Example",
                classe="imagem",
                status="revisado",
                largura=128,
                altura=96,
            )
            for i in range(30)
        ]
        self.x = np.tile(np.eye(3, dtype="f"), (10, 1))
        self.meta = [{} for _ in self.rows]
        self.prompts = {"sol": self.x[0], "terra": self.x[1], "marte": self.x[2]}

    def test_holdout_and_duplicates(self):
        self.meta[3]["phash"] = self.meta[0]["phash"] = "f" * 16
        first = idx.treinar(self.x, self.rows, self.meta, termos=self.prompts)
        self.assertEqual(first[-1]["grupos"], 29)
        self.assertEqual(first[-1]["avaliadas"], 30)
        self.assertGreaterEqual(first[-1]["acertos"], 28)
        for i in (0, 3):
            self.rows[i].update(tema="terra", titulo="changed")
        second = idx.treinar(self.x, self.rows, self.meta, termos=self.prompts)
        np.testing.assert_allclose(first[1][[0, 3]], second[1][[0, 3]], atol=1e-6)

    def test_no_texture_or_candidate_in_training(self):
        self.rows[0].update(status="candidato", tema="unknown")
        self.rows[1].update(classe="textura", status="mapa")
        labels, scores, model, report = idx.treinar(self.x, self.rows, self.meta)
        self.assertNotIn("unknown", labels)
        self.assertEqual(report["amostras"], 28)
        self.assertEqual(report["avaliadas"], 28)
        self.assertEqual(float(scores[1].sum()), 0.0)
        self.assertAlmostEqual(float(scores[0].sum()), 1.0, places=5)
        np.testing.assert_allclose(vis.prever(self.x[:1], model)[0], scores[0], atol=1e-6)

    def test_floor_counts_groups_and_missing_topics(self):
        self.assertEqual(
            vis.cobertura(self.rows, self.meta, self.prompts, 10), dict(sol=10, terra=10, marte=10)
        )
        with self.assertRaisesRegex(ValueError, "venus"):
            vis.cobertura(self.rows, self.meta, ["venus"], 10)
        self.rows[1]["status"] = "candidato"
        self.rows[2]["classe"] = "textura"
        self.meta[3]["phash"] = self.rows[0]["sha"]
        with self.assertRaisesRegex(ValueError, "COSMOS_COBERTURA"):
            vis.cobertura(self.rows, self.meta, self.prompts, 10)
        self.assertEqual(vis.cobertura(self.rows, self.meta), dict(sol=9, terra=9, marte=9))

    def test_private_reference_never_enters_the_search_table(self):
        import hashlib, sqlite3
        from contextlib import closing
        from unittest.mock import patch
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            img = root / "sample.png"
            Image.new("RGB", (56, 56), "red").save(img)
            sha = hashlib.sha256(img.read_bytes()).hexdigest()
            new = img.rename(root / (sha + ".png"))
            entry = dict(
                sha=sha,
                arquivo=new.name,
                tema="sol",
                autor="test",
                pagina="fixture",
                licenca="test",
                titulo="test",
            )
            (root / "manifesto.json").write_text(json.dumps([entry]))
            file = root / "data.npz"
            np.savez(
                file,
                x=np.vstack((self.x, self.x[0])),
                metadados=["{}"] * 31,
                ids=[r["sha"] for r in self.rows] + [sha],
            )
            dest = root / "busca-v3.sqlite"
            with patch.object(idx.cat, "ler", return_value=self.rows):
                with self.assertRaisesRegex(ValueError, "COSMOS_COBERTURA"):
                    idx.montar(file, dest, refs=root, minimo_por_tema=10)
                self.assertFalse(dest.exists())
                report = idx.montar(file, dest, refs=root)
            self.assertEqual(report["amostras"], 31)
            self.assertEqual(search.cobertura(root)["sol"], 11)
            self.assertEqual(len(search.indice(root)), 30)
            self.assertNotIn(sha, search.indice(root))
            with closing(sqlite3.connect(dest)) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            new.write_bytes(b"x")
            with self.assertRaisesRegex(ValueError, "digest"):
                idx.referencias(root)

    def test_invalid(self):
        for matrix in (self.x[:-1], self.x + np.nan):
            with self.assertRaises(ValueError):
                idx.treinar(self.x, self.rows, self.meta, inteira=matrix)
        with self.assertRaises(ValueError):
            idx.treinar(self.x, [dict(r, status="candidato") for r in self.rows], self.meta)

    def test_abstain_and_keep_provenance(self):
        a = np.array([[0.34, 0.33, 0.33], [0.995, 0.003, 0.002]])
        self.assertEqual(vis.confianca(a).tolist(), [False, True])
        self.assertFalse(vis.confianca(np.ones((1, 1)))[0])
        flag = vis.descrever(a[1], ["sol", "terra", "marte"], False, "terra")
        self.assertEqual(flag["motivo"], "divergencia")
        self.assertEqual(flag["sugestoes"][0], "sol")
        item = dict(titulo="Asteroid Vesta", tema="asteroide", status="validado_auto")
        self.assertIsNone(search.pontuar(item, "asteroide apophis", dict(classificacao=flag)))
        self.assertEqual(item["tema"], "asteroide")

    def test_one_group_is_not_a_benchmark(self):
        labels, scores, model, report = idx.treinar(self.x[:1], self.rows[:1], [{}])
        self.assertEqual(report["avaliadas"], 0)
        self.assertEqual(report["acertos"], 0)
        self.assertTrue(np.isfinite(scores).all())


if __name__ == "__main__":
    unittest.main()
