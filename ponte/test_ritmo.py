"""Ensaios locais com impulsos e tons isolados de medição, sem biblioteca pessoal."""
from pathlib import Path
import os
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
import ritmo
from desktop import speech

HZ=48000


def salvar(path,data):
    with wave.open(str(path),'wb') as wav:
        wav.setparams((1,2,HZ,0,'NONE','not compressed'))
        wav.writeframes((data*30000).astype('<i2').tobytes())


def tom(hz,segundos):
    return np.sin(2*np.pi*hz*np.arange(round(HZ*segundos))/HZ)


def nivel(audio,inicio,hz):
    trecho=audio[round(HZ*inicio):round(HZ*inicio)+HZ//5]
    return abs(np.fft.rfft(trecho)[hz//5])/len(trecho)


class TesteRitmo(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='travessia-ritmo-')
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()/'ensaios em português'
        for mod in f,midia:
            p=patch.object(mod,'HOME',self.root)
            p.start()
            self.addCleanup(p.stop)
        self.media=f.pasta('midia')

    def mix(self,filme):
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            path=midia.audio(filme,Path(temp),{},lambda:False)
            with wave.open(str(path),'rb') as wav:
                self.assertEqual((wav.getframerate(),wav.getnchannels()),(HZ,2))
                self.assertEqual(wav.getnframes(),round(filme.resumo()['quadros']/filme.fps*HZ))
                return np.frombuffer(wav.readframes(wav.getnframes()),dtype='<i2')[::2]/32768

    def test_teto_de_amostras(self):
        salvar(self.media/'curta.wav',tom(400,.08))
        for fps in (24,25,30,50,60):
            p=f.Filme(nome='Curta',fps=fps,cenas=[dict(fonte='@1',duracao=.7)],
                      voz='midia/curta.wav',ambiente='midia/curta.wav',normalizar=True)
            with tempfile.TemporaryDirectory(dir=self.root) as temp:
                path=midia.audio(p,Path(temp),{},lambda:False)
                grafo=(Path(temp)/'audio.txt').read_text('ascii')
                self.assertNotIn('apad,',grafo)
                n=p.resumo()['quadros']*(48000//fps)
                self.assertIn('apad=whole_len='+str(n),grafo)
                self.assertLessEqual(path.stat().st_size,n*4+65536)
                with wave.open(str(path),'rb') as mix:self.assertEqual(mix.getnframes(),n)

    def test_batidas(self):
        for bpm in (90,120,150):
            dados=np.zeros(5*HZ)
            for a in np.arange(.15,4.95,60/bpm):
                p=round(a*HZ)
                dados[p:p+200]=np.hanning(200)
            salvar(self.media/'pulso.wav',dados)
            cenas=[dict(fonte='@1',duracao=1.3,transicao='dissolver',fusao=.25),
                   dict(fonte='@2',duracao=1.2),dict(fonte='@3',duracao=2)]
            for fps in (24,25,30,50,60):
                with self.subTest(bpm=bpm,fps=fps):
                    original=f.Filme(nome='Luz',cenas=cenas,trilha='midia/pulso.wav',fps=fps)
                    novo,rel=ritmo.sincronizar(original)
                    self.assertAlmostEqual(rel['bpm'],bpm,delta=2)
                    self.assertGreater(rel['ajustados'],0)
                    self.assertEqual(original.resumo()['quadros'],novo.resumo()['quadros'])
                    self.assertEqual(original.tempos()[2],novo.tempos()[2])
                    self.assertEqual(original.cenas[0].duracao,1.3)
                    for c in rel['cortes']:
                        self.assertAlmostEqual(c['batida'],c['depois'],delta=.501/fps)

    def test_sem_pulso(self):
        filme=f.Filme(nome='Pausa',cenas=[dict(fonte='@1',duracao=3)])
        with self.assertRaises(ValueError):
            ritmo.sincronizar(filme)
        salvar(self.media/'nada.wav',np.zeros(HZ))
        filme.trilha='midia/nada.wav'
        novo,rel=ritmo.sincronizar(filme)
        self.assertEqual(filme,novo)
        self.assertIn('aviso',rel)

    def test_ducking(self):
        salvar(self.media/'base.wav',tom(400,.55))
        salvar(self.media/'fala.wav',np.concatenate((tom(900,1),np.zeros(HZ),tom(900,1))))
        filme=f.Filme(nome='Voz',cenas=[dict(fonte='@1',duracao=5)],trilha='midia/base.wav',
                      voz='midia/fala.wav',volume_voz=.4,inicio_voz=.8,fade=0)
        a=self.mix(filme)
        filme.ducking=False
        b=self.mix(filme)
        for t in (.2,2.5,4.6):
            self.assertAlmostEqual(nivel(a,t,400),nivel(b,t,400),delta=.01)
        for t in (1.1,3.3):
            self.assertLess(nivel(a,t,400),.5*nivel(b,t,400))
            self.assertAlmostEqual(nivel(a,t,900),nivel(b,t,900),delta=.002)

    def test_ambiente_e_efeito(self):
        salvar(self.media/'amb.wav',tom(220,.4))
        salvar(self.media/'efeito.wav',tom(1100,2))
        cenas=[dict(fonte='@1',duracao=1,transicao='luz',fusao=.25),
               dict(fonte='@2',duracao=1,instante_efeito=.25,som_efeito='midia/efeito.wav'),
               dict(fonte='@3',duracao=1)]
        filme=f.Filme(nome='Mix',cenas=cenas,ambiente='midia/amb.wav',fade=0)
        a=self.mix(filme)
        for t in (.5,2):
            self.assertGreater(nivel(a,t,220),.02)
            self.assertLess(nivel(a,t,1100),.001)
        self.assertGreater(nivel(a,1.25,1100),.1)
        filme.normalizar=True
        b=self.mix(filme)
        self.assertLess(np.max(np.abs(b)),.95)
        self.assertFalse(np.array_equal(a,b))

    def test_perfis_e_modelos(self):
        with self.assertRaises(ValueError):
            midia.narrar('Exemplo.',0,None,'ausente')
        natural=list(midia._frases('Uma frase. Outra?',0,'natural'))
        calmo=list(midia._frases('Uma frase. Outra?',0,'calmo'))
        energia=list(midia._frases('Uma frase. Outra?',0,'energico'))
        self.assertGreater(calmo[0][2],natural[0][2])
        self.assertGreater(energia[1][1],natural[1][1])
        self.assertEqual(len(list(midia._frases('a'*999,0,'documental'))),3)
        faber=self.media/'pt_BR-faber-medium.onnx'
        for nome in (faber.name,'pt_BR-extra-low.onnx','pt_BR-incompleta-low.onnx','depth.onnx'):
            (self.media/nome).touch()
            if 'incompleta' not in nome:
                (self.media/(nome+'.json')).touch()
        with patch.object(speech,'MODELS',self.media),patch.object(speech,'PIPER',faber):
            self.assertEqual(list(midia._modelos()),[speech.VOICE,'pt_BR-extra-low (Piper)'])
            def simular(saida,modelo,frases):
                self.assertEqual(modelo,self.media/'pt_BR-extra-low.onnx')
                salvar(saida,tom(300,.75))
            with patch.object(midia,'_piper',side_effect=simular):
                dados=midia.narrar('Texto de teste.',-2,'extra','documental')
                self.assertEqual(dados['duracao'],.75)
                self.assertTrue(f.recurso(dados['arquivo'],f.AUDIOS).is_file())


if __name__=='__main__':
    unittest.main()
