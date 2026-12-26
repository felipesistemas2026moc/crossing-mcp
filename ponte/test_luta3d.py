"""Propriedades da coreografia em coordenadas físicas, sem renderizador."""
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import luta3d as l


class Luta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cena = l.criar(120)
        cls.frames = cls.cena['quadros']

    def test_cadencia(self):
        ref = l.criar()
        self.assertEqual(len(ref['quadros']),180)
        self.assertEqual(self.frames[::4],ref['quadros'])
        self.assertEqual(ref['eventos'],self.cena['eventos'])
        json.dumps(ref,allow_nan=False)

    def test_proporcoes(self):
        for frame in self.frames:
            self.assertEqual(len(frame),2)
            for p in frame:
                self.assertAlmostEqual(math.dist(p['pelvis'],p['chest']),.427)
                self.assertAlmostEqual(math.dist(p['head'],p['neck']),.151)
                self.assertGreater(min(v[1] for v in p.values()),0.)
                for lado in ('_l','_r'):
                    for a,b,dist in (('hip','knee',l.COXA),('knee','ankle',l.CANELA),
                                     ('shoulder','elbow',l.BRACO),('elbow','wrist',l.ANTEBRACO),
                                     ('ankle','toe',l.PE)):
                        self.assertAlmostEqual(math.dist(p[a+lado],p[b+lado]),dist)

    def test_apoios_e_salto(self):
        for i,frame in enumerate(self.frames):
            for j,p in enumerate(frame):
                if j==1 and 4.07<=i/120<=4.65:
                    continue
                self.assertAlmostEqual(min(p['ankle_l'][1],p['ankle_r'][1]),.088,places=4)
        for i in range(520,548):
            y = [self.frames[i+k][1]['pelvis'][1] for k in (-1,0,1)]
            self.assertAlmostEqual((y[0]-2*y[1]+y[2])*120**2,-l.G,places=5)
        inicio = [p['pelvis'] for p in self.frames[0]]
        self.assertGreater(math.dist(*inicio),2.2)
        self.assertGreater(math.dist(inicio[0],self.frames[256][0]['pelvis']),.5)
        centros = [tuple((x+y)*.5 for x,y in zip(a['pelvis'],b['pelvis'])) for a,b in self.frames]
        self.assertGreater(max(z for x,y,z in centros)-min(z for x,y,z in centros),.45)

    def test_colisoes(self):
        for a in l.ACOES:
            for r in l.RESPOSTAS:
                m = l._planejar([dict(ator=1,acao=a,resposta=r,segundo=.87)])[0]
                e = l._colisao(m)
                self.assertEqual(e['contato'],r!='esquiva',msg=(a,r))
                if e['contato']:
                    self.assertGreater(e['impulso'],0)
                    self.assertLess(abs(l._resolver(m,m.impacto)[1]),.0001)
                else:
                    self.assertEqual(e['impulso'],0)

    def test_apoio_sem_arrasto_e_sem_cruzar_as_pernas(self):
        deslocamento = 0.
        for a,b in zip(self.frames,self.frames[1:]):
            for p,q in zip(a,b):
                self.assertGreater(math.dist(p['knee_l'],p['knee_r']),.14)
                self.assertGreater(math.dist(p['ankle_l'],p['ankle_r']),.15)
                for lado in ('_l','_r'):
                    x,y = p['ankle'+lado],q['ankle'+lado]
                    if max(x[1],y[1])<=.089:
                        deslocamento += math.dist(x[::2],y[::2])
                    self.assertGreaterEqual(p['toe'+lado][1],.04169)
        self.assertLess(deslocamento,.003)

    def test_continuidade_das_articulacoes(self):
        # Limites de regressão da tomada padrão, com derivadas discretas
        # a 120 Hz. Inclui as inversões de fase e o contato dos golpes.
        velocidade = aceleracao = 0.
        for anterior,atual,proximo in zip(self.frames,self.frames[1:],self.frames[2:]):
            for a,b,c in zip(anterior,atual,proximo):
                for nome,p in b.items():
                    velocidade = max(velocidade,120*math.dist(a[nome],p))
                    media = l._mix(a[nome],c[nome],.5)
                    aceleracao = max(aceleracao,2*120**2*math.dist(p,media))
        self.assertLess(velocidade,18.)
        self.assertLess(aceleracao,530.)

    def test_guardas_e_contatos_projetados(self):
        # Volumes de referência em metros. O centro da mão fica além do
        # pulso, na direção do antebraço, como no boneco de visualização.
        for dupla in self.frames:
            for p,r in (dupla,dupla[::-1]):
                for lado in ('_l','_r'):
                    mao = p['wrist'+lado]
                    centro = l._mais(mao,l._dif(mao,p['elbow'+lado]),.052/l.ANTEBRACO)
                    self.assertGreater(math.dist(centro,r['head']),.171)
                    for suf in ('_l','_r'):
                        self.assertGreater(math.dist(centro,r['wrist'+suf]),.12)
        for e in self.cena['eventos']:
            if e['contato']:
                dupla = self.frames[round(e['segundo']*120)]
                p,r = dupla[e['ator']],dupla[1-e['ator']]
                distancia = math.dist(p[e['membro']],r[e['alvo']])
                limite = .127 if e['alvo']=='head' else .086
                limite += .101 if e['membro']=='ankle_r' else .104
                self.assertAlmostEqual(distancia,limite,delta=.018)

    def test_passadas_rapidas_e_joelhadas(self):
        for acao in ('jab','joelhada'):
            seq = [dict(segundo=.8+n*.55,acao=acao,ator=n%2,resposta=r,intensidade=1.25)
                   for n,r in enumerate(l.RESPOSTAS)]
            dados = l.criar(120,seq)
            self.assertEqual([e['contato'] for e in dados['eventos']],[True,True,False])
            for a,b in zip(dados['quadros'],dados['quadros'][1:]):
                for p,q in zip(a,b):
                    self.assertAlmostEqual(min(p['ankle_l'][1],p['ankle_r'][1]),.088,places=4)
                    for pe in ('ankle_l','ankle_r'):
                        self.assertLess(math.dist(p[pe],q[pe]),.10)

    def test_validacao(self):
        g = dict(ator=0,acao='jab',segundo=1.)
        for caso in ([],[g,g],[dict(g,ator=2)],[dict(g,acao='invalido')],
                     [dict(g,intensidade=float('nan'))],[dict(g,segundo=.4)],
                     [g,dict(g,acao='voadora',segundo=1.61)]):
            with self.assertRaises(ValueError):
                l.criar(golpes=caso)


if __name__=='__main__':
    unittest.main(verbosity=2)
