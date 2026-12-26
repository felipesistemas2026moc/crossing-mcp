"""Testes de integração da animação, usando apenas desenhos sintéticos."""
from pathlib import Path
import sys,os,tempfile,unittest,asyncio
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory(prefix='crossing-pranchas-')
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import cv2 as cv
import numpy as np
from PIL import Image,ImageDraw
import filme as f,pranchas as p,servidor,montagem,midia

class Planos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.figura='midia/corpo.png'
        cls.folha='midia/quatro.png'
        cls.juntas=[(.50,.14),(.5,.25),(.35,.25),(.25,.40),(.12,.51),(.65,.25),(.75,.4),(.88,.51),
                    (.43,.5),(.39,.69),(.35,.88),(.57,.5),(.61,.69),(.65,.88)]+[(.5,.1)]*4
        a=Image.new('RGBA',(240,320))
        b=ImageDraw.Draw(a)
        for i,j in ((1,0),(1,2),(1,5),(1,8),(1,11),(2,3),(3,4),(5,6),(6,7),(8,9),(9,10),(11,12),(12,13),(8,11)):
            b.line([(int(cls.juntas[k][0]*240),int(cls.juntas[k][1]*320)) for k in (i,j)],fill='#fe714b',width=24)
        b.ellipse((96,12,144,72),fill='#f7b784')
        a.save(f.pasta('midia')/'corpo.png')
        a=Image.new('RGBA',(200,200))
        b=ImageDraw.Draw(a)
        for i in range(4):
            x=100*(i%2)+50;y=i//2*100+42
            b.ellipse((x-12,y-22,x+12,y+22),fill='#d33f31')
            b.line((x,y,x+32,y+(-1)**i*20),width=8,fill='#ffc900')
        a.save(f.pasta('midia')/'quatro.png')
        a.convert('RGB').save(f.pasta('midia')/'opaca.png')

    def test_articulacoes(self):
        d=f.Desenho(imagem=self.figura,juntas=self.juntas,acao='chute',vento=0)
        palco=p.Palco(256,160,f.Cena(fonte='@desenho',duracao=3,desenho=d))
        r=palco.rig
        for t in np.arange(0,2.3,1/60):
            q=r.pose(t)
            for i,j in ((2,3),(5,6),(3,4),(6,7),(8,9),(9,10),(11,12),(12,13)):
                self.assertAlmostEqual(np.linalg.norm(q[j]-q[i]),np.linalg.norm(r.p[j]-r.p[i]),places=4)
        self.assertLess(r.pose(1.1)[10,1],r.pose(0)[10,1]-90)
        a=palco.quadro(1,.5)
        self.assertTrue(np.array_equal(a,palco.quadro(1,.5)))
        self.assertGreater(np.count_nonzero(a!=palco.quadro(.1,.05)),2000)

    def test_recusas(self):
        for opt in (dict(grade=(9,8)),dict(grade=(0,0)),dict(grade=(2,2),ordem=[0,2]),
                   dict(grade=(2,2),juntas=self.juntas),dict(juntas=self.juntas[:2])):
            with self.assertRaises(ValueError):f.Desenho(imagem=self.folha,**opt)
        with self.assertRaises(ValueError):p.animar_imagem(f.Desenho(imagem='midia/opaca.png'))
        with self.assertRaises(ValueError):f.Filme(nome='sem',cenas=[dict(fonte='@desenho',duracao=2)])

    def test_continuidade(self):
        def filme(cor):
            return f.salvar(f.Filme(nome='teste',cenas=[dict(fonte='@anime',duracao=1,
               anime=dict(atores=[dict(nome='Flora',roupa=cor)]))]))['projeto']
        a,b=filme('#FF0000'),filme('#0000FF')
        z=p.revisar_continuidade(b,True,a)
        self.assertEqual(z['anterior'],b)
        self.assertEqual(f.abrir(b)[0].cenas[0].anime.atores[0].roupa,'#0000FF')
        self.assertEqual(f.abrir(z['projeto'])[0].cenas[0].anime.atores[0].roupa,'#FF0000')

    def test_ordem(self):
        d=f.Desenho(imagem=self.folha,grade=(2,2),ritmo=8,ordem=[1,2,1,4],trajeto='fixo',atmosfera='limpa')
        pal=p.Palco(320,180,f.Cena(fonte='@desenho',duracao=.5,desenho=d))
        self.assertGreater(np.count_nonzero(pal.quadro(0,0)!=pal.quadro(.125,0)),20)
        r=p.animar_imagem(d,resolucao='rascunho',duracao=.5,fps=24)
        plano,_=f.abrir(r['projeto'])
        info=montagem.render(plano,lambda *_:None,lambda:False,reutilizar=False)
        dados=midia.sondar(f.recurso(info['fonte']))
        self.assertAlmostEqual(dados['duracao'],.5,delta=.06)

    def test_mcp(self):
        lista={t.name for t in asyncio.run(servidor.mcp.list_tools())}
        self.assertTrue({'montar_dialogo','recomendar_fluxo','animar_imagem','revisar_continuidade'}<=lista)
        d=f.Desenho(imagem=self.folha,grade=(2,2),ritmo=58)
        r=p.animar_imagem(d,fps=24)
        j=p.revisar_continuidade(r['projeto'],True)
        self.assertEqual(f.abrir(j['projeto'])[0].cenas[0].desenho.ritmo,24)

if __name__=='__main__':unittest.main()
