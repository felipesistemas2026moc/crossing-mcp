"""Animação autoral, fixtures geradas durante o teste."""
from pathlib import Path
import os,sys,tempfile,unittest
from PIL import Image
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory()
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import filme as f,animacao,servidor as s,montagem

class Desenho(unittest.TestCase):
    def test_emendas_camera(self):
        import numpy as np
        for largura in (48,127,318):
            a=np.zeros((63,largura,3),np.uint8)
            b=np.full_like(a,255)
            for modo in ('panorama','desfocar'):
                self.assertTrue(np.array_equal(montagem.unir(a,b,modo,0.),a))
                self.assertTrue(np.array_equal(montagem.unir(a,b,modo,1.),b))
                media=[]
                for t in np.linspace(0,1,21):
                    img=montagem.unir(a,b,modo,t)
                    self.assertEqual(img.shape,a.shape)
                    media.append(img.mean())
                self.assertTrue(np.all(np.diff(media)>=-1))
                self.assertAlmostEqual(media[10],127.5,delta=1)

    def test_olhar_continuo(self):
        ator=f.Ator(chaves=[dict(segundo=i,x=.5,y=.5,escala=1,olhar=2*i-1) for i in (0,1)])
        self.assertAlmostEqual(animacao.interpolar(ator,.92)[0]['olhar'],0)
        ator.chaves[0].curva='degrau'
        self.assertEqual(animacao.interpolar(ator,.92)[0]['olhar'],-1)

    def test_trajetoria(self):
        atriz=f.Ator(chaves=[dict(segundo=0,x=0,y=.5,escala=1,pose='acenar',curva='linear'),
                             dict(segundo=1,x=1,y=.6,escala=1.5,pose='apontar',falar=False)])
        a,pos=animacao.interpolar(atriz,.5)
        self.assertEqual(a['pose'],'acenar')
        self.assertAlmostEqual(pos[0],.5)
        self.assertEqual(animacao.interpolar(atriz,1.)[0]['falar'],False)
        with self.assertRaises(ValueError):f.Anime(atores=[dict(chaves=atriz.chaves[::-1])])

    def test_propagacao(self):
        p=s.exemplo_anime()
        self.assertEqual(p['quadros'],192)
        q=s.dirigir_ator(p['projeto'],1,lenco='#A9FFE1',propagar_cores=True)
        self.assertTrue(all(c.anime.atores[0].lenco=='#A9FFE1' for c in f.abrir(q['projeto'])[0].cenas))
        self.assertIsNone(f.abrir(p['projeto'])[0].cenas[0].anime.atores[0].lenco)
        with self.assertRaises(ValueError):s.dirigir_ator(p['projeto'],1,ator=9)
        self.assertIn('anime',s.capacidade.tipos('Um desenho animado em estilo anime'))

    def test_sprites(self):
        pasta=f.pasta('midia')
        im=Image.new('RGBA',(128,64),'red')
        im.paste((0,255,0,255),(64,0,128,64))
        im.save(pasta/'teste.png')
        Image.new('RGB',(96,72),'navy').save(pasta/'fundo.png')
        plano=f.Filme(nome='Folha',resolucao='rascunho',fade=0,cenas=[dict(fonte='@anime',duracao=.5,
            anime=dict(fundo='midia/fundo.png',atores=[dict(desenho='midia/teste.png',quadros=2,cadencia=12)]))])
        with montagem.Pista(plano) as p:
            self.assertGreater(p.imagem(0,0)[180,320,0],240)
            self.assertGreater(p.imagem(0,2)[180,320,1],240)
        with self.assertRaises(ValueError):f.Anime(atores=[dict(desenho='../arquivo.png')])

    def test_cena(self):
        plano=f.abrir(s.exemplo_anime()['projeto'])[0]
        self.assertGreater(len(montagem.previa(plano,1)),10000)
        self.assertNotEqual(montagem.previa(plano,1),montagem.previa(plano,6))
if __name__=='__main__':
    try:unittest.main()
    finally:tmp.cleanup()
