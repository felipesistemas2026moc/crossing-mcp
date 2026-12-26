"""Geometria, projeção, oclusão, composição e exportação do vale procedural."""
from contextlib import ExitStack
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]

import numpy as np
import distribuir
import filme
import midia
import montagem
import paisagem as p


def cena(**op):
    return filme.Cena(**{'fonte':'@vale','duracao':6,'intensidade':1,**op})


class Paisagem(unittest.TestCase):
    def test_percurso(self):
        c = cena()
        inicio = p.camera(c,0,640,360)
        meio = p.camera(c,3,640,360)
        fim = p.camera(c,6,640,360)
        self.assertGreater(fim[2],inicio[2]+110)
        self.assertLess(meio[1],4)
        self.assertGreater(inicio[1]-meio[1],10)
        self.assertGreater(fim[1]-meio[1],7)
        self.assertGreater(inicio[4]-meio[4],.25)
        self.assertLess(fim[1],inicio[1])
        self.assertEqual(p.camera(cena(movimento='afastar'),6,640,360),inicio)
        self.assertNotEqual(p.camera(cena(movimento='lateral'),0,640,360),inicio)

    def test_canal_navegavel(self):
        m = p.mundo(42,'natural')
        for movimento in ('manual','orbita'):
            c = cena(movimento=movimento,intensidade=2.)
            for t in np.linspace(0.,6.,81):
                x,y,z,*_ = p.camera(c,t,640,360)
                i = np.searchsorted(m.z,z)
                j = round((x/(m.z[i]+p.ORIGEM)/p.LADO+1)*(p.LARGURA-1)/2)
                self.assertLess(m.altura[i,j],0.)
                self.assertGreater(y,2.9)

    def test_agua_e_aves_com_camera_fixa(self):
        c = cena(intensidade=0,camera=(.5,.5,.5,.5,1.,1.,0.,0.))
        self.assertEqual(p.camera(c,0,640,360),p.camera(c,2,640,360))
        a,b = [p.quadro(c,t,640,360) for t in (0.,2.)]
        self.assertGreater(np.abs(a[230:].astype(float)-b[230:]).mean(),.2)
        def bandos(t,d):
            tela = np.zeros((360,640,3),np.uint8)
            fundo = np.full((360,640),d,np.float32)
            reflexo = tela.copy()
            p._aves(tela,fundo,reflexo,fundo,0,3,40,480,0,180,180,320,t)
            return tela,reflexo
        direto,reflexo = bandos(2,160)
        self.assertTrue(direto.any() and reflexo.any())
        self.assertFalse(np.array_equal(direto,bandos(2.5,160)[0]))
        self.assertFalse(bandos(2,15)[0].any())

    def test_espelho_e_oclusao(self):
        # A câmera está 2 m acima da água. À inclinação 0,1 a superfície
        # começa aos 20 m. O primeiro morro fica antes e não pode aparecer.
        z = np.arange(1,61,dtype=np.float32)
        alt = np.full((60,3),-1.,np.float32)
        alt[3:8,0] = 1.5
        alt[32:38,0] = 2.5
        alt[3:8,1] = 1.5
        alt[32:38,2] = 2.5
        angulos = np.float32([.1,.11,.12])
        ok,d,_ = p._projetar(alt,z,z,100,-2,angulos)
        self.assertTrue(ok[0,0])
        self.assertGreater(d[0,0],20)
        self.assertFalse(ok[0,1])
        self.assertAlmostEqual(d[0,0],d[0,2],places=3)

    def test_terreno(self):
        m = p.mundo(42,'natural')
        self.assertGreater(m.altura.max(),110)
        self.assertLess(m.altura.min(),-1)
        self.assertTrue(np.all(np.diff(m.z)>0))
        self.assertTrue(np.all(m.arvores[:,2]>0))
        self.assertGreater(len(m.arvores),1000)
        self.assertTrue(np.isfinite(m.altura).all())

    def test_continuidade(self):
        c = cena()
        a = p.quadro(c,0,640,360)
        b = p.quadro(c,.04,640,360)
        d = p.quadro(c,5.8,640,360)
        self.assertTrue(np.array_equal(a,p.quadro(c,0,640,360)))
        diff = lambda img: float(np.abs(img.astype(float)-a).mean())
        self.assertGreater(diff(b),.025)
        self.assertGreater(diff(d),diff(b)*2)
        self.assertGreater(np.std(a),32)
        self.assertGreater(a[:180].max(),238)
        self.assertGreater(a[180:].max(),218)
        for w,h in ((360,640),(360,360)):
            img = p.quadro(c,2,w,h)
            self.assertEqual(img.shape,(h,w,3))
            self.assertEqual(img.dtype,np.uint8)
            self.assertGreater(float(img.mean()),25.)

    def test_emendas(self):
        c = cena()
        # O giro da câmera acontece uma só vez, após a junção das faixas.
        a = p._faixas(c,1.,640,360)
        m = p.mundo(42,'natural')
        b = p._regiao(m,c,1.,640,360,195,445)
        diferenca = np.abs(a[:,225:415].astype(float)-b[:,30:-30])
        self.assertLess(float(diferenca.mean()),.09)

    def test_montagem_e_cache(self):
        with tempfile.TemporaryDirectory(prefix='travessia-vale-') as folder, ExitStack() as stack:
            for mod in (filme,montagem,midia):
                stack.enter_context(patch.object(mod,'HOME',Path(folder).resolve()))
            stack.enter_context(patch.dict(os.environ,TRAVESSIA_CACHE_MIB='32'))
            plano = filme.Filme(nome='Vale',cenas=[cena(duracao=.25)],fade=0,resolucao='rascunho')
            with patch.object(distribuir.Equipe,'quadro',side_effect=AssertionError('Envio indevido')):
                a,b = [montagem.render(plano,lambda *_:None,lambda:False,distribuir=True) for _ in range(2)]
            self.assertEqual(a['quadros'],6)
            self.assertEqual(a['cache']['gravadas'],1)
            self.assertEqual(b['cache']['quadros_reutilizados'],6)
            self.assertEqual(filme.recurso(a['fonte']).read_bytes(),filme.recurso(b['fonte']).read_bytes())
            self.assertEqual(midia.sondar(filme.recurso(b['fonte']))['largura'],640)


if __name__ == '__main__':
    unittest.main(verbosity=2)
