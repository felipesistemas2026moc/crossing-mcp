"""MP4 sintéticos e descartáveis para o diagnóstico de fluidez."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import filme as f
import fluidez


class TestFluidez(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(prefix='Crossing-fluidez-')
        self.addCleanup(pasta.cleanup)
        home = patch.object(f,'HOME',Path(pasta.name).resolve())
        home.start()
        self.addCleanup(home.stop)
        self.video = 'midia/cena.mp4'
        self.arq = f.pasta('midia')/'cena.mp4'

    def criar(self,posicoes,fps=60):
        v = cv2.VideoWriter(str(self.arq),cv2.VideoWriter_fourcc(*'mp4v'),fps,(240,136))
        self.assertTrue(v.isOpened())
        try:
            for x in posicoes:
                q = np.zeros((136,240,3),np.uint8)
                cv2.rectangle(q,(x,42),(x+36,85),(239,180,49),-1)
                cv2.circle(q,(x+19,63),7,(25,48,89),-1)
                v.write(q)
        finally:
            v.release()

    def test_dez_segundos(self):
        self.criar([12+abs(i%320-160) for i in range(600)])
        r = fluidez.analisar(self.video)
        json.dumps(r,allow_nan=False)
        self.assertEqual(r['quadros_analisados'],600)
        self.assertEqual(r['fps'],60)
        self.assertAlmostEqual(r['duracao_estimada_s'],10,places=2)
        for campo in ('repetidos_visuais','congelamentos','saltos','possiveis_cortes'):
            self.assertEqual(r[campo],0,campo)
        self.assertFalse(r['parcial'])
        self.assertTrue(fluidez.analisar(self.video,limite=25)['parcial'])

    def test_pausa_e_salto(self):
        self.criar(list(range(20,42))+[41]*24+list(range(42,64))+list(range(85,110)),30)
        r = fluidez.analisar(self.video)
        self.assertGreater(r['repetidos_exatos'],0)
        self.assertGreaterEqual(r['repetidos_visuais'],23)
        self.assertEqual(r['congelamentos'],1)
        self.assertAlmostEqual(r['maior_sequencia']['duracao_s'],.8,delta=.04)
        self.assertTrue(any(t['quadro']==69 for t in r['exemplos_saltos']))
        self.assertTrue(r['recomendacoes'])

    def test_fade(self):
        fundo=np.random.default_rng(42).integers(0,255,(72,128,3),dtype=np.uint8)
        self.assertIsNone(fluidez._movimento(fundo//64,fundo//12))
        self.assertLess(fluidez._movimento(fundo//3,fundo//2),.3)

    def test_cadencia(self):
        _,r = fluidez._cadencia([0,16.7,33.4,66.7,83.4,100.1],60)
        self.assertEqual(r['intervalos_irregulares'],1)
        self.assertEqual(r['exemplos'][0]['quadro'],4)
        for lista in ([0,0,0],[0,20,16],[0,float('nan'),32]):
            dt,r = fluidez._cadencia(lista,30)
            self.assertEqual(r['origem'],'fps_nominal')
            self.assertIsNone(r['intervalos_irregulares'])
            self.assertAlmostEqual(dt[0],1000/30)

    def test_duplicacao_de_cadencia(self):
        self.criar([12+i//2 for i in range(120)])
        r = fluidez.analisar(self.video)
        self.assertAlmostEqual(r['percentual_repetido'],50,delta=3)
        self.assertEqual(r['congelamentos'],0)
        self.assertEqual(r['saltos'],0)

    def test_corte_entre_planos_parados(self):
        v = cv2.VideoWriter(str(self.arq),cv2.VideoWriter_fourcc(*'mp4v'),30,(96,64))
        try:
            for i in range(30):
                v.write(np.full((64,96,3),24 if i<15 else 218,np.uint8))
        finally:
            v.release()
        r = fluidez.analisar(self.video)
        self.assertEqual(r['congelamentos'],2)
        self.assertEqual(r['saltos'],0)
        self.assertEqual(r['possiveis_cortes'],1)
        self.assertEqual(r['exemplos_cortes'][0]['quadro'],16)

    def test_limites_e_arquivo(self):
        self.arq.write_bytes(b'MP4 invalido')
        for kwargs in ({},{'limite':1},{'limite':1801},{'fps_alvo':0},{'fps_alvo':121}):
            with self.assertRaises(ValueError):
                fluidez.analisar(self.video,**kwargs)
        for video in ('../cena.mp4','midia/../cena.mp4','https://example.org/x.mp4','midia/x.mov'):
            with self.assertRaises(ValueError):
                fluidez.analisar(video)


if __name__ == '__main__':
    unittest.main(verbosity=2)
