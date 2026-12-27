"""Synthetic movement and camera measurements. No recordings, storage or network."""
import json
from pathlib import Path
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE)]
import cv2 as cv
import numpy as np

from articulacao2d import auditar
from direcao_movimento import planejar_movimento as plan, avaliar_movimento_2d as check
from roteiro2d import Plano


def shot(action='corrida', n=48, dx=5, **kwargs):
    return dict(quadros=n,atores=[dict(nome='A',acao=action,dx_m=dx,**kwargs)])


def pair():
    return dict(quadros=24,atores=[dict(nome='A',acao='ataque',x_m=0,dx_m=.5),
                                  dict(nome='B',acao='bloqueio',x_m=1.7)],
                contatos=[dict(ator='A',ancora='punho',outro='B',oposta='mao',quadro=12)])


def mark(i,xy,**kwargs):
    return dict(ator='A',quadro=i,ancoras=dict(sola=xy),apoio='sola',**kwargs)


class Planejamento(unittest.TestCase):
    def test_exposicao(self):
        r=plan([shot()],quantidade=48,incluir_poses=True)
        self.assertEqual(r,plan([shot()],quantidade=48,incluir_poses=True))
        self.assertEqual(sum(m['quadros'] for m in r['planos'][0]['marcas']),48)
        self.assertIsNone(r['proximo'])
        frames=r['quadros']
        self.assertEqual([f['quadro'] for f in frames],list(range(48)))
        self.assertEqual(frames[:24]+plan([shot()],inicio=24)['quadros'],frames)
        self.assertTrue(json.dumps(r,allow_nan=False))

    def test_corrida(self):
        r=plan([shot(dx=-6,passos=5)],quantidade=48)
        a=[f['atores']['A'] for f in r['quadros']]
        self.assertEqual((a[0]['x_m'],a[-1]['x_m']),(0,-6))
        self.assertEqual(a[0]['vx_m_s'],0)
        self.assertLess(a[10]['vx_m_s'],a[1]['vx_m_s'])
        self.assertGreater(a[-2]['vx_m_s'],a[26]['vx_m_s'])
        self.assertEqual(a[-1]['vx_m_s'],0)
        for x,y in zip(a,a[1:]):
            if 'apoio' in x and x['apoio']==y.get('apoio'):
                self.assertEqual(x['sola_x_m'],y['sola_x_m'])
        self.assertTrue({'sola_esq','sola_dir',None}<={p.get('apoio') for p in a})

    def test_balistico(self):
        for fps in (24,25,30,50,60):
            r=plan([shot('queda',n=fps,dx=4)],quantidade=60,fps=fps,gravidade=9.8)
            a=[f['atores']['A'] for f in r['quadros']]
            self.assertAlmostEqual((a[4]['vy_m_s']-a[0]['vy_m_s'])*fps/4,-9.8,places=2)
            self.assertGreater(a[3]['altura_m'],0)
            q=r['planos'][0]['sons'][0]['quadro']
            self.assertEqual(a[q]['fase'],'pouso')
            self.assertEqual(a[q]['altura_m'],0)
            self.assertLess(a[q+1]['vx_m_s'],a[q]['vx_m_s'])
            self.assertEqual(a[-1]['x_m'],4.)
            self.assertEqual(a[-1]['fase'],'recuperar')

    def test_continuidade(self):
        p=plan([shot(),shot('esquiva',dx=-1)],inicio=47,quantidade=2)
        self.assertEqual(p['planos'][0]['saida_m'],p['planos'][1]['entrada_m'])
        self.assertEqual([q['quadro'] for q in p['quadros']],[47,0])
        self.assertEqual([q['atores']['A']['x_m'] for q in p['quadros']],[5,5])
        with self.assertRaisesRegex(ValueError,'Corte'):
            plan([shot(),shot(x_m=30)])

    def test_contrato_real(self):
        r=plan([pair()],incluir_poses=True)
        p=r['planos'][0]
        self.assertEqual(r['quadros'][12]['celula'],r['quadros'][13]['celula'])
        self.assertNotEqual(r['quadros'][14]['celula'],r['quadros'][13]['celula'])
        self.assertEqual([q['quadro'] for q in r['quadros'] if q['impacto']],[12,13])
        self.assertEqual(p['sons'][0]['quadro'],12)
        for pose in p['poses']:
            pose['ancoras']={k+'.'+a:[.5,.5] for k,keys in p['ancoras'].items() for a in keys}
        plano=Plano(tipo='anime',duracao=p['duracao'],contatos=p['contatos']+p['apoios'],
                    camadas=[dict(papel='plano',nome='arte',imagem='midia/test.png',grade=[5,5],poses=p['poses'])])
        resultado=auditar(plano,{'arte':(1280*5,720*5)},(1280,720),24)
        self.assertGreater(len(resultado['contatos']),1)
        self.assertTrue(all(c['aprovado'] for c in resultado['contatos']))

    def test_rejeicoes(self):
        for p in (shot(dx=0),shot(passos=22),shot(n=660),shot('salto',passos=1),
                  pair()|dict(pausa=9),pair()|dict(atores=[dict(nome='B',acao='bloqueio')])):
            with self.assertRaises(ValueError):
                plan([p])
        with self.assertRaises(ValueError):
            plan([shot()],inicio=48)


class Medicoes(unittest.TestCase):
    def test_camera(self):
        samples=[]
        for q in range(4):
            xy=(640.+q*8,360.-q*12)
            angle,scale=q*8,1+q*.05
            m=cv.getRotationMatrix2D(xy,angle,scale)
            m[:,2]+=np.asarray([640,360])-xy
            cam=dict(centro=[xy[0]/1280,xy[1]/720],zoom=scale,giro=angle)
            samples.append(mark(q,(m@[400,520,1]).tolist(),camera=cam))
        r=check(samples)
        self.assertEqual(r['estado'],'dentro_das_tolerancias')
        self.assertEqual(r['medicoes']['apoio'],3)
        self.assertAlmostEqual(r['maximos']['apoio_px'],0)
        samples[-1]['ancoras']['sola']=(m@[418,520,1]).tolist()
        r=check(samples)
        self.assertEqual(r['alertas'][0]['quadro'],3)
        self.assertAlmostEqual(r['maximos']['apoio_px'],18)

    def test_acumulo_e_corte(self):
        r=check([mark(i,[i*2,490]) for i in range(4)])
        self.assertEqual(r['alertas'][0]['apoio_px'],6)
        r=check([mark(0,[80,490]),mark(1,[80,490]),mark(2,[700,490],camera=dict(corte=True)),mark(3,[700,490])])
        self.assertEqual(r['maximos']['apoio_px'],0)
        self.assertEqual(r['medicoes']['apoio'],2)

    def test_sem_evidencia(self):
        a=mark(0,[200,300])
        self.assertEqual(check([a])['estado'],'inconclusivo')
        self.assertEqual(check([a,a|dict(quadro=4)])['estado'],'inconclusivo')
        with self.assertRaises(ValueError):
            check([a,a])
        with self.assertRaises(ValueError):
            check([mark(1,[float('nan'),100])])

    def test_colisao(self):
        a=dict(ator='A',quadro=12,ancoras={'punho':[450,330]})
        b=dict(ator='B',quadro=12,ancoras={'mao':[480,330]})
        hits=pair()['contatos']
        self.assertEqual(check([a],hits)['estado'],'inconclusivo')
        r=check([a,b],hits)
        self.assertEqual(r['estado'],'revisar')
        self.assertEqual(r['maximos']['contato_px'],30.)
        self.assertEqual(check([a,b],hits,tolerancia_px=30)['estado'],'dentro_das_tolerancias')

    def test_proporcao_por_pessoa(self):
        seq=[dict(ator=ator,quadro=i,ancoras=dict(ombro=[100,220],cotovelo=[100,220+v]))
             for ator,values in [('A',[100,100,160]),('B',[65,65,65])] for i,v in enumerate(values)]
        r=check(seq)
        self.assertEqual(r['total_alertas'],1)
        self.assertEqual(r['alertas'][0]['ator'],'A')
        self.assertEqual(r['alertas'][0]['variacao_relativa'],.6)


if __name__=='__main__':
    unittest.main()
