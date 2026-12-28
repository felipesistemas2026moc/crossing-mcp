"""Offline smoke for the same entry point offered to all MCP clients."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

import unittest
from unittest.mock import patch
import json
import numpy as np
import autonomia as a
import producao_dirigida as p
import test_diretor_auto as fixtures

class Producao(unittest.TestCase):
    def setUp(self):
        self.mock=fixtures.Direcao()
        self.mock.setUp()
        self.addCleanup(self.mock.doCleanups)
        self.mock.replace(p.midia,'HOME',p.f.HOME)
        small=patch.dict(a.RATIOS,{'16:9':(320,180)})
        small.start()
        self.addCleanup(small.stop)

    def test_neural_selects_installed_specialist(self):
        prompt='Lia vs Vento na floresta, troca de golpes'
        for engine,avail,want in [('anime-neural',{'animegen':True,'anisora':True},'animegen'),
                                 ('auto',{'anisora':True,'fastwan':True},'anisora'),
                                 ('anisora',{'animegen':True,'anisora':True},'anisora'),
                                 ('animegen',{'animegen':True},'animegen')]:
            with patch.object(a,'capacidades',return_value=avail):
                text=('Anime neural: ' if engine=='auto' else '')+prompt
                plan=a.produzir_autonomo(text,segundos=1,motor=engine,validar_apenas=True)['plano']
                self.assertEqual(plan['gerador'],want)
                self.assertTrue(all(t['motor']==want for t in plan['tomadas']))
                self.assertNotIn('_direcao',plan)
        with patch.object(a,'capacidades',return_value={'anisora':True}):
            with self.assertRaisesRegex(a.Pedido,'gerador escolhido'):
                a.produzir(dict(prompt=prompt,formato='16:9',motor='anime-neural',gerador='animegen',segundos=1),
                           lambda *args:None,lambda:False)

    def test_background_motion_does_not_clear_a_frozen_actor(self):
        import anime_neural as an
        import cv2 as cv
        import tempfile
        from pathlib import Path
        left=np.zeros((64,128),bool)
        left[10:50,8:32]=True
        right=np.fliplr(left)
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'cast.avi'
            v=cv.VideoWriter(str(path),cv.VideoWriter_fourcc(*'MJPG'),16,(128,64))
            self.assertTrue(v.isOpened())
            try:
                for i in range(17):
                    frame=np.zeros((64,128,3),np.uint8)
                    frame[left]=130
                    frame[right]=200
                    if i>2:
                        frame[10:54,48:80]=255
                        frame[10:50,96:108]=20
                    v.write(frame)
            finally:v.release()
            a=an._atividade(path,{'A':left,'B':right},lambda:False)
            self.assertEqual(a['pouca_acao'],['A'])
            self.assertGreater(a['mudanca_externa_pct'],10)
            self.assertGreater(a['mudanca_ator_pct']['B'],35)
            with self.assertRaises(InterruptedError):
                an._atividade(path,{'A':left},lambda:True)

    def test_neural_does_not_replay(self):
        with patch.object(a,'capacidades',return_value={'fastwan':True}), \
             patch('sequencias_revisadas.aplicar',side_effect=AssertionError), \
             patch('exemplo_direcao.aplicar',side_effect=AssertionError):
            for m,txt in [('auto','Anime neural: '),('anime-neural','')]:
                req=a.produzir_autonomo(txt+'Lia vs Vento na floresta',segundos=3,motor=m,validar_apenas=True)
                plan=req['plano']
                self.assertEqual(plan['motor'],'anime-neural')
                self.assertNotIn('_direcao',plan)
                self.assertEqual(sum(t['quadros'] for t in plan['tomadas']),72)
                self.assertTrue(all(t['motor']=='fastwan' and t['quadros_rede']%4==1 for t in plan['tomadas']))
                json.dumps(req,allow_nan=False)
            with self.assertRaisesRegex(ValueError,'DIRECAO_ELENCO'):
                a.produzir_autonomo('Anime neural: Lia vs Desconhecido',segundos=1,validar_apenas=True)

    def test_neural_pipeline(self):
        import cv2
        import math
        def synth(text,ref,folder,seconds,w,h,q,seed,cb,cancel,*,fast):
            self.assertTrue(fast)
            self.assertTrue(ref.is_file())
            movie=folder/'fake.avi'
            v=cv2.VideoWriter(str(movie),cv2.VideoWriter_fourcc(*'MJPG'),16,(160,90))
            try:
                for j in range(4*math.ceil(seconds*4)+1):
                    img=np.zeros((90,160,3),'uint8')
                    cv2.rectangle(img,(j*6,15),(j*6+32,70),(166,255,220),-1)
                    v.write(img)
            finally:v.release()
            path=folder/'sample.mp4'
            a._ff(['-i',movie,'-an','-c:v','libx264','-pix_fmt','yuv420p',path],cancel)
            return path
        op=dict(prompt='Anime neural: Lia vs Vento na floresta',segundos=1,formato='16:9',reutilizar=False)
        with patch.object(a,'capacidades',return_value={'fastwan':True}),patch.object(a,'_wan',side_effect=synth) as draw:
            result=a.produzir(op,lambda *args:None,lambda:False)
            self.assertEqual(draw.call_count,len(result['planos']))
            self.assertGreaterEqual(draw.call_count,1)
            self.assertEqual(result['motor'],'anime-neural')
            self.assertFalse(result['liberar_final'])
            self.assertEqual(result['video_final']['quadros'],24)
            self.assertEqual(sum(t['quadros'] for t in result['planos']),24)
            for shot in result['planos']:
                self.assertEqual(shot['analise']['quadros'],shot['quadros_rede'])
                self.assertTrue(shot['quadro_local']<=shot['quadro_ancora']<shot['quadro_local']+shot['quadros'])

    def test_conceitos(self):
        for motor,text in [
            ('estrela','Mostre uma estrela com granulação e proeminências'),
            ('supernova','Please create a cinematic supernova explosion with a shock wave!'),
            ('buraco_negro','Buraco negro com disco de acreção, jatos polares e câmera orbital lenta'),
            ('buraco_negro','Black hole with rotating accretion disk and jets'),
            ('orbita','Um planeta girando com satélite em órbita e sinal viajando'),
            ('voo_luz','Viagem na velocidade da luz'),
            ('wan','Supernova no interior de uma nave'),('wan','A estrela é uma nave azul')]:
            self.assertEqual(a.planejar(text,False,0,5,recursos={'wan':True})['motor'],motor)

    def test_scope(self):
        with self.assertRaisesRegex(a.Pedido,'DIRECAO_'):
            a.produzir_autonomo('Lia vs Maria na floresta',validar_apenas=True)
        with self.assertRaises(a.Pedido):
            a.produzir_autonomo('Lia vs Vento',motor='wan',coreografia='aereo',validar_apenas=True)
        old=a.produzir_autonomo(fixtures.BRIEF,15,validar_apenas=True)['plano']
        self.assertNotIn('_direcao',old)
        self.assertEqual(old['motor'],'anime')
        self.assertTrue(old['assinatura'])
        json.dumps(old,allow_nan=False)
        with self.assertRaisesRegex(a.Pedido,'acervo'):
            a.produzir(dict(prompt=fixtures.BRIEF,formato='16:9',segundos=15,assinatura='stale'),print,lambda:False)

    def test_lru(self):
        c=p.Camadas(7)
        def pixels():return np.zeros((2,3),'uint8')
        a=c.obter(1,pixels)
        self.assertIs(c.obter(1,pixels),a)
        self.assertFalse(a.flags.writeable)
        c.obter(2,pixels)
        self.assertIsNot(c.obter(1,pixels),a)
        self.assertEqual(c.total,6)

    def test_retomar(self):
        op=dict(prompt='Lia vs Vento na floresta',segundos=3,qualidade='previa',formato='16:9')
        def gerar(**kw):
            out=a.produzir(dict(op,**kw),lambda *args:None,lambda:False)
            json.dumps(out,allow_nan=False)
            self.assertEqual(out['video_final']['quadros'],72)
            self.assertIn('geometria',out['avaliacao'][0])
            return out
        primeiro=gerar()
        self.assertGreater(len(primeiro['planos']),1)
        self.assertEqual(primeiro['reutilizadas'],0)
        segundo=gerar(refazer=[2])
        self.assertTrue(segundo['planos'][0]['reutilizada'])
        self.assertFalse(segundo['planos'][1]['reutilizada'])
        self.assertEqual(primeiro['assinatura'],segundo['assinatura'])
        self.assertEqual(primeiro['sha256'],segundo['sha256'])
        with self.assertRaises(InterruptedError):
            a.produzir(op,lambda *args:None,lambda:True)


if __name__ == '__main__':
    unittest.main()
