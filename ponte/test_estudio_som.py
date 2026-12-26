"""Ensaios de remistura com imagens sintéticas e sinais de medição isolados."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave


HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]

import numpy as np
import filme as f
import midia
import estudio_som as som


HZ=som.HZ


def sinal(path,hz,duracao,amplitude=.23):
    t=np.arange(round(duracao*HZ))/HZ
    amostras=amplitude*np.sin(2*np.pi*hz*t)
    with wave.open(str(path),'wb') as w:
        w.setparams((1,2,HZ,0,'NONE',''))
        w.writeframes((amostras*32767).astype('<i2').tobytes())


def nivel(audio,t,hz):
    trecho=audio[round(t*HZ):round(t*HZ)+HZ//5]
    return abs(np.fft.rfft(trecho)[hz//5])*2/len(trecho)


def executar(*args):
    return subprocess.check_output(midia.BASE+list(args),timeout=30,
                                   creationflags=midia.FLAGS,stdin=subprocess.DEVNULL)


def ler(nome):
    arq=f.recurso(nome,('.mp4',))
    # Medir um canal sem somar os dois. A matriz estéreo -> mono de FFmpeg
    # em ponto flutuante pode acrescentar 3 dB a sinais idênticos.
    dados=executar(*midia.entrada(arq),'-map','0:a:0','-f','f32le','-ar',str(HZ),'-ac','2','pipe:1')
    return np.frombuffer(dados,dtype='<f4')[::2]


def video_bruto(arq):
    return executar(*midia.entrada(arq),'-map','0:V:0','-c:v','copy','-f','h264','pipe:1')


class EstudioSom(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='crossing-som-teste-')
        self.addCleanup(tmp.cleanup)
        self.raiz=Path(tmp.name).resolve()/'Som de ação'
        for modulo in f,midia:
            trocar=patch.object(modulo,'HOME',self.raiz)
            trocar.start()
            self.addCleanup(trocar.stop)
        self.pasta=f.pasta('midia')
        self.video='exportados/plano.mp4'
        self.arq=f.pasta('exportados')/'plano.mp4'
        executar('-f','lavfi','-i','testsrc2=size=160x90:rate=24:duration=3.5',
                 '-c:v','libx264','-preset','veryfast','-an',str(self.arq))
        for nome,hz,d in [('trilha',480,.25),('ar',600,.4),('efeito',800,.59),('voz',1240,.95)]:
            sinal(self.pasta/(nome+'.wav'),hz,d)

    def test_lufs_repetivel(self):
        params=dict(video=self.video,ambiente='midia/ar.wav',voz='midia/voz.wav',inicio_voz=.9,alvo_lufs=-18.)
        a,b=[som.mixar(**params) for _ in range(2)]
        self.assertTrue(a['ducking'])
        self.assertEqual(a['sonoridade'],b['sonoridade'])
        self.assertAlmostEqual(a['sonoridade']['depois']['lufs'],-18.,delta=.6)
        self.assertLess(a['sonoridade']['depois']['pico_dbtp'],-1.)
        self.assertEqual(video_bruto(self.arq),video_bruto(f.recurso(a['fonte'])))
        with self.assertRaises(ValueError):som.mixar(self.video,voz='midia/voz.wav',alvo_lufs=-3.)

    def test_camadas_repeticao_e_voz(self):
        bytes_originais=self.arq.read_bytes()
        params=dict(video=self.video,trilha='midia/trilha.wav',ambiente='midia/ar.wav',
                    efeitos='midia/efeito.wav',voz='midia/voz.wav',inicio_voz=.85)
        r=som.mixar(**params)
        sem=som.mixar(**params,ducking=False)
        self.assertNotEqual(r['fonte'],sem['fonte'])
        self.assertEqual(self.arq.read_bytes(),bytes_originais)
        self.assertEqual(video_bruto(self.arq),video_bruto(f.recurso(r['fonte'])))
        self.assertEqual((r['duracao'],r['quadros'],r['ducking']),(3.5,84,True))
        a,b=ler(r['fonte']),ler(sem['fonte'])
        self.assertLessEqual(abs(len(a)-round(3.5*HZ)),1024)
        for freq in (480,600):
            self.assertGreater(nivel(a,.28,freq),.018)
            self.assertLess(nivel(a,1.3,freq),nivel(b,1.3,freq)*.45)
            self.assertGreater(nivel(a,3.05,freq),nivel(b,3.05,freq)*.82)
        self.assertGreater(nivel(a,.12,800),.07)
        self.assertLess(nivel(a,1.1,800),.003)
        self.assertLess(nivel(a,.5,1240),.003)
        self.assertGreater(nivel(a,1.1,1240),.12)
        self.assertLess(nivel(a,2.2,1240),.003)

    def test_original_mais_longo_e_limitador(self):
        sinal(self.pasta/'forte.wav',760,4.5,.92)
        novo=self.pasta/'com som.mp4'
        executar(*midia.entrada(self.arq),*midia.entrada(self.pasta/'forte.wav'),
                 '-c:v','copy','-c:a','aac',str(novo))
        r=som.mixar('midia/com som.mp4',volume_original=2,voz='midia/forte.wav',volume_voz=2)
        a=ler(r['fonte'])
        self.assertEqual(r['duracao'],3.5)
        self.assertFalse(r['ducking'])
        self.assertEqual(video_bruto(novo),video_bruto(f.recurso(r['fonte'])))
        self.assertLessEqual(abs(len(a)-round(3.5*HZ)),1024)
        self.assertGreater(nivel(a,2,760),.53)
        self.assertLess(np.max(np.abs(a[HZ:-HZ])),1)

    def test_revisao_ja_exportada(self):
        filme=f.Filme(nome='Teste',cenas=[dict(fonte=self.video,duracao=3.5)])
        id_=f.salvar(filme)['projeto']
        with self.assertRaises(ValueError):
            som.mixar(id_,voz='midia/voz.wav')
        doc=dict(estado='concluida',tipo='render',resultado=dict(projeto=id_,fonte=self.video))
        f.registro(f.uid(),'tarefas').write_text(json.dumps(doc),'utf8')
        r=som.mixar(id_,voz='midia/voz.wav')
        self.assertEqual(r['original'],self.video)
        self.assertFalse(r['ducking'])
        audio=ler(r['fonte'])
        self.assertGreater(nivel(audio,.1,1240),.12)
        self.assertLess(np.max(np.abs(audio[2*HZ:])),.001)

    def test_erros_nao_publicam(self):
        (self.pasta/'ruim.wav').write_bytes(b'arquivo sem amostras')
        for dados in ({},{'volume_original':1},{'trilha':'midia/ruim.wav'},
                      {'voz':'midia/voz.wav','inicio_voz':3.5},
                      {'efeitos':'../externo.wav'},{'ambiente':'https://localhost/vento.wav'},
                      {'trilha':'midia/ar.wav','volume_voz':float('nan')},
                      {'trilha':'midia/ar.wav','volume_trilha':-1},
                      {'voz':'midia/voz.wav','volume_voz':2.1},
                      {'volume_original':float('inf')},{'ducking':'sim'}):
            with self.subTest(dados=dados), self.assertRaises(ValueError):
                som.mixar(self.video,**dados)
        with patch.object(som,'SEGUNDOS',2), self.assertRaises(ValueError):
            som.mixar(self.video,trilha='midia/ar.wav')
        self.assertEqual(list(self.arq.parent.iterdir()),[self.arq])


if __name__=='__main__':
    unittest.main()
