"""Testes sem modelos nem dados pessoais. A síntese de ensaio usa um tom de medição."""
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import numpy as np
import filme
import interpretacao as fala
import midia
import tarefas


class Interpretacao(unittest.TestCase):
    def test_valores(self):
        texto='Em 01/08/2026, às 08h30, o valor foi R$ 1.234,56. Mudou 2,5%.'
        _,frases=fala.planejar(texto,0,None,'documental')
        self.assertEqual(frases[0].texto,'Em primeiro de agosto de dois mil e vinte e seis, às oito horas e trinta minutos, o valor foi mil duzentos e trinta e quatro reais e cinquenta e seis centavos.')
        self.assertEqual(frases[1].texto,'Mudou dois vírgula cinco por cento.')
        for numero,esperado in [('100','cem'),('101','cento e um'),('001','zero zero um'),
                ('1999','mil novecentos e noventa e nove'),('1.000.000','um milhão'),
                ('1.000.000.000','um bilhão'),('12km/h','doze quilômetros por hora'),
                ('R$1,01','um real e um centavo'),('R$0,25','vinte e cinco centavos'),
                ('-8°C','menos oito graus Celsius'),('31/02/2024','31/02/2024')]:
            self.assertEqual(fala._ler(numero),esperado)

    def test_dicionario(self):
        _,itens=fala.planejar('A IA do Projeto Azul, em 3D!',0,None,'natural',
                              {'ia':'inteligência artificial','Projeto':'X','Projeto Azul':'Céu','Céu':'Y'})
        self.assertEqual(itens[0].texto,'A inteligência artificial do Céu, em três dê!')
        for d in ([1],{'x':''},{'X':'[pausa=5]'},{'x':'a','X':'b'},{'x':'a'*161}):
            with self.assertRaises(ValueError):
                fala.dicionario(d)

    def test_trocas(self):
        roteiro='[pausa=250] Sim. [voz=Helena][emoção=dramático] Cuidado! [pausa=500ms] [voz=padrão][emocao=padrao] Que alegria!'
        entrada,trechos=fala.planejar(roteiro,0,'Cadu','automatico')
        self.assertEqual(entrada,250)
        self.assertEqual([t.voz for t in trechos],['Cadu','Helena','Cadu'])
        self.assertEqual([t.perfil for t in trechos],['natural','dramatico','alegre'])
        self.assertEqual([t.pausa for t in trechos],[160,500,0])
        self.assertNotIn('[',fala.texto_limpo(roteiro))
        for texto in ('[pausa=1]','ok [pausa=10001]','teste [emocao=qualquer]','[voz=] teste'):
            with self.assertRaises(ValueError):
                fala.planejar(texto,0,None,'automatico')

    def test_automatico(self):
        _,frases=fala.planejar('Respire. Em perigo… Um segredo? Atenção! Em 1999.',5,None,'automatico')
        self.assertEqual([t.perfil for t in frases],['calmo','dramatico','intimo','energico','documental'])
        self.assertTrue(all(-5<=t.ritmo<=5 for t in frases))
        self.assertGreater(frases[1].pausa,frases[0].pausa)

    def test_legenda(self):
        roteiro='[voz=Cadu] A IA [pausa=450] custa R$ 15,50!'
        dic={'IA':'inteligência artificial'}
        frase='A inteligência artificial custa quinze reais e cinquenta centavos'
        palavras=[dict(texto=w,inicio=i*.5,fim=(i+1)*.5) for i,w in enumerate(frase.split())]
        alinhado=fala.alinhar(palavras,roteiro,dic,tarefas.alinhar)
        self.assertEqual([p['texto'] for p in alinhado],['A','IA','custa','R$','15,50!'])
        self.assertEqual(alinhado[1]['inicio'],.5)
        self.assertEqual(alinhado[1]['fim'],1.5)
        self.assertEqual(alinhado[-1]['fim'],palavras[-1]['fim'])
        self.assertTrue(all(a['fim']<=b['inicio'] for a,b in zip(alinhado,alinhado[1:])))
        self.assertEqual(fala.alinhar(palavras,'Outro assunto.',None,tarefas.alinhar),[])
        self.assertEqual(fala.alinhar([],roteiro,dic,tarefas.alinhar),[])

    def test_sapi(self):
        _,frases=fala.planejar('Veja <audio> & "fala". [pausa=280] Respire.',0,None,'intimo')
        xml=ET.fromstring(midia._xml_sapi(frases))
        self.assertEqual(len(xml.findall('.//audio')),0)
        self.assertEqual(xml.find('silence').get('msec'),'280')
        self.assertEqual(xml.find('rate').get('absspeed'),'-1')
        self.assertEqual(xml.find('.//pitch').get('absmiddle'),'-1')

    def test_inflexao(self):
        pico=15000
        sinal=(pico*np.sin(2*np.pi*400*np.arange(48000)/48000)).astype('<i2').tobytes()
        self.assertEqual(midia._modular(sinal,1.,1.),sinal)
        mod=np.frombuffer(midia._modular(sinal,2**(1/12),.8),dtype='<i2')
        freq=np.argmax(abs(np.fft.rfft(mod)))*48000/len(mod)
        self.assertAlmostEqual(freq,400*2**(1/12),delta=1)
        self.assertAlmostEqual(max(mod),pico*.8,delta=4)

    def test_sintese_e_silencios(self):
        vozes={'Faber • Português':Path('pt_BR-faber-medium.onnx'),
               'Helena • Português':Path('pt_BR-helena-medium.onnx'),
               'Cadu • Português':Path('pt_BR-cadu-medium.onnx')}
        for nome,modelo in vozes.items():
            for alias in (nome.split()[0],modelo.stem,modelo.name,nome):
                self.assertEqual(midia._escolher(alias,vozes),nome)
        hz=22050
        tom=(10000*np.sin(2*np.pi*300*np.arange(hz//5)/hz)).astype('<i2').tobytes()
        falas=[]
        class Sintetizador:
            config=SimpleNamespace(sample_rate=hz)
            @classmethod
            def load(cls,path):
                return cls()
            def synthesize(self,texto,syn_config):
                falas.append((texto,syn_config))
                yield SimpleNamespace(audio_int16_bytes=tom)
        def config(length_scale,noise_scale=.667):
            return length_scale,noise_scale
        modulo=SimpleNamespace(PiperVoice=Sintetizador,SynthesisConfig=config)
        with tempfile.TemporaryDirectory(prefix='travessia-fala-teste-') as tmp:
            pasta=Path(tmp).resolve()/'narração temporária'
            with (patch.object(filme,'HOME',pasta),patch.object(midia,'HOME',pasta),
                  patch.object(midia,'_modelos',return_value=vozes),
                  patch.dict(sys.modules,{'piper_tts':modulo})):
                r=midia.narrar('[pausa=100] Primeiro. [pausa=300] Segundo! [pausa=500] [voz=Helena][emocao=calmo] IA.',0,'Faber','natural',{'IA':'inteligência artificial'})
                self.assertEqual(falas[-1][0],'inteligência artificial.')
                self.assertNotEqual(falas[-1][1],falas[0][1])
                self.assertEqual(r['interpretacao'],'natural')
                rel=r['relatorio_interpretacao']
                self.assertEqual(len(rel['vozes']),2)
                self.assertEqual(rel['pausas_ms'],900)
                self.assertAlmostEqual(rel['trechos'][1]['inicio'],.6,places=3)
                self.assertAlmostEqual(rel['trechos'][2]['inicio'],1.3,places=3)
                with wave.open(str(pasta/r['arquivo']),'rb') as wav:
                    self.assertEqual(wav.getframerate(),48000)
                    amostras=np.frombuffer(wav.readframes(wav.getnframes()),dtype='<i2')
                    for a,b in ((0,.1),(.31,.59),(.81,1.29)):
                        self.assertFalse(amostras[round(a*48000):round(b*48000)].any())
                    self.assertTrue(amostras[7000:10000].any())


if __name__=='__main__':
    unittest.main()
