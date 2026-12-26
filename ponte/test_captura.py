"""Captura sem baixar pesos. Vídeo sintético, decodificação real e tensores ONNX simulados."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import imageio_ffmpeg
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import captura as c
import filme as f


def pessoa(x,n=18,ident=-1):
    pontos = [[x,.1+.03*k,.9] for k in range(n)]
    return dict(pose_keypoints_2d=sum(pontos,[]),person_id=[ident])


class Captura(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='Crossing-captura-teste-')
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name).resolve()
        for ctx in (patch.object(f,'HOME',self.raiz),patch.dict(os.environ,TRAVESSIA_MODELS=tmp.name)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.arq = f.pasta('midia')/'teste.json'

    def importar(self,doc):
        self.arq.write_text(json.dumps(doc),encoding='utf-8')
        r = c.importar('midia/teste.json')
        self.assertTrue(r['fonte'].startswith('gerados/captura-'))
        dados = json.loads(f.recurso(r['fonte'],('.json',)).read_bytes())
        self.assertEqual(set(dados),{'versao','quadros','fps','largura','altura'})
        self.assertEqual(len(dados['quadros']),r['quadros'])
        return r,np.asarray(dados['quadros'])

    def test_body25_e_pixels(self):
        pontos = sum(([i*10,100,.84] for i in range(25)),[])
        doc = dict(width=640,height=360,people=[dict(pose_keypoints_2d=pontos)])
        r,p = self.importar(doc)
        self.assertEqual(p.shape,(1,1,18,3))
        self.assertAlmostEqual(p[0,0,8,0],90/640,places=6)
        self.assertAlmostEqual(p[0,0,17,0],180/640,places=6)
        self.assertEqual(r['confianca_media'],.84)
        self.assertEqual(r['cobertura'],[1.])
        novo = c.importar(r['fonte'])
        self.assertEqual(f.recurso(novo['fonte'],('.json',)).read_bytes(),
                         f.recurso(r['fonte'],('.json',)).read_bytes())

    def test_cruzamento_e_oclusao(self):
        frames = []
        for i in range(11):
            x = .2+.06*i
            ps = [pessoa(x),pessoa(1-x)]
            if i==3:
                ps.pop(0)
            if i%2:
                ps.reverse()
            frames.append(dict(people=ps))
        r,p = self.importar(frames)
        self.assertEqual(p.shape,(11,2,18,3))
        self.assertTrue((p[3,0]==0).all())
        self.assertTrue((p[5]==0).all())
        self.assertAlmostEqual(p[-1,0,1,0],.8)
        self.assertAlmostEqual(p[-1,1,1,0],.2)
        self.assertTrue(any('ambígua' in s for s in r['avisos']))

    def test_id_persistente_e_ausencias(self):
        a = pessoa(.8,ident=8)
        a['pose_keypoints_2d'][5] = 0
        r,p = self.importar(dict(fps=30,frames=[
            dict(people=[pessoa(.1,ident=8),pessoa(.9,ident=9)]),
            dict(people=[]),dict(people=[pessoa(.2,ident=9),a])]))
        self.assertEqual(r['fps'],30.)
        self.assertTrue((p[1]==0).all())
        self.assertTrue((p[2,0,1]==0).all())
        self.assertEqual(p[2,0,0,0],.8)
        self.assertEqual(p[2,1,0,0],.2)

    def test_suavizacao_limitada(self):
        _,p = self.importar([dict(people=[pessoa(v)]) for v in (.42,.46,.42)])
        self.assertLess(p[1,0,0,0],.46)
        self.assertGreaterEqual(p[1,0,0,0],.4535)
        self.assertEqual(p[1,0,0,2],.9)

    def test_limites_e_formatos(self):
        for doc in ([],{},dict(people=[]),dict(people=[pessoa(.1)]*3),
                    dict(people=[pessoa(.2,17)]),dict(people=[pessoa(float('nan'))]),
                    dict(people=[pessoa(.2)],fps=True),dict(people=[pessoa(.2)],fps=61),
                    dict(people=[pessoa(.2)],largura=9),dict(people=[pessoa(.2)],altura=1),
                    dict(people=[pessoa(.2)],versao=2),dict(people=[pessoa(-.1)]),
                    dict(frames=[dict(people=[])]*1801)):
            with self.assertRaises(ValueError):
                self.importar(doc)
        for arquivo in ('../teste.json','https://example.invalid/x.json','midia/fora.mp4'):
            with self.assertRaises(ValueError):
                c.importar(arquivo)
        self.assertFalse(c.diagnostico()['disponivel'])
        self.assertFalse((self.raiz/'gerados').exists())

    def test_saidas_onnx(self):
        estimador = object.__new__(c._DWPose)
        estimador.det = (None,'input',640,640)
        estimador.pose = (None,'input',288,384)
        rgb = np.zeros((640,640,3),dtype=np.uint8)
        yolo = np.zeros((1,8400,85),dtype=np.float32)
        yolo[0,40*80+40,:6] = [0,0,np.log(30),np.log(40),.95,.9]
        sx = np.zeros((1,133,576),np.float32)
        sy = np.zeros((1,133,768),np.float32)
        sx[0,:,288],sy[0,:,384] = .93,.82
        sx[0,5,320],sx[0,6,256] = .99,.99
        sy[0,1] = 0
        with patch.object(c,'_inferir',side_effect=[[yolo],[sx,sy]]):
            caixas = estimador.caixas(rgb)
            self.assertEqual(len(caixas),1)
            p = estimador.corpo(rgb,caixas[0])
        self.assertEqual(p.shape,(18,3))
        self.assertAlmostEqual(p[1,0],.5,places=4)
        self.assertLess(p[2,0],p[5,0])
        self.assertTrue((p[15]==0).all())
        self.assertAlmostEqual(p[1,2],.82,places=5)

    def test_video_local_e_cancelamento(self):
        arq = f.pasta('midia')/'guia.mp4'
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-loglevel','error','-f','lavfi',
                        '-i','color=blue:s=120x100:r=10:d=1','-c:v','libx264',str(arq)],
                       cwd=self.raiz,timeout=10,check=True)
        eventos = []
        with patch.object(c,'_DWPose') as mock:
            mock.return_value.caixas.return_value = [(10,10,40,60)]
            mock.return_value.corpo.return_value = np.tile([.5,.5,.85],(18,1))
            r = c.extrair('midia/guia.mp4',fps=12,inicio=.2,duracao=.5,
                          progress=lambda v,m:eventos.append(v))
            self.assertEqual((r['quadros'],r['largura'],r['altura']),(6,120,100))
            self.assertEqual(eventos,sorted(eventos))
            with self.assertRaises(InterruptedError):
                c.extrair('midia/guia.mp4',cancel=lambda:mock.return_value.caixas.call_count>6)
            self.assertEqual(len(list(f.pasta('gerados').iterdir())),1)
            mock.return_value.caixas.return_value = []
            with self.assertRaisesRegex(ValueError,'Nenhum ponto'):
                c.extrair('midia/guia.mp4',fps=5,duracao=.5)
        for opcao in (dict(atores=3),dict(fps=0),dict(inicio=-1),dict(duracao=31)):
            with self.assertRaises(ValueError):
                c.extrair('midia/guia.mp4',**opcao)


if __name__=='__main__':
    unittest.main(verbosity=2)
