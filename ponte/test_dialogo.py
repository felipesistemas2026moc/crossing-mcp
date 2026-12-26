"""Diálogos com sinais sintéticos e um projeto isolado. Não requer TTS nem serviços."""
from contextlib import ExitStack
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

from PIL import Image
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
from desktop import projects
import animacao
import dialogo
import filme as f
import labial
import midia
import montagem
import personagem


class Dialogo(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.home = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='Crossing-dublagem-teste-'))).resolve()
        for mod in (f,midia,montagem):
            stack.enter_context(patch.object(mod,'HOME',self.home))
        pasta = f.pasta('midia')
        Image.new('RGB',(384,216),'#85acde').save(pasta/'fundo.png')
        for nome,freq in (('a',223),('b',315),('mudo',0)):
            with wave.open(str(pasta/(nome+'.wav')),'wb') as w:
                w.setparams((1,2,48000,0,'NONE','NONE'))
                t = np.arange(28800)/48000
                x = .61*np.sin(2*np.pi*freq*t)
                x[(t<.075)|(t>.525)]=0.
                w.writeframes(np.rint(x*32767).astype('<i2').tobytes())
        elenco = [f.Ator(nome=n,chaves=[f.Chave(segundo=0,x=x,y=.64,escala=1.15)])
                  for n,x in (('Hana',.25),('Nina',.75))]
        anime = f.Anime(fundo='midia/fundo.png',atores=elenco)
        plano = f.Filme(nome='Rede',resolucao='rascunho',fade=0,cenas=[f.Cena(fonte='@anime',anime=anime,duracao=2)])
        self.id = f.salvar(plano)['projeto']
        self.a = dict(ator='Hana',audio='midia/a.wav',texto='A',emocao='alegria')
        self.b = dict(ator='Nina',audio='midia/b.wav',texto='U',emocao='tristeza')

    def test_revisao_e_tempos(self):
        r = dialogo.montar(self.id,[self.a,self.b])
        self.assertEqual(r['anterior'],self.id)
        self.assertIsNone(f.abrir(self.id)[0].voz)
        plano,_ = f.abrir(r['projeto'])
        self.assertEqual(plano.dialogo,r['dialogo'])
        self.assertAlmostEqual(r['falas'][1]['inicio'],.8)
        self.assertEqual([p['texto'] for p in projects._srt(f.recurso(plano.legendas,('.srt',)))],['A','U'])
        with wave.open(str(f.recurso(plano.voz,f.AUDIOS)),'rb') as wav:
            self.assertEqual(wav.getframerate(),48000)
            self.assertEqual(wav.getnframes(),67200)
            pcm = np.frombuffer(wav.readframes(67200),'<i2')
            self.assertEqual(np.max(np.abs(pcm[28800:38400])),0)
        fala = labial.Fala(plano,[])
        self.assertEqual(fala.boca(.3).para('Nina').abertura,0)
        self.assertEqual(fala.boca(.3).para('HANA').visema,'a')
        self.assertEqual(fala.boca(.7).elenco,{})
        self.assertEqual(fala.boca(1.1).para('Nina').visema,'u')
        self.assertEqual(fala.boca(1.1).para('Nina').emocao,'tristeza')
        plano.inicio_voz=.2
        self.assertEqual(labial.Fala(plano,[]).boca(.1).elenco,{})
        plano.volume_voz=0
        self.assertEqual(labial.Fala(plano,[]).boca(.5).para('Hana').abertura,0)

    def test_sobreposicao(self):
        r = dialogo.montar(self.id,[self.a,dict(self.b,inicio=.1)])
        plano,_ = f.abrir(r['projeto'])
        fala = labial.Fala(plano,[])
        boca = fala.boca(.28)
        self.assertGreater(boca.para('Hana').largura,boca.para('Nina').largura)
        self.assertGreater(boca.para('Hana').abertura,boca.para('Nina').abertura)
        self.assertEqual(boca.para('Nina').emocao,'tristeza')
        self.assertEqual(boca.para('Lume').abertura,0)
        self.assertLess(r['ganho'],1)
        self.assertTrue(r['avisos'])

    def test_ritmo_e_ajuste(self):
        r = dialogo.montar(self.id,[dict(self.a,ritmo=1.25,ajuste_labial=.1)],False)
        self.assertIsNone(r['legendas'])
        self.assertAlmostEqual(r['duracao_dialogo'],.48,delta=.04)
        fala = labial.Fala(f.abrir(r['projeto'])[0],[])
        self.assertEqual(fala.boca(.1).para('Hana').abertura,0)
        self.assertGreater(fala.boca(.3).para('Hana').abertura,.3)
        r = dialogo.montar(self.id,[dict(self.a,pausa=0),dict(self.a,ajuste_labial=-.13,texto='O')])
        fala = labial.Fala(f.abrir(r['projeto'])[0],[])
        self.assertEqual(fala.boca(.48).para('Hana').visema,'a')
        self.assertEqual(fala.boca(.59).para('Hana').visema,'o')

    def test_ilustracao(self):
        r = dialogo.montar(self.id,[self.a,self.b])
        plano,_ = f.abrir(r['projeto'])
        fala = labial.Fala(plano,[])
        cena = animacao.Composicao(plano.cenas[0],384,216)
        with patch.object(personagem,'desenhar',wraps=personagem.desenhar) as draw:
            a = cena.quadro(.3,0,fala.boca(.3))
            b = cena.quadro(.3,0,fala.boca(1.1))
            self.assertEqual(draw.call_args_list[0].args[1]['expressao'],'alegre')
            self.assertEqual(draw.call_args_list[1].args[3],0)
            self.assertEqual(draw.call_args_list[3].args[1]['expressao'],'triste')
            self.assertGreater(np.count_nonzero(a!=b),1200)

    def test_lume_e_voz_unica(self):
        plano = f.Filme(nome='Lume',fade=0,cenas=[f.Cena(fonte='@apresentador',duracao=2)])
        r = dialogo.montar(f.salvar(plano)['projeto'],[dict(self.a,ator='Lume',emocao='medo'),
                                                      dict(self.b,ator='Narrador')])
        plano,_ = f.abrir(r['projeto'])
        fala = labial.Fala(plano,[])
        self.assertEqual(fala.boca(.3).para('Lume').emocao,'medo')
        self.assertEqual(fala.boca(1.1).para('Lume').abertura,0)
        self.assertEqual(labial.quadro(plano.cenas[0],.3,0,320,180,fala.boca(.3)).shape,(180,320,3))
        plano.voz='midia/a.wav'
        self.assertIsNone(labial.Fala(plano,[]).boca(.3).elenco)

    def test_limites_e_reversao(self):
        for falas in ([],[self.a,dict(self.a,inicio=.1)],[dict(self.a,ator='Lume')],
                      [dict(self.a,inicio=1.75)],[dict(self.a,ritmo=2)],
                      [dict(self.a,audio='midia/mudo.wav')],[dict(self.a,audio='../a.wav')]):
            with self.assertRaises(ValueError):
                dialogo.montar(self.id,falas)
        with patch.object(f,'salvar',side_effect=ValueError('erro simulado')):
            with self.assertRaises(ValueError):
                dialogo.montar(self.id,[self.a])
        self.assertEqual(list(f.pasta('gerados').iterdir()),[])


if __name__=='__main__':
    unittest.main(verbosity=2)
