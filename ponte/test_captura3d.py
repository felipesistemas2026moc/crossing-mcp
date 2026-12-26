"""Teste de triangulação com câmeras e posições conhecidas, sem pesos nem servidor."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import captura3d as c
import filme
import luta3d


def projecao(x):
    # Câmera em (x,1,5), olhando para -Z, distância focal 1000 px.
    return np.array([[1000,0,-640,3200-1000*x],[0,-1000,-360,2800],[0,0,-1,5]],float)


def esqueleto(x):
    p = dict(pelvis=[x,.94,0],chest=[x,1.32,0],neck=[x,1.46,0],head=[x,1.66,0],nose=[x,1.65,.09])
    for s,d in (('l',1),('r',-1)):
        for nome,largura,altura,z in [('shoulder',.2,1.46,0),('elbow',.34,1.23,0),
                ('wrist',.28,.99,.12),('hip',.12,.94,0),('knee',.12,.51,.08),
                ('ankle',.12,.08,0),('toe',.12,0,.17),('eye',.04,1.7,.08),('ear',.085,1.66,0)]:
            p[nome+'_'+s] = [x+d*largura,altura,z]
    return p


class TestCaptura3D(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='Crossing-triangulo-')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        troca = patch.object(filme,'HOME',self.home)
        troca.start()
        self.addCleanup(troca.stop)
        self.pasta = filme.pasta('midia')
        self.p = np.array([projecao(x) for x in (-.85,.85,.0)])
        self.q = [[esqueleto(-.5+.01*i),esqueleto(.5)] for i in range(12)]
        self.arqs = [f'midia/cam{i}.json' for i in range(3)]

    def fontes(self,ajuste=None):
        for j,p in enumerate(self.p):
            xyz = np.array([[[a[k]+[1] for k in c._COCO] for a in frame] for frame in self.q])
            xy = xyz@p.T
            xy[...,:2] /= xy[...,2,None]*[1280,720]
            xy[...,2] = .9
            if ajuste:
                ajuste(j,xy)
            doc = dict(versao=1,largura=1280,altura=720,fps=24,quadros=xy.tolist())
            (self.home/self.arqs[j]).write_text(json.dumps(doc),encoding='utf-8')

    def test_duas_vistas_reconstroem_metros_e_lados(self):
        self.fontes()
        r = c.triangular(self.arqs[:2],self.p[:2].tolist())
        self.assertEqual(len(r['quadros']),12)
        self.assertEqual(r['captura']['reprojecao_p95_px'],0.)
        for bruto,recuperado in zip(self.q,r['quadros']):
            for i in range(2):
                for k in ('wrist_l','ankle_r','pelvis','head','toe_l'):
                    np.testing.assert_allclose(recuperado[i][k],bruto[i][k],atol=1e-5)
        json.dumps(c.avaliar(r),allow_nan=False)

    def test_tres_vistas_consenso_e_ausencias(self):
        def ocultar(j,xy):
            if j==0:
                xy[3:6,0,7,1]+=.16
            if j<2:
                xy[7:9,0,10,:]=0
            xy[:,1,1,:]=0
        self.fontes(ocultar)
        r = c.triangular(self.arqs,self.p.tolist())
        self.assertGreaterEqual(r['captura']['observacoes_rejeitadas'],3)
        self.assertEqual(r['captura']['atores'][0]['pontos_preenchidos'],2)
        self.assertEqual(r['captura']['atores'][1]['pescocos_estimados'],12)
        np.testing.assert_allclose(r['quadros'][4][0]['wrist_l'],self.q[4][0]['wrist_l'])
        np.testing.assert_allclose(r['quadros'][8][0]['ankle_r'],self.q[8][0]['ankle_r'])
        with self.assertRaisesRegex(ValueError,'ankle_r'):
            c.triangular(self.arqs,self.p.tolist(),lacuna=1)

    def test_segmentos_individuais(self):
        self.q[6][0]['wrist_l'][1] -= .055
        self.fontes()
        r = c.triangular(self.arqs[:2],self.p[:2])
        self.assertGreater(r['captura']['atores'][0]['segmentos_ajustados'],0)
        self.assertEqual(r['captura']['atores'][1]['segmentos_ajustados'],0)

    def test_degeneracao_sincronia_cancelamento(self):
        self.fontes()
        with self.assertRaises(ValueError):
            c.triangular(self.arqs[:2],[self.p[0],-self.p[0]])
        with self.assertRaises(ValueError):
            c.triangular(self.arqs[:2],[self.p[0],projecao(-.85001)])
        with self.assertRaises(InterruptedError):
            c.triangular(self.arqs,self.p,cancel=lambda:True)
        alvo = self.home/self.arqs[2]
        doc = json.loads(alvo.read_bytes())
        doc['fps'] = 30
        alvo.write_text(json.dumps(doc),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Sincronize'):
            c.triangular(self.arqs,self.p)

    def test_metricas_por_ator(self):
        dados = dict(quadros=self.q,fps=24,eventos=[dict(segundo=i,ator=0) for i in (.1,.3)])
        a,b = c.avaliar(dados)['atores']
        self.assertGreater(a['pes']['l']['deslizamento_m'],.1)
        self.assertEqual(b['pes']['l']['deslizamento_m'],0)
        self.assertEqual(b['quadros_repetidos'],11)
        self.assertEqual(a['impactos_semelhantes'],1)
        self.assertEqual(a['quadros_sobreposicao_tronco'],0)
        dados['quadros'] = [[esqueleto(.1),esqueleto(.15)] for _ in self.q]
        self.assertEqual(c.avaliar(dados)['atores'][0]['quadros_sobreposicao_tronco'],12)

    def test_importacao(self):
        arq = self.pasta/'rig.json'
        arq.write_text(json.dumps(dict(quadros=self.q,fps=24)),encoding='utf-8')
        self.assertEqual(c.importar('midia/rig.json')['quadros'],self.q)
        with self.assertRaises(ValueError):
            c.importar('../rig.json')
        for errado in (float('inf'),'42',True,None):
            self.q[0][1]['knee_l'][0] = errado
            with self.assertRaises(ValueError):
                c.validar(dict(quadros=self.q,fps=24))
        del self.q[0][1]['knee_l']
        with self.assertRaises(ValueError):
            c.validar(dict(quadros=self.q,fps=24))

    def test_coreografia_nativa(self):
        dados = luta3d.criar(24)
        r = c.avaliar(dados)
        self.assertEqual(len(r['atores']),2)
        self.assertEqual(sum(a['impactos_analisados'] for a in r['atores']),len(dados['eventos']))
        json.dumps(r,allow_nan=False)


if __name__=='__main__':
    unittest.main(verbosity=2)
