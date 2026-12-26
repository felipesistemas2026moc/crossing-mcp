"""Séries sintéticas em acervo isolado. Os MP4 são renderizados e decodificados."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import numpy as np
from PIL import Image
import capitulos as c
import filme as f
import midia
import montagem


class Capitulos(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='travessia-teste-capitulos-')
        self.addCleanup(tmp.cleanup)
        self.raiz=Path(tmp.name).resolve()/'Série com acentos'
        for mod in (f,midia,montagem):
            self.enterContext(patch.object(mod,'HOME',self.raiz))
        self.enterContext(patch.dict(os.environ,TRAVESSIA_CACHE_MIB='0'))
        self.midia=f.pasta('midia')
        for nome,cor in [('a','#008899'),('b','#ab5522')]:
            Image.new('RGB',(192,128),cor).save(self.midia/(nome+'.png'))
        with wave.open(str(self.midia/'teste.wav'),'wb') as w:
            w.setparams((1,2,48000,0,'NONE',''))
            x=np.arange(48000)/48000
            w.writeframes((10000*np.sin(2*np.pi*x*300)).astype('<i2').tobytes())

    def projeto(self,ch='a',som=False,fps=24,formato='horizontal',dur=.5):
        plano=f.Filme(nome='Capítulo #'+ch+' = luz; cor',formato=formato,
                      resolucao='rascunho',fps=fps,fade=0,voz='midia/teste.wav' if som else None,
                      cenas=[dict(fonte=f'midia/{ch}.png',duracao=dur)])
        return f.salvar(plano)['projeto']

    def executar(self,serie):
        log=[]
        r=c.render(serie,lambda p,s:log.append(p),lambda:False)
        self.assertEqual(log,sorted(log))
        self.assertEqual(log[-1],1.)
        self.assertEqual(r['estado'],'concluida')
        self.assertEqual(r['sha256'],hashlib.sha256((self.raiz/r['fonte']).read_bytes()).hexdigest())
        return r

    def test_misto(self):
        ids=[self.projeto(),self.projeto('b',True,30,'vertical'),
             self.projeto(fps=25,dur=.52),self.projeto('b',True,60,'quadrado')]
        serie=c.criar('Quatro momentos',ids)['serie']
        r=self.executar(serie)
        self.assertEqual((r['largura'],r['altura'],r['fps'],r['quadros']),(640,360,24,48))
        self.assertEqual(r['capitulos'],4)
        arq=f.recurso(r['fonte'],('.mp4',))
        som=subprocess.check_output(midia.BASE+midia.entrada(arq)+
                                    ['-map','0:a:0','-ac','1','-f','s16le','pipe:1'])
        pcm=np.frombuffer(som,dtype='<i2')
        self.assertTrue(96000<=len(pcm)<97024)
        for i,bloco in enumerate(r['blocos']):
            self.assertEqual(bloco['audio_original'],bool(i%2))
            x=pcm[i*24000+4000:(i+1)*24000-4000]
            self.assertEqual(bool(np.abs(x).max()>5000),bool(i%2))
        metas=subprocess.check_output(midia.BASE+midia.entrada(arq)+['-f','ffmetadata','pipe:1'])
        self.assertEqual(metas.count(b'[CHAPTER]'),4)
        self.assertIn('Capítulo'.encode(),metas)
        self.assertEqual(len(list(f.pasta('exportados').glob('*.mp4'))),1)

    def test_cancelar_retomar(self):
        serie=c.criar('Retomada',[self.projeto(),self.projeto('b')])['serie']
        stop=[]
        def progresso(p,s):
            if 'Verificado' in s:
                stop.append(True)
        with self.assertRaises(InterruptedError):
            c.render(serie,progresso,lambda:bool(stop))
        doc=c.consultar(serie)
        self.assertEqual((doc['estado'],doc['concluidos']),('cancelada',1))
        self.assertFalse(list(f.pasta('exportados').glob('*.mp4')))
        memoria=c._ler(serie)
        memoria.update(estado='executando')
        c._salvar(memoria)
        self.assertEqual(c.consultar(serie)['estado'],'interrompida')
        r=self.executar(serie)
        self.assertEqual(r['retomados'],1)
        with patch.object(montagem,'render',side_effect=AssertionError('repetição indevida')):
            repetido=self.executar(serie)
        self.assertEqual(repetido['retomados'],2)
        self.assertEqual(r['fonte'],repetido['fonte'])

    def test_invalida_so_o_necessario(self):
        serie=c.criar('Verificação',[self.projeto(),self.projeto('b')])['serie']
        primeiro=self.executar(serie)
        Image.new('RGB',(192,128),'#0fff11').save(self.midia/'a.png')
        novo=self.executar(serie)
        self.assertEqual(novo['retomados'],1)
        self.assertNotEqual(novo['sha256'],primeiro['sha256'])
        self.assertTrue((self.raiz/primeiro['fonte']).exists())
        with c._video(c._pasta(serie),1).open('r+b') as bloco:
            bloco.write(b'corrompido')
        recuperado=self.executar(serie)
        self.assertEqual(recuperado['retomados'],1)
        fim=self.raiz/recuperado['fonte']
        fim.write_bytes(b'arquivo incompleto')
        self.assertEqual(c.consultar(serie)['estado'],'interrompida')
        final=self.executar(serie)
        self.assertEqual(final['retomados'],2)
        self.assertNotEqual(final['fonte'],recuperado['fonte'])

    def test_falha_e_persistencia(self):
        serie=c.criar('Falha',[self.projeto()])['serie']
        with patch.object(c,'_juntar',side_effect=OSError('armazenamento indisponível')):
            with self.assertRaises(OSError):
                self.executar(serie)
        self.assertEqual(c.consultar(serie)['estado'],'erro')
        self.assertEqual(self.executar(serie)['retomados'],1)
        antes=c._ler(serie)
        with patch.object(c.os,'replace',side_effect=OSError('escrita interrompida')):
            with self.assertRaises(OSError):
                c._salvar(dict(antes,nome='Alteração'))
        self.assertEqual(c._ler(serie),antes)
        self.assertFalse(list(f.pasta('series').glob('*.part')))
        with c._trava(c._pasta(serie)):
            with self.assertRaises(BlockingIOError):
                self.executar(serie)

    def test_uma_hora_e_limites(self):
        plano=f.Filme(nome='Trinta minutos',cenas=[dict(fonte='midia/a.png',duracao=180)]*10)
        projeto=f.salvar(plano)['projeto']
        doc=c.criar('Uma hora',[projeto,projeto])
        self.assertEqual(doc['duracao'],3600.)
        for chave in ['../arquivo','000000000000000g','file:///segredo',None]:
            with self.assertRaises(ValueError):
                c.consultar(chave)
            with self.assertRaises(ValueError):
                c.criar('Inválido',[chave])
        with self.assertRaises(ValueError):
            c.criar('Vazio',[])


if __name__=='__main__':
    unittest.main()
