"""Shot scheduling, resume, timing and media tests. No production library or weights."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

import json
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave
import numpy as np
import cv2
import autonomia as a
import filme
import midia
import tomadas

READY=dict(wan=True,wan_foto=True,cast_cpu=True,pranchas=True,imagem=False,gpu=[])

class Plano(unittest.TestCase):
    def test_perfis_e_relogio(self):
        for s,k,limit in [('luta intensa','combate',3),('running','corrida',4),('raio violeta','poder',5),
                          ('conversa','dialogo',5),('estrela','paisagem',7),('ondas','geral',5)]:
            for n in range(1,121):
                rs=a.planejar(s,False,0,n,recursos=READY)['tomadas']
                self.assertEqual(sum(x['segundos'] for x in rs),n)
                self.assertEqual(set(x['perfil'] for x in rs),{k})
                self.assertLessEqual(max(x['segundos'] for x in rs),limit)
                self.assertTrue(all(y['inicio']==x['inicio']+x['segundos'] for x,y in zip(rs,rs[1:])))
        self.assertEqual(tomadas.PERFIS['dialogo'],(4,7))

    def test_acoes_cortes(self):
        for sep in (' → ', ' -> ', ', em seguida ', ', then '):
            p=a.planejar('luta'+sep+'esquiva | paisagem',False,0,12,recursos=READY)
            self.assertEqual(p['acoes'],['luta','esquiva','paisagem'])
            ts=p['tomadas']
            self.assertEqual(sum(x['ligacao']=='corte' for x in ts),1)
            self.assertGreater(sum(x['segundos'] for x in ts if x['cena']==3),
                               sum(x['segundos'] for x in ts if x['cena']==1))
            self.assertEqual(next(x['ligacao'] for x in ts if x['cena']==2),'continua')
        for s,n in [('luta||salto',4),('x → y → z',1),('x',121),('a → ',5)]:
            with self.assertRaises(ValueError):a.planejar(s,False,0,n,recursos=READY)

    def test_cortes_guia(self):
        p=a.planejar('refaça a luta',True,2,9,recursos=READY)
        t=tomadas.programar(p,9,[dict(inicio=3.,quadros=76),dict(inicio=7.75,quadros=68)])
        self.assertEqual([s.ligacao for s in t],['inicio','continua','corte','continua'])
        self.assertEqual(t[2].origem,7.75)
        self.assertTrue(all(s.inferencia%4==1 and s.inferencia<=s.n for s in t))
        with self.assertRaisesRegex(ValueError,'curta demais'):
            tomadas.programar(p,9,[dict(inicio=0.,quadros=3),dict(inicio=.1875,quadros=141)])

    def test_tempo_nativo(self):
        for n in (9,19,30):
            plan=a.planejar('duelo entre Hana e Vesper | estrela',False,0,n,recursos=READY)
            rs=tomadas.programar(plan,n)
            for num,fps in [(1,30),(2,24)]:
                j=[s.janela(fps) for s in rs if s.cena==num]
                self.assertEqual(sum(v['quadros_trecho'] for v in j),j[0]['total_quadros'])

class Filme(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='crossing-tomadas-')
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        for p in (patch.object(filme,'HOME',self.root),patch.object(midia,'HOME',self.root),
                  patch.dict(a.RATIOS,{'16:9':(256,144)}),
                  patch.object(a,'capacidades',return_value=READY),
                  patch.dict(os.environ,TRAVESSIA_CACHE_MIB='16',CROSSING_TOMADAS_MIB='16')):
            p.start()
            self.addCleanup(p.stop)
        self.op=dict(prompt='Supernova',segundos=8,formato='16:9',semente=159)
    def render(self,**opts):
        return a.produzir({**self.op,**opts},lambda *args:None,lambda:False)
    def pcm(self,d):
        return np.frombuffer(subprocess.check_output(midia.BASE+midia.entrada(self.root/d['fonte'])+
                    ['-vn','-ac','1','-ar','48000','-f','s16le','pipe:1']),'<i2')
    def test_real_continuo(self):
        x=self.render()
        self.assertEqual(x['video_final']['quadros'],192)
        self.assertEqual(x['planos'][1]['ligacao'],'continua')
        self.assertEqual(x['planos'][1]['emenda'],'medido')
        pcm=self.pcm(x).astype(float)
        self.assertGreater(pcm[191600:192400].std(),10)
        self.assertLess(abs(len(pcm)-384000),1024)
        y=self.render(refazer=[2])
        self.assertEqual([r['reutilizada'] for r in y['planos']],[True,False])
        self.assertEqual(y['sha256'],x['sha256'])
        self.assertEqual(self.render()['reutilizadas'],2)
    def test_faixa_unica(self):
        path=filme.pasta('midia')/'som.wav'
        with wave.open(str(path),'wb') as arq:
            arq.setparams((1,2,48000,0,'NONE',''))
            arq.writeframes(np.rint(np.sin(np.arange(2*48000)*.03)*10000).astype('<i2').tobytes())
        with self.assertRaisesRegex(a.Pedido,'mais curta'):
            a.produzir_autonomo('estrela',segundos=3,audio_continuo='midia/som.wav',validar_apenas=True)
        with self.assertRaises(a.Pedido):
            a.produzir_autonomo('estrela',segundos=2,refazer=[2],validar_apenas=True)
        z=self.render(prompt='estrela | supernova',segundos=2,audio_continuo='midia/som.wav',reutilizar=False)
        self.assertEqual(z['planos'][1]['ligacao'],'corte')
        self.assertEqual(z['video_final']['quadros'],48)
        self.assertGreater(self.pcm(z)[47400:48600].astype(float).std(),3800)
        self.assertFalse((self.root/'.cache-tomadas').exists())

    def test_retomada_e_ancora(self):
        refs=[]
        def simular(text,ref,folder,seconds,w,h,q,seed,cb,cancel):
            refs.append(ref is not None)
            if len(refs)==2:raise InterruptedError()
            dst=folder/'mock.mp4'
            writer=cv2.VideoWriter(str(dst),cv2.VideoWriter_fourcc(*'mp4v'),16,(w,h))
            for i in range(int(seconds*16+1)):
                img=np.zeros((h,w,3),np.uint8)
                cv2.rectangle(img,(i*2,20),(i*2+40,90),(190,240,170),-1)
                writer.write(img)
            writer.release()
            return dst
        with patch.object(a,'_wan',side_effect=simular):
            opts=dict(prompt='duel → dodge | Forest',segundos=4)
            with self.assertRaises(InterruptedError):self.render(**opts)
            self.assertFalse((self.root/'gerados').exists())
            y=self.render(**opts)
            self.assertEqual(refs,[False,True,True,False])
            self.assertEqual(y['reutilizadas'],1)
            self.assertEqual(y['video_final']['quadros'],96)
            self.assertEqual(y['planos'][2]['ligacao'],'corte')
            json.dumps(y,allow_nan=False)

if __name__=='__main__':unittest.main()
