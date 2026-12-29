"""Synthetic studies. No operator footage or trained weights required."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cv2 as cv
import numpy as np

import cosmos_clipes as clipes
import cosmos_movimento as mov
import cosmos_temporal as net


class Estudo(unittest.TestCase):
    def test_routing_and_observation(self):
        for text, subject, action in [
            ("disco de acrecao", "buraco_negro", "disco_relativistico"),
            ("erupcao solar", "sol", "arcos_coronais"),
            ("duas estrelas binarias", "estrela", "binarias"),
            ("quilonova", "estrela", "quilonova"),
            ("jato polar", "buraco_negro", "jatos_polares"),
            ("em expansao", "supernova", "ejecta"),
        ]:
            self.assertEqual(mov.intencao(text, subject, "automatico"), action)
            self.assertEqual(mov.intencao(text, subject, "original"), "original")
            with self.assertRaisesRegex(ValueError, "ORIGINAL"):
                mov.politica(text, "observacional", "automatico", action, 1)
        self.assertEqual(mov.intencao("em expansao", "universo", "automatico"), "automatico")

    def test_training_by_family_and_veto(self):
        rows = []
        for i in range(3):
            for k, action in enumerate(net.EFEITOS[:2]):
                rows.append(dict(sinal=[float(k)]*net.DIM, curva=list(np.linspace(0, 1, 9)),
                                 familia=str(i), sha256=str(len(rows)), efeito=action, visual=[.125]*64))
        with self.assertRaises(ValueError):
            net.ajustar(rows[:4])
        model, report = net.ajustar(rows)
        self.assertEqual(report["resumo"]["familias_avaliadas"], 3)
        self.assertEqual(report["resumo"]["acertos"], 6)
        self.assertNotIn("sha256", json.dumps(model))
        lum = np.ones((50, 50), dtype="uint8")
        with patch.object(net, "banco", return_value=model):
            self.assertEqual(net.buscar(lum, {"ejecta"})["criterio"], "referencia_temporal")
            model["resumo"]["habilitados"] = []
            self.assertIsNone(net.buscar(lum, {"ejecta"}))
            self.assertEqual(net.buscar(lum, {"ejecta"}, True)["criterio"], "pedido")
        for r in rows:
            r["sim"] = [.15 + .1*(k == r["efeito"]) for k in net.EFEITOS]
        calibrated, result = net.ajustar(rows)
        self.assertEqual(result["resumo"]["classificador"], "clip_calibrado")
        self.assertEqual(result["resumo"]["acertos"], 6)
        with patch.object(net, "banco", return_value=calibrated):
            self.assertEqual(net.buscar(lum, {"ejecta"})["criterio"], "referencia_temporal")
        with self.assertRaises(ValueError):
            net.prever(calibrated, [], [0])

    def test_sequence_bounds(self):
        seq = dict(limites=[.48, .7, 1], ritmos=[np.linspace(0, 1, 9).tolist()]*3)
        with patch.object(net, "banco", return_value={"sequencia":seq}):
            self.assertEqual(net.sequencia()["criterio"], "sequencia_curada")
            seq["limites"][1] = .2
            self.assertFalse(net.sequencia())

    def test_extract_and_measure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = root / "src.mp4"
            vf = clipes.imageio_ffmpeg.write_frames(str(raw), (128, 96), fps=24, codec="libx264")
            vf.send(None)
            for j in range(48):
                img = np.zeros((96, 128, 3), np.uint8)
                cv.circle(img, (64, 48), 5+j//2, (230, 180, 80), 2)
                vf.send(img.tobytes())
            vf.close()
            item = dict(arquivo=raw.name, familia="simulation", efeito="ejecta",
                        origem="test", credito="test", natureza="test",
                        descricao="expansion", inicio=.25, fim=1.75)
            manifest = root / "cuts.json"
            manifest.write_text(json.dumps([item]), "utf-8")
            clip = clipes.recortar(manifest, root/"out")[0]
            self.assertAlmostEqual(clip["quadros"], 36, delta=1)
            metric = clipes.descrever(root/"out"/clip["arquivo"])
            self.assertEqual(len(metric["sinal"]), net.DIM)
            self.assertTrue(np.all(np.diff(metric["curva"]) > 0))
            item["fim"] = 8
            manifest.write_text(json.dumps([item]), "utf-8")
            with self.assertRaisesRegex(ValueError, "Truncated"):
                clipes.recortar(manifest, root/"bad")


if __name__ == "__main__":
    unittest.main()
