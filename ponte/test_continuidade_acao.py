"""Synthetic marked exchanges. No media, detector or network required."""
from pathlib import Path
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE)]
from continuidade_acao import auditar_continuidade_acao as audit


def samples():
    seq=[]
    for i in range(1,6):
        seq.append(dict(ator='A',quadro=i,celula=i,altura=.6,ancoras=dict(
            sola_esq=(.2,.9),sola_dir=(.4,.9),quadril=(.27+.02*i,.65),punho=(.5-.04*abs(i-4),.4))))
        seq.append(dict(ator='B',quadro=i,celula=i,altura=.65,guarda=i>=3,ancoras=dict(
            quadril=(.65,.61),mao=(.5,.4))))
    return seq


def hit(**options):
    event=dict(quadro=4,ator='A',ancora='punho',outro='B',oposta='mao',bloqueio=True)
    return [event|options]


def codes(result,key):
    return {entry['codigo'] for entry in result[key]}


class Continuidade(unittest.TestCase):
    def test_registro(self):
        result=audit(samples(),hit(quadro_efeito=4))
        self.assertEqual(result['estado'],'sem_alertas_nas_medicoes')
        self.assertEqual(result['medicoes']['transferencias'],1)
        self.assertEqual(result['impactos'][0]['deixa_sugerida'],dict(cena=1,quadro=3,x=.5,evento='bloqueio'))
        self.assertAlmostEqual(result['impactos'][0]['transferencia'],.3)
        self.assertEqual(result,audit(samples()[::-1],hit(quadro_efeito=4)))

    def test_guarda_tardia(self):
        seq=samples()
        for item in seq:
            if item['ator']=='B':
                item['guarda']=item['quadro']>=5
        result=audit(seq,hit())
        self.assertEqual(result['estado'],'corrigir')
        self.assertNotIn('deixa_sugerida',result['impactos'][0])
        self.assertEqual(codes(result,'erros'),{'guarda_tardia'})
        err=result['erros'][0]
        self.assertEqual((err['ator'],err['quadro'],err['celula'],err['quadro_mcp'],err['pronta_em']),('B',4,4,3,5))
        self.assertIn('antecipe',err['correcao'].lower())
        self.assertFalse(audit(seq,hit(bloqueio=False))['erros'])

    def test_guarda_quadro_unico(self):
        seq=samples()
        seq[5]['guarda']=False
        result=audit(seq,hit())
        self.assertEqual(result['estado'],'revisar')
        self.assertEqual(codes(result,'avisos'),{'guarda_sem_preparo'})
        seq[7].pop('guarda')
        result=audit(seq,hit())
        self.assertEqual(result['estado'],'inconclusivo')
        self.assertNotIn('guarda_ausente',codes(result,'erros'))

    def test_peso(self):
        seq=samples()
        for item in seq[::2]:
            item['ancoras']['quadril']=(.3,.6)
        result=audit(seq,hit())
        self.assertIn('peso_insuficiente',codes(result,'avisos'))
        self.assertEqual(result['estado'],'revisar')
        self.assertFalse(audit(seq,hit(transferir_peso=False))['avisos'])
        mirrored=samples()
        for m in mirrored:
            m['ancoras']={k:(1-x,y) for k,(x,y) in m['ancoras'].items()}
        self.assertAlmostEqual(audit(mirrored,hit())['impactos'][0]['transferencia'],.3)

    def test_antecipacao(self):
        seq=samples()
        seq[4]['ancoras']['punho']=(.5,.4)
        result=audit(seq,hit())
        self.assertIn('contato_antecipado',codes(result,'avisos'))
        self.assertEqual(result['impactos'][0]['primeiro_contato_observado'],3)
        self.assertIn('efeito_sem_contato',codes(audit(samples(),hit(quadro_efeito=3)),'erros'))
        self.assertIn('efeito_atrasado',codes(audit(samples(),hit(quadro_efeito=6)),'avisos'))

    def test_sem_contato(self):
        seq=samples()
        seq[6]['ancoras']['punho']=(.45,.4)
        result=audit(seq,hit())
        self.assertIn('impacto_sem_contato',codes(result,'erros'))
        self.assertIsNone(result['impactos'][0]['primeiro_contato_observado'])
        seq[6]['ancoras'].pop('punho')
        result=audit(seq,hit())
        self.assertIn('contato_sem_marcas',codes(result,'pendencias'))
        self.assertFalse(result['erros'])

    def test_contatos_proximos(self):
        seq=samples()
        seq[2]['ancoras']['punho']=(.5,.4)
        seq[3]['guarda']=True
        result=audit(seq,hit()+hit(quadro=2))
        self.assertEqual([r['primeiro_contato_observado'] for r in result['impactos']],[2,4])

    def test_escala(self):
        seq=samples()
        seq.append(dict(ator='A',quadro=1,cena=2,altura=1.2,ancoras={'quadril':(.91,.65)}))
        self.assertIn('escala_no_corte',codes(audit(seq),'avisos'))
        self.assertIn('escala_no_corte',codes(audit(seq,cortes=[dict(cena=2)]),'erros'))
        self.assertEqual(audit(seq,cortes=[dict(cena=2,fator=2)])['estado'],'sem_alertas_nas_medicoes')

    def test_teleporte(self):
        seq=samples()
        seq[2]['ancoras']['quadril']=(.72,.5)
        result=audit(seq)
        self.assertEqual(result['avisos'][0]['quadro'],2)
        self.assertEqual(result['avisos'][0]['codigo'],'possivel_teleporte')
        seq[2]['quadro']=15
        self.assertFalse(audit(seq)['avisos'])

    def test_dados(self):
        seq=samples()
        self.assertEqual(audit(seq[:1])['estado'],'inconclusivo')
        for entrada in [[],seq+seq[:1],[seq[0]|dict(quadro=0)],
                        [seq[0]|dict(ancoras={'mao':(1.1,.4)})],[seq[0]|dict(altura=float('nan'))]]:
            with self.assertRaises(ValueError):
                audit(entrada)
        with self.assertRaises(ValueError):
            audit(seq,hit()+hit())
        with self.assertRaises(ValueError):
            audit(seq,cortes=[dict(cena=2)])


if __name__=='__main__':
    unittest.main()
