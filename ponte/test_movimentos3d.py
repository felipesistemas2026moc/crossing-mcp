"""Regression checks for travel, paired action and editable motion matching."""
from copy import deepcopy
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import captura3d as cap
import luta3d as luta
import movimentos3d as match


def gesto(acao,t=1.2,ator=0,resposta='contato',**options):
    return dict(segundo=t,acao=acao,ator=ator,resposta=resposta,**options)


class Movimento(unittest.TestCase):
    def test_novas_acoes(self):
        dados=luta.criar(24,[gesto(a,(j+1)*1.3,j%2) for j,a in enumerate(luta.TODAS_ACOES)])
        validado=cap.validar(dados)
        for e in validado['eventos']:
            self.assertEqual(e['contato'], e['acao'] not in luta.DESLOCAMENTOS, e['acao'])
        for f in validado['quadros']:
            for p in f:
                self.assertGreaterEqual(min(v[1] for v in p.values()),0.)
                for s in ('_l','_r'):
                    for a,b,d in (('hip','knee',luta.COXA),('knee','ankle',luta.CANELA),
                                  ('shoulder','elbow',luta.BRACO),('elbow','wrist',luta.ANTEBRACO),
                                  ('ankle','toe',luta.PE)):
                        self.assertAlmostEqual(math.dist(p[a+s],p[b+s]),d)

    def test_salto_e_galho(self):
        g=[gesto('salto',x=-4,z=0,altura=1.5,rumo=0),gesto('mortal',3,x=0,z=1,altura=0,rumo=90)]
        d=luta.criar(60,g)
        self.assertEqual(luta.criar(30,g)['quadros'],d['quadros'][::2])
        for p in d['quadros'][108]:
            self.assertAlmostEqual(min(p['ankle_l'][1],p['ankle_r'][1]),1.588,places=4)
            self.assertTrue(-5<p['pelvis'][0]<-3)
        p=d['quadros'][180][0]
        self.assertLess(p['head'][1],p['pelvis'][1])
        for p in d['quadros'][-1]:
            self.assertAlmostEqual(min(p['ankle_l'][1],p['ankle_r'][1]),.088,places=4)
        y=[f[0]['pelvis'][1] for f in d['quadros'][71:74]]
        self.assertAlmostEqual((y[0]-2*y[1]+y[2])*3600,-luta.G,places=5)

    def test_agilidade(self):
        for a in ('corrida','mortal','estrela'):
            d=luta.criar(60,[gesto(a,1.4,x=1.5,z=2.2,rumo=28)])
            self.assertFalse(d['eventos'][0]['contato'])
            for p in cap.avaliar(d)['atores']:
                self.assertLessEqual(max(v['maior_deslizamento_s'] for v in p['pes'].values()),.18)
            self.assertGreater(cap.avaliar(d)['atores'][0]['maior_voo_s'],0)
            self.assertGreater(math.dist(d['quadros'][0][0]['pelvis'],d['quadros'][-1][0]['pelvis']),2.5)

    def test_esquivas(self):
        posicoes=[]
        for defesa in luta.EVASIVAS:
            dados=luta.criar(30,[gesto('direto',resposta=defesa)])
            self.assertFalse(dados['eventos'][0]['contato'])
            posicoes.append(dados['quadros'][36][1]['head'])
        for i,p in enumerate(posicoes):
            for q in posicoes[:i]:
                self.assertGreater(math.dist(p,q),.12)

    def test_arremesso_e_recuperacao(self):
        d=luta.criar(30,[gesto('arremesso',resposta='queda')])
        self.assertTrue(d['eventos'][0]['contato'])
        self.assertTrue(any(q[1]['head'][1]<q[1]['pelvis'][1] for q in d['quadros']))
        self.assertGreater(d['quadros'][-1][1]['head'][1],1.35)
        self.assertTrue(all(q[0]['head'][1]>q[0]['pelvis'][1] for q in d['quadros']))

    def test_limites(self):
        for k,v in (('x',31),('z',-31),('x',True),('rumo',float('nan')),('altura',float('inf'))):
            with self.assertRaises(ValueError):luta.criar(24,[gesto('salto',**{k:v})])
        with self.assertRaises(ValueError):luta.criar(30,[gesto('jab',altura=1.)])


class Combinar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a=luta.criar(30,[gesto('gancho')])

    def test_alinhamento_automatico(self):
        b=deepcopy(self.a)
        def girar(v):return [-v[2]+3,v[1],v[0]-5]
        for frame in b['quadros']:
            for p in frame:
                for k,v in p.items():p[k]=girar(v)
        for e in b['eventos']:e['ponto']=girar(e['ponto'])
        with patch.object(cap,'importar',side_effect=[self.a,b]):
            d=match.combinar(['a','b'],.2,0.)
        self.assertEqual(len(d['quadros']),114)
        self.assertEqual(len(d['eventos']),2)
        emenda=d['captura']['emendas'][0]
        self.assertAlmostEqual(d['eventos'][1]['segundo'],self.a['eventos'][0]['segundo']+1.8)
        self.assertLess(abs(emenda['giro_graus']+90),25)
        self.assertLess(math.dist(d['eventos'][1]['ponto'],d['quadros'][89][0]['wrist_l']),.3)
        self.assertLess(max(math.dist(a[0]['pelvis'],b[0]['pelvis'])
                            for a,b in zip(d['quadros'],d['quadros'][1:])),.19)
        for frame in d['quadros']:
            for actor in frame:
                self.assertAlmostEqual(math.dist(actor['elbow_r'],actor['shoulder_r']),luta.BRACO)

    def test_rejeitar_incompativeis(self):
        for b in (dict(self.a,fps=50),dict(self.a,quadros=[q[:1] for q in self.a['quadros']]),
                  dict(self.a,quadros=self.a['quadros'][:3])):
            with patch.object(cap,'importar',side_effect=[self.a,b]):
                with self.assertRaises(ValueError):match.combinar(['a','b'])
        for args in ((['a'],),(['a','b'],2),(['a','b'],.2,float('nan'))):
            with self.assertRaises(ValueError):match.combinar(*args)

    def test_busca(self):
        # The two source files overlap by ten frames. Find and align the
        # shared motion instead of unconditionally snapping their endpoints.
        a=dict(self.a,quadros=self.a['quadros'][:40],eventos=[])
        b=dict(self.a,quadros=self.a['quadros'][30:],eventos=[])
        with patch.object(cap,'importar',side_effect=[a,b]):
            d=match.combinar(['a','b'],.20,.33)
        self.assertEqual(len(d['quadros']),len(self.a['quadros']))
        for p,q in zip(self.a['quadros'],d['quadros']):
            self.assertLess(math.dist(p[0]['wrist_r'],q[0]['wrist_r']),.005)


if __name__=='__main__':
    unittest.main()
