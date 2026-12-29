"""Portable documentary regression tests, with no dependency on private assets."""
import os
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/".deps"),str(HERE),str(HERE.parent)]
tmp = tempfile.TemporaryDirectory()
os.environ.update(TRAVESSIA_HOME=tmp.name, TRAVESSIA_MCP_HOME=tmp.name,
                  CROSSING_COSMOS_ARCHIVE=str(Path(tmp.name)/"cosmos"))

import numpy as np
from cosmos_diretor import produzir_cosmos as planejar, executar
from cosmos_atmosfera import preparar as voo, PERFIS
from cosmos_texto import preparar, legendas_cosmos, sobrepor
from cosmos_catalogo import catalogo_cosmos
import filme
import midia


def nop(*a):
    return False


class Documentario(unittest.TestCase):
    def test_planetas(self):
        assert set(catalogo_cosmos()["imersao"]["mundos"]) == set(PERFIS)
        for tema in PERFIS:
            p=planejar(f"Nave atravessando as nuvens de {tema}")
            with self.subTest(tema=tema):
                self.assertTrue(p["pronto"],p["erros"])
                self.assertEqual(p["planos"][0]["motor"],"imersao")
                self.assertEqual(p["planos"][0]["mundo"],tema)
        p=planejar("Vênus | Voando entre as nuvens",efeitos=["imersao","auto"])
        self.assertTrue(p["pronto"],p["erros"])
        self.assertEqual([t["motor"] for t in p["planos"]],["imersao"]*2)
        self.assertTrue(planejar("Flying through clouds on Neptune")["pronto"])
        for kw in (dict(camera_fixa=True),dict(estilo="observacional"),dict(movimento_interno="desligado"),
                   dict(fontes=["midia/ausente.png"]),dict(estilo="acervo")):
            self.assertFalse(planejar("Vênus",efeitos=["imersao"],**kw)["pronto"])
        for theme in ("Lua","Mercúrio","Sol","Uma árvore"):
            self.assertFalse(planejar(theme,efeitos=["imersao"])["pronto"])

    def test_volume(self):
        p=planejar("Entrando na atmosfera de Vênus",semente=182)["planos"][0]
        f=voo(p,128,72)
        a,b=f(.08),f(.8)
        self.assertGreater(np.abs(a.astype(float)-b).mean(),6.)
        self.assertGreater(a[:,:,0].mean(),a[:,:,2].mean())
        np.testing.assert_array_equal(a,f(.08))
        np.testing.assert_array_equal(b,voo(p,128,72)(.8))
        n=voo(dict(p,mundo="netuno"),72,128)(.2)
        self.assertGreater(n[:,:,2].mean(),n[:,:,0].mean())
        self.assertEqual(n.shape,(128,72,3))

    def test_texto(self):
        p=planejar("Nave entre nuvens de Vênus a 50 km de altitude",descricoes=True,segundos_por_cena=5)
        self.assertEqual(p["planos"][0]["destaque"],dict(titulo="50 km",contexto="Altitude"))
        groups=preparar(p,nop,nop)
        self.assertGreater(len(groups),1)
        self.assertEqual(" ".join(g["texto"] for g in groups),p["planos"][0]["texto"])
        self.assertEqual(groups[-1]["fim"],5)
        p=planejar("Supernova",legendas=False,descricoes=True,destaques=["Ritmo / Expansão"])
        self.assertEqual(preparar(p,nop,nop),[])
        self.assertEqual(p["planos"][0]["destaque"]["titulo"],"Expansão")
        self.assertFalse(planejar("Supernova",descricoes=True,destaques=[])["pronto"])
        self.assertFalse(planejar("Supernova",origem_legendas="whisper")["pronto"])
        self.assertFalse(planejar("Supernova",legendas=False,legendas_prontas="midia/test.srt")["pronto"])

    def test_independencia(self):
        renders=[]
        for title in [False,True]:
            for captions in [False,True]:
                p=planejar("Supernova",legendas=captions,descricoes=title)
                frame=np.zeros((640,360,3),np.uint8)
                frame.flags.writeable=False
                fn=sobrepor(p["planos"][0],360,640,24,preparar(p,nop,nop))
                renders.append(fn(frame,1))
        for i,img in enumerate(renders):
            self.assertEqual(bool(img[88:300].any()),i>=2)
            self.assertEqual(bool(img[480:].any()),bool(i%2))

    def test_srt(self):
        s="1\n00:00:00,100 --> 00:00:01,000\nA primeira\n\n2\n00:00:01,100 --> 00:00:01,900\nA segunda\n"
        a=legendas_cosmos(srt=s)["arquivo"]
        self.assertEqual(legendas_cosmos(arquivo=a)["srt"],s)
        for v in ("ruim",s.replace("01,100","00,600"),s+"\n3\ninválido"):
            with self.assertRaises(ValueError):
                legendas_cosmos(srt=v)
        self.assertFalse(planejar("Supernova",legendas_prontas=a,segundos_por_cena=1)["pronto"])
        p=planejar("Supernova",legendas_prontas=a,segundos_por_cena=2)
        self.assertEqual([g["texto"] for g in preparar(p,nop,nop)],["A primeira","A segunda"])

    def test_whisper(self):
        p=planejar("Supernova|Galáxia",segundos_por_cena=2)
        p.update(metodo_legendas="whisper",origem_legendas="whisper",audio_narracao="midia/test.wav")
        with patch("tarefas.reconhecer",return_value=[dict(texto="Vênus",inicio=.05,fim=1.02),
                dict(texto="nuvens",inicio=2.5,fim=3.9)]) as rec:
            data=preparar(p,nop,nop)
            rec.assert_called_once_with("midia/test.wav",nop,nop,"pt")
            self.assertEqual([g["texto"] for g in data],["Vênus","nuvens"])
            self.assertTrue(p["planos"][0]["avisos"])
            self.assertEqual(data[-1]["fim"],3.9)

    def test_mp4(self):
        doc=planejar("Nave entrando na atmosfera de Vênus",descricoes=True,qualidade="previa",
                    segundos_por_cena=1,formato="vertical")
        out=executar(doc,nop,nop)
        self.assertEqual(out["quadros"],24)
        self.assertEqual(midia.sondar(filme.HOME/out["arquivo"])["altura"],640)
        self.assertTrue(legendas_cosmos(arquivo=out["legendas"])["srt"])

    def test_cut_and_units(self):
        p=planejar("Supernova|Galáxia",segundos_por_cena=5)
        p["planos"][0]["texto"]="O vento chega a 360 km/h."
        p["planos"][1]["texto"]="A 50 km de altitude."
        p.update(metodo_legendas="whisper")
        starts=[0,.4,1.,2.,3.,3.9,4.98,5.,5.5,6.,6.3,7.]
        words=[dict(texto=t,inicio=a,fim=b) for t,a,b in zip(
          "O vento chega a 360 km/h. À 50 km de altitude.".split(),starts,starts[1:])]
        with patch("tarefas.reconhecer",return_value=words):
            groups=preparar(p,nop,nop)
        self.assertTrue(any("360 km/h." in g["texto"] for g in groups))
        self.assertTrue(any("A 50 km" in g["texto"] for g in groups))
        self.assertFalse(any("km/h. A" in g["texto"] for g in groups))


if __name__ == "__main__":
    unittest.main()
