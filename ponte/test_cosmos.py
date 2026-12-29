"""Offline tests with synthetic data. Never read or write an operator's archive."""

import io
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / ".deps"), str(HERE), str(HERE.parent)]
tmp = tempfile.TemporaryDirectory()
os.environ.update(
    TRAVESSIA_MCP_HOME=tmp.name,
    TRAVESSIA_HOME=tmp.name,
    CROSSING_COSMOS_ARCHIVE=str(Path(tmp.name) / "cosmos"),
)
import cosmos_importar as imp
import filme
import midia
from cosmos_catalogo import catalogo_cosmos, raiz
from cosmos_diretor import executar
from cosmos_diretor import produzir_cosmos as plano
from cosmos_render import quadros


class Cosmos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db = imp.conectar(raiz())
        try:

            def put(t, k, estado, txt):
                data = io.BytesIO()
                Image.new("RGB", (1040, 520), (len(t) * 15, put.index, 185)).save(data, "PNG")
                put.index += 1
                meta = dict(id=txt, titulo=txt, tema=t, classe=k, autor="unit", status=estado)
                assert imp.registrar(db, raiz(), meta, data.getvalue(), ".png", 1040, 520)
                assert not imp.registrar(db, raiz(), meta, data.getvalue(), ".png", 1040, 520)

            put.index = 1
            for t in imp.MAPS:
                put(t, "textura", "map", t)
            db.execute("update itens set status='mapa' where status='map'")
            db.commit()
            put("webb", "arte", "revisado", "James Webb")
            put("webb", "imagem", "candidato", "James Webb briefing")
            put("nebulosa", "imagem", "revisado", "Webb Carina Nebula")
            put("jupiter", "arte", "revisado", "Jupiter")
        finally:
            db.close()
        (raiz() / "exoplanetas.csv").write_text("pl_name,pl_rade\nKepler-22 b,2.1\n", encoding="utf8")

    def test_01_plan(self):
        doc = plano(
            "A Terra gira. Satélite em órbita!|Descida em Júpiter|Espaço-tempo|Uma supernova",
            segundos_por_cena=2,
        )
        self.assertTrue(doc["pronto"], doc["erros"])
        self.assertEqual(
            [s["motor"] for s in doc["planos"]], ["globo", "satelite", "ambiente", "gravidade", "supernova"]
        )
        self.assertIn("superfície sólida", doc["planos"][2]["avisos"][0])
        self.assertIn("superfície sólida", plano("Pouso em Júpiter")["erros"][0]["erro"])
        self.assertEqual(doc["quadros"], 240)
        self.assertEqual(
            doc,
            plano(
                "A Terra gira. Satélite em órbita!|Descida em Júpiter|Espaço-tempo|Uma supernova",
                segundos_por_cena=2,
            ),
        )
        self.assertEqual(plano("Nave em órbita de Kepler-22 b")["planos"][0]["classe"], "Hipótese visual")
        self.assertEqual(catalogo_cosmos("Kepler-22 b")["exoplaneta"]["pl_name"], "Kepler-22 b")

    def test_02_reject(self):
        with patch("tarefas.iniciar") as start:
            for s in [
                "Cavalos na praia",
                "Terra e Marte",
                "Sonda desconhecida",
                "Kepler-99999 b",
                "Uma árvore|Marte",
            ]:
                self.assertFalse(plano(s, validar_apenas=False)["pronto"], s)
            self.assertFalse(plano("Juno", estilo="filmagem", validar_apenas=False)["pronto"])
            self.assertFalse(plano("Webb", estilo="observacional", validar_apenas=False)["pronto"])
            self.assertFalse(plano("Webb", fontes=["midia/../x.png"], validar_apenas=False)["pronto"])
            self.assertFalse(plano("Webb", fontes=["0" * 64], validar_apenas=False)["pronto"])
            start.assert_not_called()

    def test_03_authorship(self):
        self.assertEqual(plano("Telescópio James Webb")["planos"][0]["midia"]["classe"], "arte")
        self.assertEqual(plano("Nebulosa captada pelo Webb")["planos"][0]["midia"]["tema"], "nebulosa")
        self.assertEqual(plano("Anéis de Saturno")["planos"][0]["motor"], "globo")
        with self.assertRaises(ValueError):
            plano("GPS", segundos_por_cena=13)
        with self.assertRaises(ValueError):
            plano("GPS|Lua", fontes=[""])

    def test_04_render_families(self):
        text = (
            "Saturno|Netuno|Pouso na Lua|Descida em Urano|GPS|Chuva de meteoros|Mapa mundi|"
            "Terra e Marte em colisão|Nave orbitando Vênus|Força fraca|Entrelacamento quântico|"
            "Um acelerador de partículas|Buraco de minhoca|Viagem no tempo|Multiverso|Espaço-tempo|"
            "Galáxias colidem|Galáxia|Universo|Matéria escura|Nebulosa|Molécula|Eletromagnetismo|"
            "Sistema solar|Explosão atômica|Foguete entrando em órbita|Explosão de foguete|"
            "Cometa|Asteroide|Colisão|Vulcão|Nave"
        )
        doc = plano(text, estilo="simulacao", segundos_por_cena=1)
        self.assertTrue(doc["pronto"], doc["erros"])
        for shot in doc["planos"]:
            with self.subTest(shot=shot["texto"]):
                a = next(quadros(shot, 180, 320, 24, True))
                self.assertEqual(a.shape, (320, 180, 3))
                self.assertGreater(a.max(), 0)

    def test_05_export(self):
        path = filme.pasta("midia") / "silent.wav"
        with wave.open(str(path), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", "PCM"))
            w.writeframes(bytes(2 * 16000 * 3))
        with self.assertRaises(InterruptedError):
            executar(plano("Terra"), lambda *_: None, lambda: True)
        audio = "midia/silent.wav"
        self.assertFalse(plano("Terra", segundos_por_cena=1, audio_narracao=audio)["pronto"])
        doc = plano("Terra|Webb", qualidade="previa", audio_narracao=audio)
        self.assertEqual(doc["duracao"], 3)
        media = executar(doc, lambda *_: None, lambda: False)
        self.assertTrue(midia.sondar(filme.HOME / media["arquivo"])["audio"])
        self.assertEqual(media["quadros"], 72)
        self.assertTrue((filme.HOME / media["manifesto"]).is_file())
        media = executar(plano("Sol", saida="imagens", qualidade="previa"), lambda *_: None, lambda: False)
        with Image.open(filme.HOME / media["arquivo"]) as img:
            self.assertEqual(img.size, (640, 360))

    def test_06_sha(self):
        from cosmos_catalogo import caminho, por_sha

        ref = catalogo_cosmos("Webb")["itens"][0]["sha"]
        item = por_sha(ref)
        with self.assertRaises(ValueError):
            caminho(dict(item, arquivo="../file.png"))
        with self.assertRaises(ValueError):
            caminho(dict(item, sha="b" * 64))


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        tmp.cleanup()
