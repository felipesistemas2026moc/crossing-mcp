"""Offline archive tests with public synthetic fixtures only."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here / ".deps"), str(here), str(here.parent)]
temp = tempfile.TemporaryDirectory()
home = Path(temp.name).resolve()
root = home / "cosmos"
os.environ.update(
    TRAVESSIA_MCP_HOME=str(home),
    TRAVESSIA_HOME=str(home),
    CROSSING_COSMOS_INDEX=str(root),
    CROSSING_COSMOS_ARCHIVE=str(root),
)

import cosmos_busca as b
import cosmos_catalogo as c
import cosmos_idioma as lang
import cosmos_importar as imp
import cosmos_indexar as ix
import curadoria
from cosmos_contexto import orientar
from cosmos_diretor import produzir_cosmos as plano
from io import BytesIO


class Busca(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db = imp.conectar(root)
        for i, (topic, title) in enumerate(
            [
                ("marte", "Mars Dunes"),
                ("marte", "Mars ice"),
                ("terra", "Earth"),
                ("asteroide", "Vesta"),
                ("asteroide", "Sample of Bennu"),
                ("jupiter", "Great Red Spot"),
                ("sol", "Total solar eclipse"),
                ("venus", "Maat Mons"),
                ("cometa", "Comet Halley"),
            ]
        ):
            out = BytesIO()
            Image.new("RGB", (1024, 512), (23, 33, 77 + i)).save(out, format="PNG")
            imp.registrar(
                db,
                root,
                dict(
                    id=str(i), titulo=title, tema=topic, classe="imagem", autor="fixture", status="revisado"
                ),
                out.getvalue(),
                ".png",
                1024,
                512,
            )
        db.commit()
        db.close()
        lang.salvar(root / "intencao-v2.npz")
        rows = c.ler("SELECT * FROM itens ORDER BY sha")
        f = home / "tmp.npz"
        np.savez(
            f, ids=[r["sha"] for r in rows], x=np.eye(len(rows), dtype="f"), metadados=["{}"] * len(rows)
        )
        cls.report = ix.montar(f, root / "busca-v2.sqlite")

    def test_01_index(self):
        self.assertEqual(self.report["arquivos"], 9)
        page = c.catalogo_cosmos(limite=3)
        self.assertEqual(page["proximo"], 3)
        self.assertEqual(sum(page["colecoes"].values()), 9)
        self.assertEqual(c.catalogo_cosmos(colecao="marte/imagem/plano_geral")["encontrados"], 1)
        with self.assertRaises(ValueError):
            c.catalogo_cosmos(inicio=-1)
        with self.assertRaises(ValueError):
            c.catalogo_cosmos(classe="missing")
        with self.assertRaises(FileExistsError):
            ix.montar(home / "tmp.npz", root / "busca-v2.sqlite")

    def test_02_contrast(self):
        self.assertEqual(c.catalogo_cosmos("Terra e Marte", limite=2)["encontrados"], 3)
        self.assertEqual(
            {x["tema"] for x in c.catalogo_cosmos("Terra e Marte", limite=2)["itens"]}, {"terra", "marte"}
        )
        self.assertFalse(c.catalogo_cosmos("Apophis")["itens"])
        self.assertFalse(c.catalogo_cosmos("Bennu")["itens"])
        self.assertFalse(c.catalogo_cosmos("nuvens de Vênus")["itens"])
        self.assertEqual(c.catalogo_cosmos("amostras de Bennu")["itens"][0]["titulo"], "Sample of Bennu")
        self.assertEqual(c.catalogo_cosmos("eclipse solar")["encontrados"], 1)
        self.assertEqual(c.catalogo_cosmos("Halley")["encontrados"], 1)
        self.assertEqual(
            c.catalogo_cosmos("great red spot")["itens"][0]["sha"],
            c.catalogo_cosmos("grande mancha vermelha")["itens"][0]["sha"],
        )

    def test_03_context(self):
        self.assertIn("venus", orientar("A pressão é a mesma que na Terra", "venus")[0])
        self.assertNotIn("terra", orientar("A pressão é a mesma que na Terra", "venus")[0])
        self.assertNotIn("venus", orientar("Agora vamos à Terra", "venus")[0])
        self.assertIn("tita", orientar("Seguimos entre as nuvens", "tita")[0])
        self.assertEqual(c.assuntos("nosso satelite natural")[0], {"lua"})
        self.assertEqual(c.assuntos("setimo planeta do sistema solar")[0], {"urano"})
        self.assertFalse(c.assuntos("lua de mel")[0])
        self.assertFalse(c.assuntos("estrela do cinema")[0])
        self.assertFalse(c.assuntos("as estrelas da musica")[0])
        self.assertFalse(c.assuntos("a festa de casamento ao por do sol")[0])
        self.assertEqual(c.assuntos("o quarto planeta a partir do sol")[0], {"marte"})
        self.assertEqual(c.assuntos("the sixth planet from the sun")[0], {"saturno"})
        self.assertEqual(orientar("O Sol não explode como supernova", "")[0], "o sol")
        for q in [
            "Um buraco negro sem disco",
            "Vênus sem nuvens",
            "Uma árvore",
            "Asteroide Apophis",
            "Bennu gira",
        ]:
            self.assertFalse(plano(q, validar_apenas=True)["pronto"], q)
        self.assertEqual(b.nomes("apophis"), b.nomes("apofis"))

    def test_04_private_inventory(self):
        d = home / "direcao"
        d.mkdir(exist_ok=True)
        path = home / "midia" / "sample.mp4"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"fixture")
        data = dict(
            arquivo="midia/sample.mp4",
            tipo="video",
            visual="espaco",
            amostras=["espaco"],
            bytes=7,
            modificado_ns=path.stat().st_mtime_ns,
            sha256=curadoria.digest(path),
        )
        (d / "inventario-v2.json").write_text(json.dumps([data]))
        args = dict(estado="todos", tipo="video", colecao="todos")
        self.assertEqual(curadoria.buscar_acervo("espaço", **args)["total"], 1)
        self.assertEqual(curadoria.buscar_acervo(colecao="todos")["total"], 0)
        from inventario_visual import relacionar

        study = home / "estudos" / "sample"
        study.mkdir(parents=True, exist_ok=True)
        (study / "licao.json").write_text(json.dumps(dict(quadros=[dict(sha=data["sha256"], acao="ventos")])))
        (d / "inventario-v2.json").write_text(json.dumps(relacionar([data])))
        self.assertEqual(curadoria.buscar_acervo("ventos", **args)["total"], 1)
        data.update(impedimento="UnidentifiedImageError", visual="ilegivel")
        (d / "inventario-v2.json").write_text(json.dumps([data]))
        record = curadoria.buscar_acervo("ilegível", **args)["itens"][0]
        self.assertTrue(record["apenas_estudo"])
        self.assertEqual(record["estado"], "refazer")
        path.write_bytes(b"changed-content")
        self.assertEqual(curadoria.buscar_acervo(**args)["total"], 0)


if __name__ == "__main__":
    unittest.main()
