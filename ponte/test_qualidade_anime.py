"""Synthetic private clips only. Run python -B -m unittest test_qualidade_anime."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/".deps"),str(HERE),str(HERE.parent)]
import filme as f
from qualidade_anime import auditar_anime


def cast(name,x,px=0,plano=1):
    return dict(plano=plano,nome=name,marcas=[
        dict(segundo=0.,caixa=[x/320,.3,.15,.4]),
        dict(segundo=23/24,caixa=[(x+px)/320,.3,.15,.4])])


def codes(result):
    return {r['codigo'] for p in result['planos'] for r in p['alertas']}


class Quality(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='Crossing-qa-')
        self.addCleanup(tmp.cleanup)
        root=patch.object(f,'HOME',Path(tmp.name).resolve())
        root.start()
        self.addCleanup(root.stop)
        self.file='midia/test.mp4'
        self.path=f.pasta('midia')/'test.mp4'
        rng=np.random.default_rng(14)
        self.bg=cv.GaussianBlur(rng.integers(0,255,(180,420,3),dtype=np.uint8),(3,3),.68)

    def clip(self,frames):
        stream=cv.VideoWriter(str(self.path),cv.VideoWriter_fourcc(*'mp4v'),24,(320,180))
        self.assertTrue(stream.isOpened())
        try:
            for frame in frames:
                stream.write(frame)
        finally:
            stream.release()

    def color(self,n):
        img=self.bg[:,:320].copy()
        img[54:126,30+n:78+n]=(34,62,235)
        img[54:126,235:283]=(235,65,15)
        return img

    def test_static_pause_and_gate(self):
        self.clip([self.bg[:,:320]]*24)
        result=auditar_anime(self.file)
        self.assertEqual(result['estado'],'bloqueado')
        self.assertIn('imobilidade',codes(result))
        self.assertFalse(result['liberar_final'])
        self.assertNotIn(str(self.path.parent),json.dumps(result,allow_nan=False))
        self.assertTrue(auditar_anime(self.file,pausas=[1])['liberar_final'])

    def test_cut_handling_and_timestamps(self):
        self.clip([self.bg[:,:320]]*10 + [255-self.bg[:,:320]]*24)
        result=auditar_anime(self.file,[10/24])
        self.assertEqual(result['planos'][1]['alertas'][0]['segundo'],.4167)
        self.assertEqual(result['planos'][0]['quadros'],10)
        self.assertEqual(result['planos'][1]['quadros'],24)
        self.assertEqual(result['planos'][0]['maior_exposicao_s'],.417)
        self.assertEqual(result['planos'][1]['maior_exposicao_s'],1.)

    def test_one_frame_without_evidence_is_not_certified(self):
        self.clip([self.bg[:,:320]]*2)
        result=auditar_anime(self.file,[1/24])
        self.assertEqual(result['estado'],'revisar')
        self.assertEqual(result['camera_inconclusiva'],[1,2])
        self.assertEqual(result['planos_sem_caixas'],[1,2])
        self.assertEqual(codes(result),{'plano_unitario'})
        json.dumps(result,allow_nan=False)

    def test_no_actor_evidence_never_clears_action(self):
        rng=np.random.default_rng(42)
        self.clip(rng.integers(0,255,(180,320,3),dtype=np.uint8) for i in range(24))
        report=auditar_anime(self.file)
        self.assertFalse(report['liberar_final'])
        self.assertIn('atuacao_nao_medida',codes(report))

    def test_pan_is_not_an_actor(self):
        self.clip(self.bg[:,i:i+320] for i in range(24))
        result=auditar_anime(self.file)
        self.assertIn('so_camera',codes(result))
        self.assertGreater(result['planos'][0]['camera_px'],3)

    def test_repeated_cycle_and_recycled_shot(self):
        def frame(i):
            img=self.bg[:,:320].copy()
            img[25:145,8+i*16:88+i*16]=248
            return img
        self.clip(frame(i) for i in list(range(12))*3)
        self.assertIn('ciclo',codes(auditar_anime(self.file)))
        result=auditar_anime(self.file,[.5,1.])
        self.assertIn('plano_repetido',codes(result))
        self.assertNotIn('ciclo',codes(result))

    def test_twos_and_irregular_holds(self):
        self.clip(self.bg[:,i:i+320] for i in (np.arange(24)//2)*4)
        self.assertNotIn('cadencia_irregular',codes(auditar_anime(self.file)))
        self.clip(self.bg[:,i:i+320] for i in [0,2,4,6]+[8]*8+[10,11,12]+[13]*7+[15,16])
        self.assertIn('cadencia_irregular',codes(auditar_anime(self.file)))

    def test_two_actors_and_swap(self):
        frames=[]
        for i in range(24):
            img=self.color(i)
            if i>=11:
                a,b=img[54:126,30+i:78+i], img[54:126,235:283]
                a[:],b[:]=b.copy(),a.copy()
            frames.append(img)
        self.clip(frames)
        result=auditar_anime(self.file,atores=[cast('A',30,23),cast('B',235)],exigir_atores=True)
        self.assertIn('possivel_troca',codes(result))
        self.assertFalse(result['liberar_final'])
        self.assertIn('sem_marcacao',codes(auditar_anime(self.file,exigir_atores=True)))
        self.assertNotIn('sem_marcacao',codes(result))

    def test_rigid_actor_and_missing_background_reaction(self):
        def frame(i):
            img=self.bg[:,:320].copy()
            img[54:126,30+i*7:78+i*7]=(12,15,240)
            return img
        self.clip(frame(i) for i in range(24))
        result=auditar_anime(self.file,atores=[cast('A',30,23*7)])
        self.assertIn('ator_rigido',codes(result))
        self.assertIn('fundo_imovel',codes(result))

    def test_occlusion_hides_colors(self):
        self.clip(self.color(i) for i in range(24))
        result=auditar_anime(self.file,atores=[cast('A',30),cast('B',31)])
        self.assertIn('ator_inconclusivo',codes(result))
        self.assertNotIn('possivel_troca',codes(result))

    def test_reference_continues_over_cut(self):
        frames=[self.color(0) for _ in range(48)]
        for img in frames[24:]:
            img[54:126,30:78]=(15,241,201)
        self.clip(frames)
        a=cast('N',30)
        b=cast('N',30,plano=2)
        for mark in b['marcas']:
            mark['segundo']+=1
        result=auditar_anime(self.file,cortes=[1],atores=[a,b],pausas=[1,2])
        self.assertEqual(codes(result),{'mudanca_paleta'})
        self.assertEqual(result['planos'][1]['alertas'][0]['segundo'],1.)
        self.assertEqual(result['planos'][1]['alertas'][0]['ator'],'N')

    def test_limb_check(self):
        self.clip(self.color(i) for i in range(24))
        actor=cast('A',30)
        for mark in actor['marcas']:
            mark['juntas']=[[.12,.35+i%3*.1] for i in range(18)]
        actor['marcas'][1]['juntas'][4]=[.12,.35]
        result=auditar_anime(self.file,atores=[actor])
        self.assertIn('proporcao',codes(result))

    def test_bad_requests_and_isolation(self):
        self.clip(self.color(i) for i in range(24))
        bad=cast('A',30)
        bad['marcas'][1]['segundo']=1.5
        for args in [dict(cortes=[0]),dict(cortes=[.5,.501]),dict(cortes=[1]),
                     dict(atores=[bad]),dict(pausas=[2]),dict(atores=[cast('A',30),cast('a',220)]),
                     dict(atores=[cast('A',30),cast('B',180),cast('C',230)]),
                     dict(atores=[cast('A',310)]),dict(exigir_atores=1)]:
            with self.subTest(args=args),self.assertRaises(ValueError):
                auditar_anime(self.file,**args)
        with self.assertRaises(ValueError):
            auditar_anime('../'+self.file)
        self.path.write_bytes(b'not a media file')
        with self.assertRaisesRegex(ValueError,'ANIME_MP4'):
            auditar_anime(self.file)
