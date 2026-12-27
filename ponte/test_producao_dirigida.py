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
