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

    def test_source_never_uses_the_answer(self):
        import cosmos_evidencias as ev

        for i, row in enumerate(self.rows):
            row["titulo"] = ["Solar flare", "Earth from orbit", "Mars crater"][i % 3]
        labels, scores, _, _ = idx.treinar(self.x, self.rows, self.meta, termos=self.prompts)
        combined, covered, model, stats = ev.treinar(self.rows, self.meta, labels, scores)
        self.assertTrue(covered.all())
        self.assertEqual(stats["contexto"]["todos"]["total"], 30)
        self.assertGreaterEqual(stats["contexto"]["todos"]["acertos"], 28)
        self.rows[0].update(tema="terra", arquivo="moon.jpg", id="mercury", autor="Mars")
        changed = ev.treinar(self.rows, self.meta, labels, scores)[0]
        np.testing.assert_allclose(changed[0], combined[0], atol=1e-6)
        _, unchanged, used = ev.prever([ev.representar("", None, labels)], model, scores[:1])
        self.assertFalse(used[0])
        np.testing.assert_array_equal(unchanged, scores[:1])

    def test_descriptions_trained_in_fold_only(self):
        import cosmos_evidencias as ev

        labels = ["sol", "terra", "marte"]
        self.rows[0]["titulo"] = "phraseunique phraseunique"
        self.rows[5]["titulo"] = self.rows[0]["titulo"]
        self.rows[2].update(status="candidato", titulo="candidateonly")
        self.rows[1].update(classe="textura", titulo="textureonly")
        raw = self.x.copy()
        raw[[0, 5]] = [0.2, 0.3, 0.5]
        raw[1] = 0
        predicted, flag, model, report = ev.treinar(self.rows, self.meta, labels, raw)
        self.assertFalse(flag[0] or flag[5])
        np.testing.assert_array_equal(predicted[[0, 5]], raw[[0, 5]])
        self.assertIn("phraseunique", model["vocabulario"])
        self.assertEqual(report["contexto"]["todos"]["total"], 28)
        self.assertEqual(report["texto"]["todos"]["total"], 0)
        self.assertFalse(predicted[1].any())

    def test_threshold_includes_uncertain_and_original_assets(self):
        report = dict(
            amostras=200,
            contexto=dict(acervo=dict(total=100, acertos=86), todos=dict(total=200, acertos=172)),
        )
        idx.exigir_acerto(report, 86)
        for key in ("acervo", "todos"):
            group = report["contexto"][key]
            group["acertos"] -= 1
            with self.assertRaisesRegex(ValueError, "COSMOS_META"):
                idx.exigir_acerto(report, 86)
            group["acertos"] += 1
        report["amostras"] += 1
        with self.assertRaisesRegex(ValueError, "COSMOS_META"):
            idx.exigir_acerto(report, 86)

    def test_specific_event_in_description(self):
        import cosmos_evidencias as ev

        labels = ["galaxia", "colisao", "estrela", "buraco_negro"]
        self.assertEqual(ev.especificidade("Interacting galaxies", "", labels), [0, 1.7, 0, 0])
        self.assertEqual(
            ev.especificidade("Earth observations from the space shuttle", "", ["terra", "nave"]), [1.5, 0]
        )
        self.assertEqual(ev.especificidade("Hubble", "a black hole", labels), [0, 0, 0, 0.6])
        self.assertEqual(ev.especificidade("Galaxy cluster", "", labels), [0, 0, 0, 0])

    def test_observer_and_subject_are_different(self):
        import cosmos_evidencias as ev

        labels = ["saturno", "cassini", "jupiter", "juno", "foguete"]
        moon = ev.especificidade("Saturn photographed by Cassini", "", labels)
        self.assertGreater(moon[0], moon[1])
        self.assertGreater(ev.especificidade("Atmosfera de Júpiter vista por Juno", "", labels)[2], 0)
        self.assertEqual(ev.especificidade("Juno spacecraft en route to Jupiter", "", labels)[2], 0)
        self.assertEqual(ev.especificidade("Jupiter's moon Io", "", labels)[2], 0)
        self.assertGreater(ev.especificidade("Cassini rollout for launch", "", labels)[4], 0)

    def test_legacy_index_order_and_integrity(self):
        import sqlite3
        from contextlib import closing

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for number in (2, 3, 4, 5):
                path = root / f"busca-v{number}.sqlite"
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute(f"PRAGMA user_version={number}")
                    db.execute("CREATE TABLE busca(sha TEXT,dados TEXT)")
                    db.execute("INSERT INTO busca VALUES('q',?)", (json.dumps({"version": number}),))
                self.assertEqual(search.indice(root)["q"]["version"], number)

    def test_image_floor_is_independent_of_source_descriptions(self):
        perfect = dict(total=100, acertos=100)
        report = dict(
            amostras=100,
            contexto=dict(todos=perfect, acervo=perfect),
            visual=dict(todos=perfect, acervo=dict(total=100, acertos=75)),
        )
        idx.exigir_acerto(report, 86)
        idx.exigir_acerto(report, 75, "visual")
        with self.assertRaisesRegex(ValueError, "visual top-1 acervo"):
            idx.exigir_acerto(report, 76, "visual")

    def test_multiscale_and_legacy_predictions(self):
        trained = vis.ajustar(self.x, self.x, np.eye(3, dtype="f"))
        batch = np.tile(self.x, (10, 1))
        scores = vis.prever(batch, trained)
        np.testing.assert_array_equal(scores.argmax(1), batch.argmax(1))
        np.testing.assert_allclose(scores.sum(1), 1, atol=1e-6)
        old = {key: trained[key] for key in ("pesos", "vies", "centros", "local")}
        z = batch @ old["pesos"] + old["vies"]
        z += 10 * (np.exp(4 * (batch @ old["centros"].T - 1)) @ old["local"])
        np.testing.assert_allclose(vis.prever(batch, old), vis.softmax(z / 3), atol=1e-6)

    def test_center_cap_preserves_singletons_and_is_reproducible(self):
        target = np.eye(3, dtype="f")[[0] * 14 + [1] + [2] * 15]
        for budget in (3, 8, 30, 5120):
            trained = vis.ajustar(self.x, target, np.eye(3, dtype="f"), max_centros=budget)
            self.assertEqual(set(trained["classes_centros"]), {0, 1, 2})
            self.assertEqual(len(trained["centros"]), min(len(self.x), budget))
            again = vis.ajustar(self.x, target, np.eye(3, dtype="f"), max_centros=budget)
            np.testing.assert_array_equal(trained["centros"], again["centros"])
        for invalid in (0, 2, 5121, 5.0, True):
            with self.assertRaisesRegex(ValueError, "COSMOS_CENTROS"):
                vis.ajustar(self.x, target, np.eye(3, dtype="f"), max_centros=invalid)

    def test_center_limit_reaches_each_fold_and_full_model(self):
        from unittest.mock import patch

        with patch.object(vis, "ajustar", wraps=vis.ajustar) as fit:
            _, scores, model, report = idx.treinar(self.x, self.rows, self.meta, max_centros=8)
        self.assertEqual([call.kwargs["max_centros"] for call in fit.call_args_list], [8] * 6)
        self.assertEqual(report["max_centros"], 8)
        self.assertEqual(report["centros_visuais"], len(model["centros"]))
        self.assertEqual(len(model["centros"]), 8)
        self.assertEqual(report["avaliadas"], 30)
        np.testing.assert_allclose(scores.sum(1), 1, atol=1e-6)

    def test_contrasts_exclude_private_stills_and_textures(self):
        import cosmos_planos_visuais as shots

        diff = np.zeros((len(shots.PLANOS), 3), dtype="f")
        diff[0] = [1, 0, -1]
        self.rows[-1]["classe"] = "referencia"
        self.rows[-2]["classe"] = "textura"
        shots.medir(self.x, diff, self.rows, self.meta)
        self.assertNotIn("planos", self.meta[-1])
        self.assertNotIn("planos", self.meta[-2])
        self.assertGreater(self.meta[0]["planos"]["global"], self.meta[2]["planos"]["global"])
        before = [m.copy() for m in self.meta]
        self.x[-2:] = 100
        shots.medir(self.x, diff, self.rows, self.meta)
        self.assertEqual(before, self.meta)
        with self.assertRaisesRegex(ValueError, "COSMOS_PLANOS"):
            shots.medir(self.x, diff[:-1], self.rows, self.meta)

    def test_shot_intent_cannot_override_identity(self):
        item = dict(tema="foguete", titulo="Saturn V", termos="")
        pad = dict(planos=dict(lancamento=-1, plataforma=1))
        fire = dict(planos=dict(lancamento=1, plataforma=-1))
        def rank(q, m):
            return search.pontuar(item, q, m, True)

        self.assertIsNone(rank("falcon 9 na plataforma", pad))
        self.assertGreater(rank("na plataforma de lancamento", pad), rank("na plataforma de lancamento", fire))
        self.assertGreater(rank("decolagem", fire), rank("decolagem", pad))
        self.assertEqual(rank("saturn v", pad), rank("saturn v", {}))
        self.assertNotIn("horizonte", search.atributos("horizonte de eventos"))
        self.assertNotIn("horizonte", search.atributos("event horizon"))
        self.assertEqual(search.enquadrar("terra", {"global", "gelo"}, {"global": 5, "gelo": 9}), 7)

    def test_full_disk_beats_circular_terrain_without_changing_cached_scores(self):
        item = dict(tema="marte", titulo="Mars", termos="")
        crop = dict(planos={"global": 0.9}, disco_inteiro=False)
        planet = dict(planos={"global": 0.4}, disco_inteiro=True)
        query = "disco inteiro de marte"
        self.assertGreater(search.pontuar(item, query, planet), search.pontuar(item, query, crop))
        self.assertEqual(crop["planos"], {"global": 0.9})
        self.assertEqual(search.pontuar(item, "marte", crop), search.pontuar(item, "marte", planet))

    def test_visual_fusion_preserves_clip_prior(self):
        aux = np.tile(np.arange(768, dtype="f"), (len(self.x), 1))
        fused, anchors = vis.combinar(self.x, self.x.T, aux)
        np.testing.assert_allclose(fused @ anchors, self.x @ self.x.T, atol=1e-5)
        np.testing.assert_allclose(np.linalg.norm(fused, axis=1), np.ones(len(self.x)), atol=1e-5)
        for bad in (aux[:-1], aux + np.nan):
            with self.assertRaisesRegex(ValueError, "SIGLIP"):
                vis.combinar(self.x, self.x.T, bad)

    def test_siglip_pixel_normalization_and_dimension_check(self):
        from PIL import Image
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "img.png"
            Image.new("RGB", (240, 116), "red").save(file)
            fake = Mock()
            fake.run.return_value = [np.ones((1, 768), dtype="f")]
            out = vis.amostra_siglip(fake, file)
            img = fake.run.call_args.args[1]["pixel_values"]
            self.assertEqual(img.shape, (1, 3, 224, 224))
            np.testing.assert_allclose(img[0, :, 0, 0], [1, -1, -1])
            self.assertAlmostEqual(float(np.linalg.norm(out)), 1.0, places=5)
            fake.run.return_value = [np.zeros((1, 512), dtype="f")]
            with self.assertRaisesRegex(ValueError, "SIGLIP"):
                vis.amostra_siglip(fake, file)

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
