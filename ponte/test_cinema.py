"""Testes de câmera e iluminação isolados, sem rede nem arquivos de produção."""
from pathlib import Path
import io
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import numpy as np
from PIL import Image

import filme
import montagem
import cinema
import cosmos
import midia


def cena(fonte='@5',**op):
    return filme.Cena(fonte=fonte,duracao=2,**op)


def plano(*cenas,**op):
    return filme.Filme(nome='Cinema',cenas=list(cenas),fade=0,resolucao='rascunho',**op)


class Cinema(unittest.TestCase):
    def test_direcao(self):
        for modo,sinal in [('aproximar',-1),('afastar',1)]:
            c=cena(movimento=modo)
            self.assertGreater(sinal*(cinema.camera(c,1)[2]-cinema.camera(c,0)[2]),0.)
        c=cena(movimento='lateral')
        self.assertGreater(cinema.camera(c,1)[0]-cinema.camera(c,0)[0],.1)
        c=cena(movimento='orbita')
        self.assertLess(cinema.camera(c,.5)[1],cinema.camera(c,0)[1])

    def test_enquadramento_legado(self):
        c=cena(camera=(.42,.59,.34,.46,.95,.86,-1.,1.))
        with montagem.Pista(plano(c)) as pista:
            pista.frame(.1)
            self.assertEqual(pista.fontes[0].scenes[0]['camera'],c.camera)
        c=cena(movimento='orbita',camera=(.42,.59,.34,.46,.95,.86,-1.,1.))
        self.assertEqual(cinema.foto(c)['camera'][:4],(.42,.34,.59,.46))

    def test_deslocamento(self):
        cenas=[cena(camadas=True,movimento='foco',deslocamento=(dy,0)) for dy in (0.,.12)]
        with montagem.Pista(plano(*cenas)) as pista:
            a,b=pista.imagem(0,29),pista.imagem(1,29)
            self.assertGreater(np.abs(a.astype(float)-b).mean(),.5)
            self.assertIn('Movimento independente',pista.methods)
            self.assertIn('Foco dinâmico',pista.methods)
            self.assertGreaterEqual(len(pista.fontes[0].asset(0).masks),1)

    def test_foco(self):
        cenas=[cena(movimento='foco',foco=(.07,v)) for v in (.12,.98)]
        with montagem.Pista(plano(*cenas)) as pista:
            a,b=pista.imagem(0,39),pista.imagem(1,39)
            self.assertGreater(np.abs(a.astype(float)-b).mean(),.01)

    def test_luz(self):
        metade=np.full((100,180,3),127,np.uint8)
        self.assertTrue(np.array_equal(cinema.iluminar(metade,'natural',0),metade))
        for luz in ('dourada','azul','contraluz'):
            negro=np.zeros_like(metade)
            self.assertFalse(cinema.iluminar(negro,luz,.33).any())
            self.assertGreater(cinema.iluminar(metade,luz,.5).mean(),127)

    def test_cor(self):
        foto=np.repeat(np.arange(256,dtype=np.uint8)[None,:,None],3,axis=2)
        tons=[]
        for look in ('original','cinema','documental','vintage','noturno'):
            tratado=cinema.finalizar(foto,look,(1.,)*3,'original')
            self.assertTrue(np.all(np.diff(tratado.astype(float),axis=1)>=0))
            tons.append(tratado.tobytes())
        self.assertEqual(len(set(tons)),5)
        f=plano(cena(),look='cinema',referencia_cor='@1')
        with montagem.Pista(f) as pista:
            pista.frame(.02)
            ganho=pista.ganhos[0]
            pista.frame(1.6)
            self.assertEqual(ganho,pista.ganhos[0])
            self.assertNotEqual(ganho,(1.,)*3)

    def test_3d(self):
        for tipo in ('@mundo','@aneis','@voo'):
            c=cena(tipo,movimento='orbita')
            a=cosmos.quadro(c,.4,320,192)
            b=cosmos.quadro(c,.9,320,192)
            self.assertEqual(a.shape,(192,320,3))
            self.assertTrue(np.array_equal(a,cosmos.quadro(c,.4,320,192)))
            self.assertGreater(float(np.mean(np.abs(a.astype(float)-b))),.1)
            self.assertGreater(np.ptp(a),64)

    def test_montagem(self):
        with tempfile.TemporaryDirectory(prefix='travessia-cine-') as tmp:
            old=filme.HOME,montagem.HOME,midia.HOME
            try:
                filme.HOME=montagem.HOME=midia.HOME=Path(tmp).resolve()
                p=plano(cena('@aneis',movimento='orbita',transicao='dissolver',fusao=.12),
                        cena('@5',movimento='foco',luz='dourada',deslocamento=(.05,.01)),
                        look='cinema',referencia_cor='@2')
                for c in p.cenas:
                    c.duracao=.375
                jpg=montagem.previa(p,.1)
                self.assertEqual(Image.open(io.BytesIO(jpg)).size,(640,360))
                r=montagem.render(p,lambda *a:None,lambda:False)
                self.assertEqual(r['quadros'],15)
                self.assertEqual(midia.sondar(filme.recurso(r['fonte']))['largura'],640)
            finally:
                filme.HOME,montagem.HOME,midia.HOME=old


if __name__=='__main__':
    unittest.main(verbosity=2)
