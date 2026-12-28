"""Regression contracts for automatic and typed scripts, with no live GPU."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import autonomia as au
import decupagem_ia as dec
import direcao_roteiro as dr
import neural
import test_foto_neural as apoio


class Direcao(unittest.TestCase):
    cliente=apoio.Foto.cliente
    atender=apoio.Foto.atender
    video=apoio.Foto.video
    setUp=apoio.Foto.setUp

    def plan(self,prompt,n=4,**kw):
        return au.produzir_autonomo(prompt,n,validar_apenas=True,**kw)['plano']

    def test_narrativa(self):
        for n in (4,15,30,120):
            plan=self.plan('Two fighters duel near a lake',n,motor='comfyui')
            shots=plan['tomadas']
            self.assertEqual(len({x['acao'] for x in shots}),(n+1)//2)
            self.assertEqual(shots[-1]['fim_quadro'],24*n)
            self.assertTrue(all(x['continuar'] for x in shots[1:]))
            self.assertEqual(dec.produzir_roteiro(**plan['edicao'])['plano']['assinatura'],plan['assinatura'])
        self.assertNotIn('/prompt',self.chamadas)

    def test_limites(self):
        for n in range(1,121):
            shots=dr.planejar(dict(prompt='a'*2500,segundos=n,fotos=[]))
            self.assertEqual(sum(x['segundos'] for x in shots),n)
            self.assertEqual(len({(s['acao'],s['camera']) for s in shots}),len(shots))
            for s in shots:dec.Plano.model_validate(s)
        with self.assertRaises(ValueError):self.plan('Um barco →',2)
        with self.assertRaises(ValueError):self.plan('Um barco → um pôr do sol',1)

    def test_cortes(self):
        for sep,second in ((' | ','wan-texto-5b'),(' → ','wan-foto-5b'),(' -> ','wan-foto-5b'),
                           (', em seguida ','wan-foto-5b')):
            shots=self.plan('A sailboat'+sep+'A sunset')['tomadas']
            self.assertEqual([x['fluxo'] for x in shots],['wan-texto-5b',second])
            self.assertEqual(shots[1]['acao'],'A sunset')
        edit=self.plan('A boat | A river',fotos=[self.ref])['edicao']
        self.assertTrue(all(s['referencia']==self.ref for s in edit['roteiro']))
        mix=self.plan('Supernova | A lake')['tomadas']
        self.assertEqual([x['adaptador'] for x in mix],['espaco','comfyui'])
        self.assertEqual(self.plan('A boat → A sunset | A lake',6,refazer=[1])['tomadas'][1]['refazer'],True)
        self.assertFalse(self.plan('A boat → A sunset | A lake',6,refazer=[1])['tomadas'][2]['refazer'])
        with self.assertRaises(ValueError):self.plan('A lake',refazer=[3])

    def test_camera(self):
        for text in ('Panorâmica para a direita','Pan right','Zoom in'):
            self.assertEqual(self.plan(text,2)['tomadas'][0]['fluxo'],neural.recomendar(texto=text)['recomendado'])
        for text in ('Panorâmica para a esquerda','Zoom out','No pan right','Moving to the right'):
            self.assertEqual(self.plan(text,2)['tomadas'][0]['fluxo'],'wan-texto-5b')

    def test_edicao(self):
        req=self.plan('A sailboat',2)['edicao']
        parent=req['versao_anterior']
        req['roteiro'][0]['direcao']=dict(inicio='At the pier',fim='On the bay',aprovar_se='Blue hull')
        op=dec.produzir_roteiro(**req)['plano']
        self.assertNotEqual(parent,op['assinatura'])
        self.assertEqual(op['versao_anterior'],parent)
        graph=dec.compilar(req)[1][0].grafo
        self.assertIn('At the pier',str(graph))
        self.assertNotIn('Blue hull',str(graph))
        with self.assertRaisesRegex(ValueError,'PLANO_ALTERADO'):
            dec.produzir_roteiro(**req,assinatura_esperada=parent)

    def test_politica_cache_e_limites(self):
        with patch.dict(os.environ,CROSSING_COMFY_REVISION='',CROSSING_CPU_JOBS='2'):
            self.assertFalse(self.plan('A lake')['cache'])
            os.environ['CROSSING_COMFY_REVISION']='installed-test'
            self.assertTrue(self.plan('A lake')['cache'])
            self.assertFalse(self.plan('A lake',reutilizar=False)['cache'])
            self.assertEqual(self.plan('A lake')['paralelismo'],1)
            space=[dict(acao='Supernova',segundos=2)]*2
            self.assertEqual(dec.produzir_roteiro(space)['plano']['paralelismo'],2)
            os.environ['CROSSING_CPU_JOBS']='1'
            self.assertEqual(dec.produzir_roteiro(space)['plano']['paralelismo'],1)

    def test_revisao_final(self):
        shots=self.plan('A boat')['tomadas']
        for shot in shots:shot['auditoria']={'revisar':False}
        final=dict(revisar=True,cadencia_visual=dict(intervalos=[dict(inicio_quadro=49,fim_quadro=83)]))
        self.assertEqual(dec._revisar(shots,[],final),[2])
        self.assertEqual(dec._revisar(shots,[dict(plano=1,revisar=True)],final),[1,2])
        self.assertEqual(dec._revisar(shots,[],dict(revisar=True)),[1,2])


if __name__=='__main__':
    unittest.main()
