"""Synthetic fixtures for contact reactions and camera motion."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

here=Path(__file__).resolve().parent
sys.path[:0]=[str(here/".deps"),str(here),str(here.parent)]
import filme as f
import planos2d
from roteiro2d import Plano
from ambiente_acao import reagir_ambiente


class TestAmbiente(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="CrossingContato-")
        self.addCleanup(tmp.cleanup)
        root=patch.object(f,"HOME",Path(tmp.name).resolve())
        root.start()
        self.addCleanup(root.stop)
        folder=f.pasta("midia")
        Image.new("RGB",(320,180),(25,36,45)).save(folder/"bg.png")
        atlas=Image.new("RGBA",(160,80))
        paint=ImageDraw.Draw(atlas)
        for i in (0,80):
            paint.rectangle((i+27,10,i+52,64),fill="#505055")
            paint.ellipse((i+30,15,i+46,31),fill="#88717C" if i else "#677771")
        atlas.save(folder/"actor.png")
        self.plan=Plano(tipo="anime",duracao=1.25,fundo="midia/bg.png",camadas=[
            dict(nome="a",imagem="midia/actor.png",grade=[2,1],poses=[
                dict(segundo=t,altura=.5,centro=[x,.5],ancoras={"sola":[.5,.8]},celula=k,curva="linear")
                for t,x,k in [(0,.2,1),(.25,.4,1),(.75,.85,2)]])],
                camera=[dict(segundo=0),dict(segundo=.5,centro=[.6,.5],zoom=1.2)])

    def test_contact_at_impact_before_camera(self):
        trigger=dict(tipo="queda",superficie="poça",segundo=.25,camada="a",ancora="sola",
                     atraso=.125,vetor=[1,.2])
        data=reagir_ambiente(self.plan,[trigger])
        self.assertFalse(self.plan.efeitos)
        self.assertIsNone(self.plan.camadas[0].sha256)
        plan=Plano.model_validate(data["plano"])
        self.assertTrue(planos2d.criar_sequencia([plan],validar_apenas=True)["validar_apenas"])
        self.assertEqual(data["eventos_sonoros"][0]["segundo"],.375)
        for e in plan.efeitos:
            self.assertIsNone(e.seguir)
            np.testing.assert_allclose(e.origem,[.4,.65])
            self.assertGreaterEqual(e.inicio,.375)
            self.assertLessEqual(e.fim,plan.duracao)
        original=planos2d.Palco(self.plan,320,180)
        stage=planos2d.Palco(plan,320,180)
        np.testing.assert_array_equal(stage.quadro(.335),original.quadro(.335))
        affected=np.any(stage.quadro(.5)!=original.quadro(.5),axis=2)
        y,x=np.nonzero(affected)
        self.assertGreater(len(x),20)
        # x=0.4 in shot space, camera zoom=1.2 centered on 0.6 at 0.5 s.
        self.assertAlmostEqual(float(x.mean()),(.5+(.4-.6)*1.2)*320,delta=14)
        self.assertAlmostEqual(float(y.mean()),(.5+.15*1.2)*180,delta=25)
        np.testing.assert_array_equal(stage.quadro(.5),stage.quadro(.5))

    def test_surfaces_and_shadow(self):
        triggers=[dict(tipo="passo",superficie="terra",segundo=.25,camada="a",ancora="sola",sombra=True),
                  dict(tipo="arrancada",superficie="folhagem",segundo=.32,ponto=[.4,.6],vetor=[1,0]),
                  dict(tipo="queda",superficie="rocha",segundo=.4,ponto=[.5,.55]),
                  dict(tipo="bloqueio",superficie="metal",segundo=.5,ponto=[.5,.5],vetor=[-1,0]),
                  dict(tipo="emissao",superficie="ar",segundo=.6,ponto=[.5,.5],vetor=[1,0],poder="fogo")]
        response=reagir_ambiente(self.plan.model_dump(),triggers)
        result=Plano(**response["plano"])
        self.assertAlmostEqual(result.camadas[0].poses[1].chao,.65)
        self.assertGreater(result.camadas[0].poses[1].sombra,0.)
        self.assertTrue({"fagulhas","particulas","poeira","fogo","folhas","brilho"}<={e.tipo for e in result.efeitos})
        self.assertEqual(len(response["eventos_sonoros"]),len(triggers))
        self.assertEqual(response["substituicoes"],[])
        stage=planos2d.Palco(result,320,180)
        self.assertFalse(np.array_equal(stage.quadro(.375),stage.quadro(.8)))

    def test_reject_missing_inputs(self):
        base=dict(tipo="passo",superficie="terra",segundo=.25,camada="a",ancora="sola")
        for delta in (dict(ancora="mao"),dict(camada="b"),dict(ancora=None),dict(vetor=[0,0]),
                      dict(ponto=[.5,.7]),dict(superficie="ar"),dict(segundo=1.24),
                      dict(sombra=True,segundo=.4),dict(poder="agua"),dict(ancora="",camada=None)):
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                reagir_ambiente(self.plan,[base|delta])


if __name__=="__main__":
    unittest.main()
