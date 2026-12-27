"""Offline regression tests for the exposure sheet and emitter contract."""
import sys
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path[:0] = [str(_here / '.deps'), str(_here), str(_here.parent)]

import unittest
from types import SimpleNamespace
import numpy as np
import gestos_anime as g
import sequencia_anime as s
from roteiro2d import Plano, Efeito
from planos2d import efeitos_tela

class Direcao(unittest.TestCase):
    def test_orcamento(self):
        for n in range(360,481):
            slots=list(s.tempos(n))
            self.assertEqual(sum(x for _,x in slots),n)
            self.assertTrue(all(15<=x<=168 for _,x in slots))
            self.assertTrue(all(a+b==c for (a,b),(c,_) in zip(slots,slots[1:])))
    def test_intencao(self):
        self.assertTrue(s.solicitado('passos sobre a agua e clone'))
        self.assertFalse(s.solicitado('combate na agua com poderes'))
        self.assertTrue(g.pedido('close das maos de um ator'))
        self.assertFalse(g.pedido('close do rosto'))
    def test_intervalos(self):
        group=[('dedos',[1,2,3],[4,2,1]),('lançar',[4,5],[1,3])]
        for n in range(5,121):
            seq=list(g.exposicao(group,n))
            self.assertEqual([i for _,i in seq],[1,2,3,4,5])
            self.assertEqual(len({k for k,_ in seq}),5)
            self.assertEqual(seq[0][0],0)
            self.assertLess(seq[-1][0],n)
        with self.assertRaises(ValueError):list(g.exposicao(group,4))
    def test_papel(self):
        r=dict(categoria='plano',etiquetas=['ator:Um','inserto:gesto','gesto:fogo'])
        self.assertEqual(g.candidatos([r],'Outro','fogo'),[])
        self.assertEqual(g.candidatos([r],'Um','fogo'),[r])
        self.assertEqual(g.candidatos([r],'Um','gelo'),[])
        self.assertEqual(g.candidatos([dict(r,categoria='ator')],'Um','fogo'),[])
    def hand(self,phase):
        actor=SimpleNamespace(name='Um')
        sheet=SimpleNamespace(cells=range(6),hand={i:(.46,.5) for i in range(1,7)},grade=(3,2),
                              src='midia/mao.png',sha='0'*64)
        return Plano.model_validate(s.palma(actor,sheet,dict(imagem='midia/rio.png'),{'rio'},16/9,0,36,42,phase))
    def test_palma_vazia(self):
        shot=self.hand('abrir')
        self.assertLess(next(p.segundo for p in shot.camadas[0].poses if p.celula==3),shot.efeitos[0].inicio)
        self.assertTrue(all('frente_dedo' in p.ancoras for p in shot.camadas[0].poses))
        self.assertEqual(shot.efeitos[0].ancora,'contato')
    def test_soltura(self):
        shot=self.hand('soltar')
        key=next(p for p in shot.camadas[0].poses if p.celula==6)
        self.assertLess(key.segundo,.46*shot.duracao)
        self.assertGreater(key.centro[0],shot.camadas[0].poses[0].centro[0]+.15)
        self.assertEqual(shot.efeitos[0].tipo,'projecao')
    def test_luz_sustentada(self):
        base=np.full((112,192,3),60,np.uint8)
        e=Efeito(tipo='condensacao',inicio=.2,fim=1,raio=.17)
        self.assertTrue(np.array_equal(base,efeitos_tela(base,[e],.14,42)))
        a=efeitos_tela(base,[e],.88,42)
        b=efeitos_tela(base,[e],.94,42)
        self.assertTrue(np.array_equal(a,efeitos_tela(base,[e],.88,42)))
        self.assertFalse(np.array_equal(a,b))
        self.assertTrue(np.array_equal(a[0,0],base[0,0]))
    def test_falta_marca(self):
        actor=SimpleNamespace(name='Um')
        with self.assertRaisesRegex(ValueError,'DIRECAO_GESTO'):
            s.palma(actor,SimpleNamespace(hand={}),{},set(),16/9,0,36,42)
    def test_nao_usar_duplo_efeito(self):
        from unittest.mock import patch
        a=SimpleNamespace(name='Um')
        plan={'camadas':[dict(nome='Um')],'efeitos':[{'tipo':'brilho'}]}
        reg=dict(categoria='plano',etiquetas=['ator:Um','inserto:gesto','gesto:chidori'],atlas='x')
        with patch.object(g,'plano',return_value=({'camadas':[]},[{'vista':'arcos'}])):
            s.conduzir(plan,{},SimpleNamespace(close=True,fase='carga',role=0,effect='brilho'),
                       0,32,[a],[reg],{},None,set(),1.78,'chidori')
        self.assertNotIn('efeitos',plan)


if __name__ == '__main__':
    unittest.main()
