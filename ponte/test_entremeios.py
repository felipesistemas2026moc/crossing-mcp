"""Exercise the real training and inference path with generated, temporary motion."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import cv2 as cv

here=Path(__file__).resolve().parent
sys.path[:0]=[str(here/'.deps'),str(here),str(here.parent)]
tmp=tempfile.TemporaryDirectory(prefix='crossing-learn-')
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import servidor
import filme as f
import entremeios as e
import acabamento_acao as finish
import midia
import subprocess


def progress(*_):pass
def running():return False


class Training(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=f.pasta('midia')
        cls.video='midia/motion.mp4'
        cls.images=['midia/pose0.png','midia/pose1.png','midia/pose2.png']
        frames=[]
        for t in range(48):
            a=np.full((120,160,3),25,np.uint8)
            cv.rectangle(a,(12+t,30),(67+t,80),(70,160,220),-1)
            cv.circle(a,(50+t,50),10,(200,100,50),-1)
            frames.append(a)
        for name,i in zip(cls.images,[5,7,10]):
            (root/Path(name).name).write_bytes(cv.imencode('.png',frames[i])[1].tobytes())
        subprocess.run(midia.BASE+['-f','rawvideo','-s','160x120','-r','24','-pix_fmt','bgr24',
            '-i','pipe:0','-an','-c:v','libx264','-pix_fmt','yuv420p',str(root/'motion.mp4')],
            check=True,input=np.stack(frames).tobytes(),timeout=20)
        cls.op=dict(videos=[cls.video],nome='Test',fps=24,epocas=2)
        cls.report=e.executar(cls.op,progress,running)
        cls.key=cls.report['modelo']

    def test_holdout(self):
        r=self.report
        self.assertGreater(r['clipes'][0]['teste'],1)
        self.assertGreater(r['amostras'],0)
        self.assertEqual(r['parametros'],2224)
        self.assertNotIn('pesos',e.consultar_entremeios(self.key)['modelos'][0])
        self.assertTrue(np.any(e._weights(e._read(self.key))[-2]!=0))
        self.assertNotIn(self.video,json.dumps(e._read(self.key)))

    def test_permission(self):
        with self.assertRaisesRegex(ValueError,'DIREITOS'):
            e.treinar_entremeios([self.video])
        with patch.object(e.tarefas,'iniciar') as mock:
            with self.assertRaisesRegex(ValueError,'VIDEOS'):
                e.treinar_entremeios([self.video]*2,True)
            mock.assert_not_called()

    def test_prepare(self):
        spec=e.interpolar_desenhos(self.images,'treinado',self.key,[3,2])
        self.assertEqual(spec['inferencias'],3)
        self.assertTrue(spec['validar_apenas'])
        with self.assertRaisesRegex(ValueError,'PAR'):
            e.interpolar_desenhos(self.images[:1]*2,'treinado',self.key)
        with self.assertRaisesRegex(ValueError,'INTERVALOS'):
            e.interpolar_desenhos(self.images,'treinado',self.key,[2])
        with self.assertRaisesRegex(ValueError,'MODELO'):
            e.interpolar_desenhos(self.images,'treinado','a'*16)

    def test_external(self):
        with patch.object(e,'_art',return_value=np.zeros((320,512,3),'uint8')), \
             patch('neural.diagnostico',return_value=dict(fluxos=[])), \
             patch('estudio_acao.estilizar_video') as send:
            with self.assertRaisesRegex(ValueError,'TOONCRAFTER'):
                e.interpolar_desenhos(self.images[:2],'tooncrafter',validar_apenas=False)
            send.assert_not_called()
            with patch('neural.diagnostico',return_value=dict(fluxos=[dict(id='tooncrafter-512',disponivel=True)])):
                e.interpolar_desenhos(self.images[:2],'tooncrafter',validar_apenas=False)
                send.assert_called_once_with(fluxo='tooncrafter-512',texto='',referencia=self.images[0],final=self.images[1])

    def test_encode(self):
        r=e.desenhos(dict(modelo=self.key,imagens=self.images,intervalos=[3,2],fps=24),progress,running)
        self.assertEqual(r['quadros'],6)
        self.assertEqual(r['inferencias'],3)
        self.assertTrue(f.recurso(r['fonte']).is_file())

    def test_finish(self):
        op=dict(modelo=self.key,video=self.video,motor='treinado',fps=48,preservar=[.5],desfoque=0)
        r=finish.executar(op,progress,running)
        self.assertEqual(r['quadros'],96)
        self.assertGreater(r['inferencias'],0)
        self.assertEqual(r['pares']['protegido'],2)
        with self.assertRaisesRegex(ValueError,'MODELO'):
            finish.conferir(dict(op,modelo=None))

    def test_endpoints(self):
        net=e.Rede(self.key)
        a,b=[e._art(name) for name in self.images[:2]]
        d,_=e.motion(a,b)
        self.assertTrue(np.array_equal(a,net.quadro(a,b,d,0)))
        self.assertTrue(np.array_equal(b,net.quadro(a,b,d,1)))
        self.assertEqual(e.motion(a,a)[1],'pausa')
        self.assertEqual(e.motion(a,255-a)[1],'corte')

    def test_wide_atlas(self):
        name='midia/wide.png'
        im=np.full((112,4920,4),(50,90,140,255),np.uint8)
        file=f.pasta("midia")/"wide.png"
        file.write_bytes(cv.imencode(".png",im)[1].tobytes())
        tiles=list(e._drawing_sequence([name],(4,1),0))
        self.assertEqual(len(tiles),4)
        np.testing.assert_array_equal(tiles[0][0,0],[50,90,140])
        with self.assertRaisesRegex(ValueError,"IMAGEM"):e._art(name)
        im[0,0,3]=0
        file.write_bytes(cv.imencode(".png",im)[1].tobytes())
        with self.assertRaisesRegex(ValueError,"ALFA"):next(e._drawing_sequence([name],(4,1),0))

    def test_cancel(self):
        before=set(f.pasta('entremeios').iterdir())
        with self.assertRaises(InterruptedError):e.executar(self.op,progress,lambda:True)
        self.assertEqual(before,set(f.pasta('entremeios').iterdir()))


if __name__=='__main__':
    try:unittest.main()
    finally:tmp.cleanup()
