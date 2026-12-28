"""Fixed-camera acceptance tests. Never read the operator's media."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / ".deps"), str(HERE), str(HERE.parent)]
tmp = tempfile.TemporaryDirectory()
os.environ.update(
    TRAVESSIA_HOME=tmp.name,
    TRAVESSIA_MCP_HOME=tmp.name,
    CROSSING_COSMOS_ARCHIVE=str(Path(tmp.name) / "cosmos"),
)

import cv2 as cv
import numpy as np
from PIL import Image
import filme
import cosmos_campos as campos
import cosmos_movimento as mov
import cosmos_importar as imp
from cosmos_catalogo import raiz
from cosmos_diretor import produzir_cosmos as plano
from cosmos_render import movimento


class Interno(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        imp.conectar(raiz()).close()
        rng = np.random.default_rng(152)
        rgb = rng.integers(0, 248, (180, 320, 3), dtype=np.uint8)
        y, x = np.ogrid[-90:90, -160:160]
        rgb[x * x + y * y > 74**2] = 0
        cls.rgb = rgb
        cls.path = filme.pasta("midia") / "test.png"
        Image.fromarray(rgb).save(cls.path)
        Image.new("RGB", (320, 180)).save(cls.path.parent / "empty.png")

    def test_all_kernels_repeatable_in_random_order(self):
        for name in mov.TEMAS:
            with self.subTest(name=name):
                opts = dict(centro=[0.5, 0.5], efeito=name, disco=[0.5, 0.5, 74 / 180], intensidade=1.0)

                def factory():
                    return campos.preparar(self.rgb, opts, 320, 180, np.random.default_rng(102))

                fn = factory()
                a = fn(0.23, 1, 0, 0)
                b = fn(0.65, 1, 0, 0)
                self.assertEqual(a.dtype, np.uint8)
                self.assertEqual(a.shape, self.rgb.shape)
                self.assertGreater(cv.absdiff(a, b).max(), 3)
                np.testing.assert_array_equal(a, fn(0.23, 1, 0, 0))
                np.testing.assert_array_equal(a, factory()(0.23, 1, 0, 0))

    def test_motion_preflight_and_silhouette(self):
        p = plano(
            "Terra em rotação", fontes=["midia/test.png"], camera_fixa=True, movimento_interno="obrigatorio"
        )
        self.assertTrue(p["pronto"], p["erros"])
        shot = p["planos"][0]
        self.assertEqual(shot["movimento"]["efeito"], "rotacao")
        self.assertGreater(shot["movimento"]["previa"]["fracao_alterada"], 0.015)
        fn = movimento(shot, 320, 180)
        a, b = fn(0), fn(1)
        np.testing.assert_array_equal(a[:, :70], b[:, :70])
        self.assertGreater(cv.absdiff(a, b)[:, 120:200].mean(), 9)
        self.assertIn("Simulação", shot["classe"])

    def test_original_stays_fixed(self):
        for kw in (
            dict(movimento_interno="desligado"),
            dict(efeitos=["original"]),
            dict(estilo="observacional"),
        ):
            shot = plano("Terra", fontes=["midia/test.png"], camera_fixa=True, **kw)["planos"][0]
            self.assertNotIn("movimento", shot)
            fn = movimento(shot, 320, 180)
            np.testing.assert_array_equal(fn(0), fn(1))

    def test_no_silent_fallback(self):
        with patch("tarefas.iniciar") as submit:
            for kw in (
                dict(efeitos=["bad"]),
                dict(efeitos=["rotacao"], estilo="observacional"),
                dict(efeitos=["plasma"], movimento_interno="desligado"),
                dict(movimento_interno="obrigatorio"),
                dict(intensidade=float("nan")),
            ):
                p = plano("Terra", fontes=["midia/empty.png"], validar_apenas=False, **kw)
                self.assertFalse(p["pronto"])
                self.assertTrue(p["erros"])
            with self.assertRaisesRegex(ValueError, "COSMOS_EFEITOS"):
                plano("Terra|Júpiter", efeitos=["nebulosa"])
            submit.assert_not_called()

    def test_invalid_contexts(self):
        for subject, title, effect in (
            ("asteroide", "Laboratory sample of Bennu", "mares"),
            ("venus", "Impact Crater Isabella", "vortice"),
            ("saturno", "Cassini in Saturn A Ring", "vortice"),
            ("sol", "Press conference", "plasma"),
        ):
            self.assertIsNone(mov.inspecionar(self.path, subject, title, effect))
        self.assertIsNone(mov.circulo(np.full((120, 180), 140, np.uint8)))

    def test_out_of_frame_is_not_motion(self):
        with patch("cosmos_render.movimento", return_value=lambda t: self.rgb):
            with self.assertRaisesRegex(ValueError, "COSMOS_MOVIMENTO"):
                mov.medir({"movimento": {}}, 320, 180)

    def test_mapping(self):
        for phrase, subject, fx in (
            ("terra girando", "terra", "rotacao"),
            ("tidal stretch", "asteroide", "mares"),
            ("lente gravitacional", "galaxia", "lente"),
            ("tempestade", "jupiter", "vortice"),
        ):
            self.assertEqual(mov.intencao(phrase, subject, "automatico"), fx)
            self.assertEqual(mov.intencao(phrase, subject, "original"), "original")


if __name__ == "__main__":
    unittest.main()
