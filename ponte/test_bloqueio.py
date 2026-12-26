"""Testes temporários de volumes, sincronismo, limites e Blender opcional."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import cv2 as cv
import numpy as np
import bloqueio as b
import filme


def corpo(x,n):
    return [[x+a/100,y/100,1] for a,y in (
        (0,22),(0,31),(-6,32),(-8,43),(-9,51),(6,32),(10,43),(11+n,44),
        (-3,52),(-4,67),(-6,80),(3,52),(5,66),(7,80),(-1,22),(1,22),(-2,23),(2,23))]


def ignorar(*args):
    pass


class Bloqueio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='crossing-teste-bloqueio-')
        self.addCleanup(tmp.cleanup)
        p = patch.object(filme,'HOME',Path(tmp.name).resolve())
        p.start()
        self.addCleanup(p.stop)
        self.poses = dict(versao=1,largura=320,altura=180,fps=23.976,
                          quadros=[[corpo(.35,i),corpo(.63,4-i)] for i in range(6)])
        self.arq = filme.pasta('midia')/'poses.json'
        self.arq.write_text(json.dumps(self.poses),encoding='utf8')
        self.op = dict(poses='midia/poses.json',resolucao='original',motor='cpu',png=True)

    def test_sincronia(self):
        progresso = []
        op = dict(self.op,inicio_quadro=1,fim_quadro=5,camera='orbita',comparar=True)
        out = b.executar(op,lambda f,m:progresso.append(f),lambda:False)
        self.assertEqual(out['quadros'],4)
        self.assertEqual(out['fonte'],out['cor'])
        self.assertIsNone(out['blend'])
        tela = cv.VideoCapture(str(filme.recurso(out['comparacao'])))
        try:
            self.assertEqual(int(tela.get(cv.CAP_PROP_FRAME_COUNT)),4)
            self.assertEqual(tela.read()[1].shape,(180,320,3))
        finally:
            tela.release()
        self.assertTrue(out['profundidade_estimada'])
        self.assertEqual(sorted(progresso),progresso)
        self.assertEqual(progresso[-1],1.)
        with zipfile.ZipFile(filme.recurso(out['png'],('.zip',))) as pacote:
            self.assertEqual(len(pacote.namelist()),17)
            for k in b.PASSES:
                file = filme.recurso(out[k])
                dados = subprocess.check_output([b.imageio_ffmpeg.get_ffmpeg_exe(),'-v','error',
                    '-i',str(file),'-f','rawvideo','-pix_fmt','gray','pipe:1'],creationflags=b.FLAGS)
                video = np.frombuffer(dados,np.uint8).reshape(-1,180,320)
                self.assertEqual(len(video),4)
                self.assertFalse(np.array_equal(video[0],video[-1]))
                if k=='cor':
                    continue
                for i,quadro in enumerate(video):
                    raw = pacote.read(f'{k}/{i:06d}.png')
                    sem_perdas = cv.imdecode(np.frombuffer(raw,np.uint8),cv.IMREAD_GRAYSCALE)
                    self.assertLessEqual(int(cv.absdiff(quadro,sem_perdas).max()),2)
                    if k=='mascaras':
                        self.assertEqual(set(np.unique(sem_perdas)),{0,127,255})

    def test_ordem(self):
        visor = b._Visor(320,180)
        for frente in (1,2):
            pecas = []
            for i in (1,2):
                pecas.extend(b._corpo(corpo(.5,1),.6,16/9,i,frente))
            a = visor.quadro(pecas,b._camera('frontal',0))
            c = visor.quadro(reversed(pecas),b._camera('frontal',0))
            self.assertTrue(np.array_equal(a['mascaras'],c['mascaras']))
            self.assertTrue(np.array_equal(a['mascaras']>0,a['profundidade']>0))
            self.assertEqual(a['mascaras'][70,160],127 if frente==1 else 255)
            self.assertTrue(a['contorno'].any())

    def test_ausente(self):
        ator = corpo(.5,1)
        ator[7] = [0,0,0]
        nomes = {p[0] for p in b._corpo(ator,.6,16/9,1,1)}
        self.assertNotIn('MaoE',nomes)
        self.assertNotIn('AntebracoE',nomes)
        self.assertIn('MaoD',nomes)

    def test_erros(self):
        for op in (dict(poses='../poses.json'),dict(poses='midia/../poses.json'),
                   dict(poses='exportados/poses.json'),dict(camera='livre'),dict(inicio_quadro=6),
                   dict(fim_quadro=0),dict(motor='script')):
            with self.assertRaises(ValueError):
                b.executar(dict(self.op,**op),ignorar,lambda:False)
        with patch.dict(os.environ,{'CROSSING_BLENDER':'inexistente','TRAVESSIA_BLENDER':''}):
            with self.assertRaisesRegex(ValueError,'Blender'):
                b.executar(dict(self.op,motor='blender'),ignorar,lambda:False)
        for ponto in ([1,2,1],[0,.4,0],[float('nan'),0,1],[True,0,1],[0,0]):
            self.poses['quadros'][0][0][0] = ponto
            self.arq.write_text(json.dumps(self.poses),encoding='utf8')
            with self.assertRaises(ValueError):
                b.executar(self.op,ignorar,lambda:False)

    def test_cinema_exige_blender(self):
        with self.assertRaisesRegex(ValueError,'Blender'):
            b._opcoes(dict(self.op,cinema=True))

    @unittest.skipUnless(b.diagnostico()['blender'],'Blender não configurado')
    def test_cycles(self):
        out=b.executar(dict(self.op,motor='blender',cinema=True,camera='orbita',fim_quadro=3),ignorar,lambda:False)
        self.assertEqual(out['cinema'],out['fonte'])
        self.assertNotEqual(out['cinema'],out['cor'])
        self.assertGreater(filme.recurso(out['cinema']).stat().st_size,128)

    def test_cancelamento(self):
        valores = []
        with self.assertRaises(InterruptedError):
            b.executar(self.op,lambda f,m:valores.append(f),lambda:bool(valores and valores[-1]>.1))
        self.assertEqual(list(filme.pasta('gerados').iterdir()),[])

    @unittest.skipUnless(b.diagnostico()['blender'],'Blender não configurado')
    def test_blender(self):
        out = b.executar(dict(self.op,motor='blender',camera='orbita'),ignorar,lambda:False)
        self.assertEqual(out['motor'],'blender')
        with filme.recurso(out['blend'],('.blend',)).open('rb') as fp:
            self.assertEqual(fp.read(7),b'BLENDER')


if __name__=='__main__':
    unittest.main(verbosity=2)
