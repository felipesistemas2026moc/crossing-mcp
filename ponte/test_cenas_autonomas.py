"""End-to-end CPU smoke tests for Crossing's original short shots."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import imageio_ffmpeg
import numpy as np
import cenas_autonomas as cenas


class CenasAutonomas(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='crossing-teste-cenas-')
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve(strict=True)
        env=patch.dict(os.environ,TRAVESSIA_MCP_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_motores_com_movimento_e_som(self):
        for tipo,w,h in [('duelo',180,320),('buraco_negro',320,180),('supernova',180,320),
                         ('orbita',220,220),('estrela',320,180)]:
            with self.subTest(tipo=tipo):
                dst=self.base/(tipo+'.mp4')
                progress=[]
                info=cenas.renderizar(tipo,dst,.5,w,h,42,progresso=lambda f,s:progress.append(f))
                self.assertEqual(progress,sorted(progress))
                self.assertEqual((progress[0],progress[-1]),(0,1))
                self.assertEqual(info['quadros'],15 if tipo=='duelo' else 12)
                self.assertEqual(info['elenco'],['Hana','Vesper'] if tipo=='duelo' else [])
                ff=[imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-i',str(dst)]
                video=subprocess.run(ff+['-map','0:v:0','-pix_fmt','gray','-f','rawvideo','-'],
                                     capture_output=True,check=True,timeout=30)
                for marker in (b'Video: h264',b'yuv420p',b'Audio: aac',b'48000 Hz',b'stereo'):
                    self.assertIn(marker,video.stderr)
                frames=np.frombuffer(video.stdout,np.uint8).reshape(info['quadros'],h,w)
                self.assertGreater(float(np.std(frames)),3)
                self.assertGreater(float(np.mean(np.ptp(frames,axis=0))),.35)
                audio=subprocess.run(ff+['-map','0:a:0','-f','s16le','-'],
                                     capture_output=True,check=True,timeout=30)
                pcm=np.frombuffer(audio.stdout,'<i2').reshape(-1,2)
                self.assertLess(abs(len(pcm)-24000),1025)
                self.assertGreater(np.std(pcm,axis=0).min(),15)

    def test_cancelamento_apos_inicio(self):
        dst=self.base/'incompleto.mp4'
        progress=[]
        with self.assertRaises(InterruptedError):
            cenas.renderizar('estrela',dst,5,320,180,9,progresso=lambda f,s:progress.append(f),
                             cancelar=lambda:bool(progress and progress[-1]>.08))
        self.assertFalse(dst.exists())
        self.assertLess(progress[-1],1.)

    def test_sem_substituicao(self):
        dst=self.base/'original.mp4'
        for tipo,duracao,w in [('outro',4,320),('duelo',4,319),('orbita',float('nan'),320)]:
            with self.assertRaises(ValueError):
                cenas.renderizar(tipo,dst,duracao,w,180,42)
        self.assertFalse(dst.exists())
        dst.write_bytes(b'original')
        with self.assertRaisesRegex(ValueError,'CENA_DESTINO'):
            cenas.renderizar('supernova',dst,4,320,180,42)
        self.assertEqual(dst.read_bytes(),b'original')

    def test_contatos_sem_loop(self):
        from duelo import CONTATOS
        for seconds in (4,9,30):
            _,cues=cenas._duelo(320,180,30*seconds,30,0)
            self.assertEqual(cues,[round(q*(30*seconds)/9) for q in CONTATOS])
            self.assertEqual(cues,sorted(set(cues)))

    def test_validacao_de_janelas(self):
        dst=self.base/'invalido.mp4'
        for inicio,total,quantidade in [
                (-1,24,12),(True,24,12),(0,24.,12),(0,True,12),(12,None,12),
                (0,None,12),(0,2,2),(0,2881,12),(13,24,12),(0,24,False),
                (0,24,12.),(0,24,0),(0,24,9)]:
            with self.subTest(janela=(inicio,total,quantidade)):
                with self.assertRaisesRegex(ValueError,'CENA_JANELA'):
                    cenas.renderizar('orbita',dst,.5,180,180,11,inicio_quadro=inicio,
                                     total_quadros=total,quadros_trecho=quantidade)
        with self.assertRaisesRegex(ValueError,'CENA_JANELA'):
            cenas.renderizar('duelo',dst,.5,180,180,11,total_quadros=901)
        with self.assertRaisesRegex(ValueError,'CENA_TEMPO'):
            cenas.renderizar('estrela',dst,31,180,180,11)
        self.assertFalse(dst.exists())
        self.assertEqual(cenas._janela(30,.4,12,900,None),(900,12,24))

    def _tomada(self,tipo,nome,fps,n,**janela):
        # Inspect the actual inputs to the encoder and decode its finished MP4.
        # Never render a frame twice, including when checking particle history.
        path=self.base/(nome+'.mp4')
        encode=cenas._encode
        imagens=[]
        pcm=[]
        def observar(out,wav,frame,*args):
            with wave.open(str(wav),'rb') as arquivo:
                pcm.append(arquivo.readframes(arquivo.getnframes()))
            def registrar(i):
                quadro=frame(i)
                imagens.append(quadro.tobytes())
                return quadro
            encode(out,wav,registrar,*args)
        w,h=192,128
        with patch.object(cenas,'_encode',observar):
            info=cenas.renderizar(tipo,path,n/fps,w,h,9812,**janela)
        self.assertEqual(len(imagens),n)
        self.assertEqual(info['quadros'],n)
        self.assertEqual(info['amostras_audio'],n*(48000//fps))
        self.assertEqual(len(pcm[0]),4*info['amostras_audio'])
        ff=[imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error',
            '-xerror','-i',str(path)]
        def ler(op):
            return subprocess.run(ff+op+['-'],check=True,capture_output=True,timeout=30).stdout
        pixels=ler(['-map','0:v:0','-pix_fmt','gray','-f','rawvideo'])
        video=np.frombuffer(pixels,np.uint8).reshape(n,h,w).astype('f')
        amostras=ler(['-map','0:a:0','-f','s16le'])
        audio=np.frombuffer(amostras,'<i2').reshape(-1,2)
        # AAC may pad the last packet. The native frame count is authoritative.
        self.assertGreaterEqual(len(audio),info['amostras_audio'])
        self.assertLess(len(audio)-info['amostras_audio'],1024)
        return info,imagens,pcm[0],video,audio[:info['amostras_audio']]

    def test_render_em_partes_na_borda_do_evento(self):
        for tipo,fps,n in [('duelo',30,21),('supernova',24,18)]:
            with self.subTest(tipo=tipo):
                todo=self._tomada(tipo,tipo,fps,n)
                corte=todo[0]['eventos_quadros'][0]
                # Deliberately request the second part first, starting with
                # the contact / flash. No state can be carried from part one.
                b=self._tomada(tipo,tipo+'-b',fps,n-corte,inicio_quadro=corte,
                               total_quadros=n,quadros_trecho=n-corte)
                a=self._tomada(tipo,tipo+'-a',fps,corte,total_quadros=n,quadros_trecho=corte)
                self.assertEqual(a[0]['eventos_quadros'],[])
                self.assertEqual(b[0]['eventos_quadros'],[0])
                self.assertEqual(b[0]['inicio_quadro'],corte)
                self.assertEqual(b[0]['total_quadros'],n)
                self.assertTrue(a[1]+b[1]==todo[1],'A imagem mudou ao repartir a cena')
                self.assertTrue(a[2]+b[2]==todo[2],'O som mudou ao repartir a cena')
                # Inter-frame prediction and AAC windows differ at a cut.
                # Check decoded similarity independently of the lossless test.
                erro=np.concatenate([a[3],b[3]])-todo[3]
                self.assertLess(float(np.sqrt(np.mean(erro**2))),4.)
                junto=np.concatenate([a[4],b[4]])
                for canal in range(2):
                    self.assertGreater(np.corrcoef(junto[:,canal],todo[4][:,canal])[0,1],.94)

    def test_ultimo_quadro_de_dois_minutos(self):
        info,*_=self._tomada('orbita','fim',24,1,inicio_quadro=2879,
                             total_quadros=2880,quadros_trecho=1)
        self.assertEqual(info['eventos_quadros'],[])
        self.assertEqual(info['amostras_audio'],2000)

    def test_busca_direta_sem_aquecimento(self):
        # Include a late hitstop in the full fight, particle tails in the
        # explosion and much longer camera paths than the encoding tests.
        for tipo in cenas.TIPOS:
            def motor():
                if tipo=='duelo':
                    return cenas._duelo(128,192,900,30,193)
                return cenas._espaco(tipo,128,192,2880,24,193)
            with self.subTest(tipo=tipo):
                quadro,eventos=motor()
                meio=eventos[3] if tipo=='duelo' else eventos[0] if eventos else 1800
                alvo=[meio-3,meio,meio+2,meio+7,899 if tipo=='duelo' else 2879]
                esperado={i:quadro(i).copy() for i in alvo}
                del quadro
                direto,_=motor()
                for i in reversed(alvo):
                    np.testing.assert_array_equal(direto(i),esperado[i])
                del direto

    def test_cauda_de_som_atravessa_varias_emendas(self):
        # Cover the source RNG, the stereo delay, non-integer seconds and
        # a later contact whose channel depends on previous events.
        for tipo in cenas.TIPOS:
            fps=30 if tipo=='duelo' else 24
            cortes=[0,13,14,26,55,63,91]
            pulsos=[8,41,60] if tipo=='duelo' else [13] if tipo in ('supernova','orbita') else []
            args=tipo,cortes[-1],fps,441,pulsos,lambda:False
            inteiro=cenas._som(*args)
            partes=np.concatenate([cenas._som(*args,inicio=a,fim=b)
                                  for a,b in zip(cortes,cortes[1:])])
            np.testing.assert_array_equal(partes,inteiro,err_msg=tipo)


if __name__=='__main__':
    unittest.main()
