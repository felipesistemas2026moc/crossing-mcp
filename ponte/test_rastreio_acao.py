"""Synthetic camera, occlusion, cut and isolation checks for the actor-region tracker."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/".deps"),str(HERE),str(HERE.parent)]
import filme as f
from rastreio_acao import rastrear_acao


def faixa(nome,x,y,start=1,end=25):
    return dict(nome=nome,caixa=[x/400,y/240,56/400,64/240],inicio=start,fim=end)


class TestTracker(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="CrossingLK-")
        self.addCleanup(tmp.cleanup)
        root=patch.object(f,"HOME",Path(tmp.name).resolve())
        root.start()
        self.addCleanup(root.stop)
        self.video="midia/teste.mp4"
        self.path=f.pasta("midia")/"teste.mp4"
        self.a=faixa("A",40,48)
        self.b=faixa("B",250,120)

    def clip(self,mode="pan"):
        writer=cv.VideoWriter(str(self.path),cv.VideoWriter_fourcc(*"mp4v"),24,(400,240))
        self.assertTrue(writer.isOpened())
        rng=np.random.default_rng(121)
        def material(w,h):
            return cv.GaussianBlur(rng.integers(0,255,(h,w,3),dtype=np.uint8),(3,3),.6)
        ground=material(500,240)//2
        a,b=material(56,64),material(56,64)
        try:
            for i in range(25):
                base=ground[:,64-i*2:464-i*2].copy()
                if mode in ("smooth","twos","hold"):
                    base[:]=100
                x=40+i*4
                y=250+i*2
                if mode in ("twos","hold"):
                    x=40+2*(i//2) if mode=="twos" else 40
                    y=250
                if mode!="empty":
                    base[48:112,x:x+56]=a
                else:
                    base[30:130,20:205]=64
                if mode=="loss" and i>=12:
                    base[40:130,x-4:x+60]=5
                base[120:184,y:y+56]=b
                if mode=="cut" and i>=12:
                    base[:]=230
                if mode=="zoom":
                    matrix=cv.getRotationMatrix2D((200.,120.),i*.22,1.+i*.007)
                    base=cv.warpAffine(base,matrix,(400,240),borderMode=cv.BORDER_REFLECT_101)
                writer.write(base)
        finally:
            writer.release()

    def test_moving_actor_and_static_actor_under_pan(self):
        self.clip()
        out=rastrear_acao(self.video,[self.a,self.b])
        self.assertNotIn(str(self.path),json.dumps(out,allow_nan=False))
        a,b=out["faixas"]
        self.assertEqual(a["estado"],"medido",a)
        self.assertEqual(b["estado"],"medido",b)
        self.assertAlmostEqual(a["deslocamento_relativo_px"],48,delta=3)
        self.assertAlmostEqual(a["deslocamento_tela_uv"][0],.24,delta=.008)
        self.assertAlmostEqual(b["deslocamento_tela_uv"][0],.12,delta=.008)
        self.assertLess(b["deslocamento_relativo_px"],2)
        self.assertGreater(b["pares_imoveis_pct"],80)
        self.assertFalse(a["pausas_quadros"])
        self.assertTrue(b["pausas_quadros"])

    def test_zoom_and_roll(self):
        self.clip("zoom")
        a,b=rastrear_acao(self.video,[self.a,self.b])["faixas"]
        self.assertEqual(a["estado"],"medido",a)
        self.assertEqual(b["estado"],"medido",b)
        self.assertAlmostEqual(a["deslocamento_relativo_px"],48,delta=3)
        self.assertLess(b["deslocamento_relativo_px"],2)

    def test_cut(self):
        self.clip("cut")
        row=rastrear_acao(self.video,[self.a])["faixas"][0]
        self.assertEqual(row["estado"],"corte",row)
        self.assertEqual(row["quadro_interrupcao"],13)
        self.assertEqual(row["ultimo_medido"],12)

    def test_loss_stops_one_track(self):
        self.clip("loss")
        a,b=rastrear_acao(self.video,[self.a,self.b])["faixas"]
        self.assertEqual(a["estado"],"perda",a)
        self.assertEqual(a["quadro_interrupcao"],13)
        self.assertEqual(b["estado"],"medido")

    def test_unreliable_or_smooth(self):
        for mode in ("smooth","empty"):
            self.clip(mode)
            a=rastrear_acao(self.video,[self.a,self.b])["faixas"][0]
            self.assertEqual(a["estado"],"inconclusivo",a)
            self.assertNotIn("deslocamento_relativo_px",a)

    def test_seek_separate_ranges(self):
        self.clip()
        result=rastrear_acao(self.video,[faixa("A",48,48,3,10),faixa("A",104,48,17,25)])
        self.assertEqual(result["quadros_lidos"],17)
        for item,expected in zip(result["faixas"],(14,16)):
            self.assertEqual(item["estado"],"medido")
            self.assertAlmostEqual(item["deslocamento_relativo_px"],expected,delta=2)

    def test_locked_camera_and_screen_evidence(self):
        self.clip("twos")
        auto=rastrear_acao(self.video,[self.a,self.b])
        fixed=rastrear_acao(self.video,[self.a,self.b],camera_fixa=True)
        self.assertEqual(fixed["camera"],"fixa declarada")
        a,b=fixed["faixas"]
        self.assertEqual(a["estado"],"medido",a)
        self.assertAlmostEqual(a["deslocamento_relativo_px"],24,delta=2)
        self.assertLess(a["pares_imoveis_pct"],12)
        self.assertGreater(b["pares_imoveis_pct"],85)
        for measured,diagnostic in zip(fixed["faixas"],auto["faixas"]):
            self.assertEqual(diagnostic["estado"],"inconclusivo")
            zone=diagnostic["regiao_fixa"]
            self.assertEqual(measured["regiao_fixa"],zone)
            self.assertEqual(zone["cobertura_pct"],100)
            self.assertAlmostEqual(zone["pares_distintos"],12,delta=1)
            self.assertAlmostEqual(zone["exposicoes_semelhantes"],12,delta=1)
        self.assertGreater(a["regiao_fixa"]["caixa_menos_entorno_255"],5)
        self.assertLess(b["regiao_fixa"]["diferenca_caixa_255"],1.)

    def test_hold_inconclusive(self):
        self.clip("hold")
        row=rastrear_acao(self.video,[self.a,self.b],camera_fixa=True)["faixas"][0]
        self.assertEqual(row["regiao_fixa"]["estado"],"inconclusivo",row)
        self.assertIsNone(row["pares_imoveis_pct"])

    def test_locked_camera_still_checks_cut_and_loss(self):
        for mode,expected in [("loss","perda"),("cut","corte")]:
            self.clip(mode)
            row=rastrear_acao(self.video,[self.a],camera_fixa=True)["faixas"][0]
            self.assertEqual(row["estado"],expected)
            self.assertEqual(row["quadro_interrupcao"],13)
            if mode=="cut":
                self.assertEqual(row["regiao_fixa"]["possivel_corte_quadro"],13)
                self.assertLess(row["regiao_fixa"]["cobertura_pct"],50)
            else:
                self.assertEqual(row["regiao_fixa"]["cobertura_pct"],100)

    def test_isolation_and_input(self):
        self.clip()
        for tracks in [[],[self.a,self.a],[self.a|dict(caixa=[.8,0,.4,.2])],
                       [self.b|dict(fim=26)],[self.b|dict(inicio=0)],[self.a|dict(fim=1)]]:
            with self.assertRaises(ValueError):
                rastrear_acao(self.video,tracks)
        for name in ["../teste.mp4","midia/../midia/teste.mp4",str(self.path)]:
            with self.assertRaises(ValueError):
                rastrear_acao(name,[self.a])
        with tempfile.TemporaryDirectory(prefix="CrossingOther-") as path, patch.object(f,"HOME",Path(path)):
            with self.assertRaises(ValueError):
                rastrear_acao(self.video,[self.a])


if __name__=="__main__":
    unittest.main()
