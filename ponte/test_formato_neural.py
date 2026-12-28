"""Aspect ratio contract. In-memory ComfyUI, synthetic media and real FFmpeg."""
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]

from PIL import Image
import neural
import test_foto_neural as apoio


class Enquadramento(unittest.TestCase):
    cliente=apoio.Foto.cliente
    atender=apoio.Foto.atender
    video=apoio.Foto.video

    def setUp(self):
        apoio.Foto.setUp(self)
        os.environ.pop('CROSSING_WAN_SIZE',None)  # restored by the fixture's patch.dict
        self.catalogo=neural._catalogo()
        self.inventario=neural.diagnostico()

    def conferir(self,nome,formato,tamanho,anterior=None,**entradas):
        args=dict(formato=formato,anterior=anterior)
        plano=neural._recomendar(inventario=self.inventario,**args,**entradas)
        opcao=next(d for d in plano['recomendacoes'] if d['id']==nome)
        grafo,_=neural._pedido(dict(fluxo=nome,**entradas),self.catalogo,**args)
        for d in (opcao,grafo):
            self.assertEqual((d['largura'],d['altura']),tamanho)
        if nome in ('wan-texto-5b','wan-foto-5b'):
            no=grafo['grafo']['6']['inputs']
            self.assertEqual((no['width'],no['height']),tamanho)
            self.assertEqual(no.get('start_image'),['12',0] if nome=='wan-foto-5b' else None)
        self.assertNotIn('/prompt',self.chamadas)
        self.assertNotIn('/upload/image',self.chamadas)
        return opcao['avisos']

    def test_tela_do_roteiro_prevalece_para_texto_foto_e_continuacao(self):
        anterior=dict(largura=512,altura=320,formato='horizontal')
        for formato,tamanho in [('9:16',(480,832)),('1:1',(640,640)),('16:9',(832,480))]:
            with self.subTest(formato=formato):
                self.conferir('wan-texto-5b',formato,tamanho,texto='Luar')
                self.conferir('wan-foto-5b',formato,tamanho,texto='Luar',referencia=self.ref)
                self.conferir('wan-foto-5b',formato,tamanho,texto='Luar',anterior=anterior)
        self.assertEqual(self.catalogo[0]['wan-foto-5b']['grafo']['6']['inputs']['width'],832)

    def test_tamanho_do_operador(self):
        with patch.dict(os.environ,CROSSING_WAN_SIZE='1280x704'):
            self.conferir('wan-texto-5b','9:16',(704,1280),texto='Vento')
            self.conferir('wan-foto-5b','1:1',(704,704),referencia=self.ref)
        with patch.dict(os.environ,CROSSING_WAN_SIZE='1280x720'):
            with self.assertRaisesRegex(ValueError,'32'):
                neural._pedido(dict(fluxo='wan-texto-5b'),self.catalogo,formato='9:16')
            with self.assertRaisesRegex(ValueError,'32'):
                neural._recomendar(texto='Vento',inventario=self.inventario,formato='9:16')
        for formato in ('3:2',[],False):
            with self.assertRaisesRegex(ValueError,'Formato'):
                neural._pedido(dict(fluxo='wan-foto-5b'),self.catalogo,formato=formato)
            with self.assertRaisesRegex(ValueError,'Formato'):
                neural._recomendar(texto='Vento',inventario=self.inventario,formato=formato)

    def test_referencia_vertical_e_pedido_avulso(self):
        Image.new('RGB',(90,160),'#54dead').save(self.m/'ref.png')
        self.conferir('wan-foto-5b',None,(480,832),referencia=self.ref)
        avisos=self.conferir('wan-foto-5b','16:9',(832,480),referencia=self.ref)
        self.assertTrue(any('90x160' in a and 'margens' in a for a in avisos))
        self.conferir('svd-xt','16:9',(576,1024),referencia=self.ref,movimento=.5)

    def test_fluxo_fixo_mantem_dimensoes_e_avisa_antes_de_renderizar(self):
        avisos=self.conferir('tooncrafter-512','9:16',(512,320),referencia=self.ref,final=self.ref)
        self.assertTrue(any('512x320' in a and '9:16' in a and '64.8%' in a for a in avisos))
        self.assertTrue(any('Controle final' in a for a in avisos))

    def test_video_vertical_com_referencia_e_mp4_real(self):
        op=dict(fluxo='wan-foto-5b',texto='Vento',referencia=self.ref)
        grafo,fontes=neural._pedido(op,self.catalogo,formato='9:16')
        self.video(grafo)
        resultado=neural._executar(op,self.catalogo,grafo,fontes,lambda *_:None,lambda:False)
        no=self.grafo['6']['inputs']
        self.assertEqual((no['width'],no['height']),(480,832))
        self.assertEqual((resultado['largura'],resultado['altura'],resultado['quadros']),(480,832,49))


if __name__=='__main__':
    unittest.main()
