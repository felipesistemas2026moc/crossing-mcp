"""No personal media, external weights or network required."""

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / ".deps"), str(HERE), str(HERE.parent)]

tmp = tempfile.TemporaryDirectory()
root = Path(tmp.name).resolve() / "cosmos"
os.environ.update(TRAVESSIA_MCP_HOME=tmp.name, TRAVESSIA_HOME=tmp.name, CROSSING_COSMOS_ARCHIVE=str(root))
import cosmos_atlas as atlas
import cosmos_catalogo as cat
import cosmos_idioma as idioma
import cosmos_importar as imp
from cosmos_diretor import produzir_cosmos as plano
from cosmos_render import quadros


class Atlas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db = imp.conectar(root)
        for j in range(10):
            data = io.BytesIO()
            arr = np.zeros((512, 1024, 3), np.uint8) + 50
            arr[115:350, 300 + j * 21 : 525 + j * 21] = [220, 120, 170]
            Image.fromarray(arr).save(data, "PNG")
            status = "candidato" if j == 9 else "validado_auto"
            title = "Dunes" if j == 0 else "Martian surface"
            info = dict(
                id=str(j), titulo=title, tema="marte", classe="imagem", autor="fixture", status=status
            )
            imp.registrar(db, root, info, data.getvalue(), ".png", 1024, 512)
        for i, key in enumerate(("terra", "noite", "nuvens")):
            data = io.BytesIO()
            Image.new("RGB", (1024, 512), (30, 55, 70 + i)).save(data, "PNG")
            info = dict(id=key, titulo=key, tema=key, classe="textura", autor="fixture", status="mapa")
            imp.registrar(db, root, info, data.getvalue(), ".png", 1024, 512)
        db.close()
        cls.model = root / "intencao-v1.npz"
        idioma.salvar(cls.model)
        atlas.indexar(root)

    def test_text(self):
        self.assertEqual(plano("A sonda fotografa o planeta vermelho")["planos"][0]["tema"], "marte")
        self.assertEqual(plano("Estrelas cadentes", estilo="simulacao")["planos"][0]["tema"], "meteoro")
        self.assertEqual(cat.assuntos("estamos no planeta vermelho")[0], {"marte"})
        self.assertEqual(cat.assuntos("entre os bracos espirais")[0], {"galaxia"})
        for text in ["nao quero o planeta vermelho", "festa da escola", "pessoas", "luzes no norte de minas"]:
            self.assertFalse(idioma.inferir(text, root))
        with self.assertRaises(FileExistsError):
            idioma.salvar(self.model)
        self.assertIsNone(idioma.inferir("planeta vermelho", root / "empty"))

    def test_inventory(self):
        catlog = cat.catalogo_cosmos("planeta vermelho")
        self.assertEqual(catlog["total"], 13)
        self.assertGreater(catlog["bytes_total"], 0)
        self.assertEqual(catlog["interpretacao"]["tema"], "marte")
        self.assertEqual(catlog["itens"][0]["perfil"]["origem"], "contraste")
        self.assertFalse(plano("Foto real de Marte")["pronto"])
        self.assertFalse(plano("Marte", estilo="filmagem")["pronto"])
        sha = cat.ler("SELECT sha FROM itens WHERE status='candidato'")[0]["sha"]
        self.assertFalse(plano("Marte", fontes=[sha])["pronto"])
        with patch.dict(os.environ, CROSSING_COSMOS_ARCHIVE=str(root / "empty")):
            self.assertEqual(cat.catalogo_cosmos()["total"], 0)
            self.assertFalse(plano("Foto do planeta vermelho")["pronto"])

    def test_context(self):
        self.assertEqual(cat.assuntos("detalhes do relevo marciano")[0], {"marte"})
        self.assertEqual(cat.assuntos("um bercario de estrelas")[0], {"nebulosa"})
        self.assertEqual(cat.assuntos("nuvens jovianas ao longe")[0], {"jupiter"})
        self.assertEqual(cat.assuntos("luzes do sul vistas da orbita")[0], {"aurora"})
        self.assertEqual(cat.assuntos("cortinas verdes das luzes do norte")[0], {"aurora"})
        for s in ("cortinas verdes da sala", "luz verde do semaforo", "personagem marciano"):
            self.assertFalse(cat.assuntos(s)[0], s)

    def test_specific_sources(self):
        from cosmos_diretor import _arquivo

        def pick(tema, script, labels):
            items = [
                dict(sha=str(j), classe=k, titulo=t, termos="", status="revisado")
                for j, (k, t) in enumerate(labels)
            ]
            with patch("cosmos_diretor.candidatos", return_value=items):
                return _arquivo(tema, script, set(), "automatico", "")

        self.assertEqual(
            pick("aurora", "luzes boreais", [("imagem", "Aurora australis"), ("imagem", "Aurora borealis")])[
                "sha"
            ],
            "1",
        )
        self.assertIsNone(pick("aurora", "luzes do sul", [("imagem", "Aurora borealis")]))
        self.assertEqual(pick("lua", "foto da lua", [("arte", "Moon"), ("imagem", "Moon")])["sha"], "1")
        self.assertIsNone(pick("nebulosa", "foto dos pilares da criacao", [("imagem", "Wide field")]))

    def test_diversity_and_focus(self):
        story = "Foto de Marte|Foto de Marte|Foto de Marte"
        doc = plano(story, semente=3)
        self.assertTrue(doc["pronto"], doc["erros"])
        self.assertEqual(doc, plano(story, semente=3))
        self.assertEqual(len({p["midia"]["sha"] for p in doc["planos"]}), 3)
        self.assertGreater(
            len({plano("Foto de Marte", semente=j)["planos"][0]["midia"]["sha"] for j in range(12)}), 1
        )
        for j in range(6):
            p = plano("Dunas do planeta vermelho", estilo="acervo", semente=j)["planos"][0]
            self.assertEqual(p["midia"]["titulo"], "Dunes")
            self.assertEqual(p["interpretacao"]["tema"], "marte")
            self.assertIn("camera", p)
        locked = plano("Marte", fontes=[p["midia"]["sha"]])
        self.assertEqual(locked["planos"][0]["midia"]["sha"], p["midia"]["sha"])

    def test_camera(self):
        for fmt, w, h in [("horizontal", 320, 180), ("vertical", 180, 320), ("quadrado", 192, 192)]:
            p = plano("Foto de Marte", formato=fmt, segundos_por_cena=1)["planos"][0]
            for i in range(30):
                z, x, y = atlas.camera(p["camera"], i / 29, 1024, 512, w, h)
                self.assertTrue(w - 1024 * z <= x <= 0 and h - 512 * z <= y <= 0)
            frames = list(quadros(p, w, h, 24, False))
            self.assertEqual(len(frames), 24)
            self.assertFalse(np.array_equal(frames[0], frames[-1]))

    def test_filter(self):
        item = dict(classe="imagem", tema="sol", largura=2200, altura=1210)
        perfil = dict(phash="abc", scores={"sol": 0.3, "eclipse": 0.23}, brilho=88, contraste=20, detalhe=18)
        self.assertEqual(atlas.validar(item, perfil, set()), "validado_auto")
        self.assertEqual(atlas.validar(item, perfil, {0xABD}), "semelhante")
        perfil["scores"]["rejeitar_cartaz"] = 0.34
        self.assertEqual(atlas.validar(item, perfil, set()), "editorial")
        with self.assertRaises(ValueError):
            atlas.indexar(root, auto=True)

    def test_selector(self):
        x = np.zeros((6, 512))
        x[:, 0] = [1, -1, 0.9, -0.8, 1, -1]
        w = atlas.ajustar_seletor(x[:4], [1, 0, 1, 0])
        self.assertGreater(atlas.aptidao(x[4], w), atlas.aptidao(x[5], w))
        with self.assertRaises(ValueError):
            atlas.ajustar_seletor(x, np.ones(6))


if __name__ == "__main__":
    unittest.main()
