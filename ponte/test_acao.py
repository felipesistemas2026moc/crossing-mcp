"""Movimento, restrições e amostragem da coreografia."""
import math,os,sys,tempfile,unittest
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory()
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import acao,filme as f,montagem

class Movimento(unittest.TestCase):
    def test_articulacoes(self):
        for i in range(480):
            t=i/60
            p=acao.pose(t,1280,720)
            for lado in ('','2'):
                for a,b,tamanho in [('quadril','joelho'+lado,.24),('joelho'+lado,'tornozelo'+lado,.24),
                                   ('ombro'+lado,'cotovelo'+lado,.154),('cotovelo'+lado,'mao'+lado,.154)]:
                    self.assertAlmostEqual(math.dist(p[a],p[b])/p['s'],tamanho,places=6)
            self.assertLess(acao.ponta(p)[1],acao.camera(t,1280,720)[2])
            self.assertTrue(0<p['cabeca'][1]<720)

    def test_apoio(self):
        for n in range(2,9):
            for x in np.linspace(n-.19,n+.19,12):
                xlocal,ylocal,_=acao.passo(x,n%2)
                self.assertAlmostEqual(x+xlocal,n)
                self.assertAlmostEqual(ylocal,-.051)

    def test_ritmo(self):
        rit=(.4,2.7,4.3,5.1,6.8)
        for a,b in zip(rit,acao.BATIDAS):self.assertAlmostEqual(acao.relogio(a,rit),b)
        tempos=[acao.relogio(k/60,rit) for k in range(481)]
        self.assertTrue(np.all(np.diff(tempos)>0))
        self.assertAlmostEqual(tempos[-1],8.)
        for fonte,bat in [('@anime',rit),('@acao',(1,2,2,4,5)),('@acao',(0,1,2,4,6))]:
            with self.assertRaises(ValueError):
                f.Filme(nome='Fora da faixa',cenas=[dict(fonte=fonte,duracao=8,batidas_acao=bat)])

    def test_amostragem(self):
        c=dict(fonte='@acao',duracao=8,semente=42)
        projeto=f.Filme(nome='Perfil',resolucao='rascunho',cenas=[c],fps=60,fade=0)
        self.assertEqual(projeto.resumo()['quadros'],480)
        with montagem.Pista(projeto) as pista:
            inicio=pista.imagem(0,50)
            self.assertFalse(np.array_equal(inicio,pista.imagem(0,51)))
            self.assertTrue(np.array_equal(inicio,pista.imagem(0,50)))
            self.assertFalse(np.array_equal(inicio,pista.imagem(0,269)))
        projeto.cenas[0].inverter_acao=True
        with montagem.Pista(projeto) as pista:
            self.assertTrue(np.array_equal(inicio[:,::-1],pista.imagem(0,50)))

if __name__=='__main__':
    try:unittest.main()
    finally:tmp.cleanup()
