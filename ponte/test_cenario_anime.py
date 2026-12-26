"""Validação dos fundos gerados em memória, sem arquivos ou dependências de rede."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
from cenario_anime import Cenario


class TestCenario(unittest.TestCase):
    def test_paletas_e_movimento(self):
        cores = {}
        for nome in ('campo','cidade','noite'):
            with self.subTest(nome=nome):
                cena = Cenario(nome,42,384,216)
                imagem = cena.quadro(0,0,0)
                self.assertIsInstance(imagem,Image.Image)
                self.assertEqual(imagem.mode,'RGB')
                self.assertEqual(imagem.size,(384,216))
                original = np.asarray(imagem,dtype=np.float32)
                self.assertGreater(original.std(),26)
                cores[nome] = original.mean(axis=(0,1))
                primeiro = np.asarray(cena.quadro(1/24,0,0))
                # Uma fração de pixel já muda quase toda a paisagem. Medimos a
                # intensidade do movimento e a continuidade entre fotogramas.
                passo = np.abs(primeiro-original).mean()
                self.assertGreater(passo,.16)
                self.assertLess(passo,6)
                for instante in (.5,4.1,120):
                    movel = np.asarray(cena.quadro(instante,0,0))
                    mudanca = np.abs(movel-original)
                    self.assertGreater(mudanca.mean(),1.4*passo)
                    self.assertLess(mudanca.mean(),30.)
                    self.assertGreater(np.any(mudanca>5,axis=2).mean(),.08)
                self.assertTrue(np.array_equal(original,np.asarray(cena.quadro(0,0,0))))
        self.assertGreater(cores['campo'][1],cores['noite'][1])
        self.assertGreater(cores['cidade'][0],cores['noite'][0])
        self.assertGreater(cores['noite'][2],cores['noite'][0])

    def test_paralaxe_e_bordas(self):
        for nome,w,h in (('noite',272,480),('campo',482,270),('cidade',330,330)):
            with self.subTest(nome=nome):
                cena = Cenario(nome,72,w,h)
                self.assertGreaterEqual(len({camada[3] for camada in cena.planos}),4)
                inicio = np.asarray(cena.quadro(0,0,0),dtype=np.float32)
                for x,y in ((-1,-1),(-1,1),(1,-1),(1,1)):
                    outro = np.asarray(cena.quadro(3,x,y))
                    self.assertEqual(outro.shape,(h,w,3))
                    self.assertGreater(np.abs(outro-inicio).mean(),3)
                    self.assertFalse(np.any(np.all(outro==0,axis=2)))

    def test_semente_repetivel_e_quadro_independente(self):
        a = Cenario('cidade',39,244,136)
        b = Cenario('cidade',39,244,136)
        c = Cenario('cidade',40,244,136)
        primeira = a.quadro(.72,.11,-.4)
        igual = b.quadro(.72,.11,-.4)
        self.assertEqual(primeira.tobytes(),igual.tobytes())
        self.assertNotEqual(primeira.tobytes(),c.quadro(.72,.11,-.4).tobytes())
        primeira.paste('black',(0,0,244,136))
        self.assertEqual(a.quadro(.72,.11,-.4).tobytes(),igual.tobytes())

    def test_validacao(self):
        for nome,w,h in [('x',80,80),('campo',-1,256),('cidade',300,0),('noite',8192,8192)]:
            with self.assertRaises(ValueError):
                Cenario(nome,0,w,h)
        cena = Cenario('campo',-3,160,90)
        with self.assertRaises(ValueError):
            cena.quadro(float('nan'),0,0)
        with self.assertRaises(ValueError):
            cena.primeiro_plano(Image.new('RGB',(161,90)),0,0,0)

    def test_sobreposicao_e_continuidade(self):
        for nome in ('cidade','noite','campo'):
            with self.subTest(nome=nome):
                cena = Cenario(nome,9,320,180)
                imagens = []
                for t in (0,.5,0):
                    tela = Image.new('RGB',cena.saida,(100,100,100))
                    cena.primeiro_plano(tela,t,.3,-.5)
                    imagens.append(np.asarray(tela))
                self.assertTrue(np.array_equal(imagens[0],imagens[2]))
                self.assertFalse(np.array_equal(imagens[0],imagens[1]))
                fracao = np.any(imagens[0]!=100,axis=2).mean()
                self.assertGreater(fracao,0)
                self.assertLess(fracao,.09)
                # O vento curva pontas e bases de forma independente.
                a,x,y,_,_ = cena.planos[-1]
                mapa = cena._vento(a,x,y,0,-1)-cena._vento(a,x,y,.5,-1)
                self.assertGreater(mapa[:,:,0].std(),.1)


if __name__=='__main__':
    unittest.main(verbosity=2)
