"""Integração do elenco sem rede, em biblioteca temporária."""
import base64
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np
from PIL import Image,ImageDraw

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory(prefix='crossing-elenco-')
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import servidor as s,filme as f,duelo,elenco2d,redesenho,sonoplastia,esqueleto


def img(cor,n=3):
    im=Image.new('RGBA',(n*100,n*120))
    p=ImageDraw.Draw(im)
    for i in range(n*n):
        x=i%n*100+38
        y=i//n*120+8
        p.ellipse((x-19,y,x+20,y+30),fill=cor)
        p.rectangle((x-20,y+26,x+22+i*2,y+100),fill=cor)
    b=io.BytesIO()
    im.save(b,format='PNG')
    return s.importar_midia(base64.b64encode(b.getvalue()).decode(),'imagem')['fonte']


def ficha(nome,cor):
    return f.Lutador(nome=nome,imagem=img(cor),grade=(3,3),sequencia='combate')


class Elenco(unittest.TestCase):
    def setUp(self):
        self.par=[ficha('A','#fd1f10'),ficha('B','#0ee209')]

    def test_sem_substitutos(self):
        antes=list(f.pasta('projetos').iterdir())
        with patch.object(s,'exportar') as exportar:
            for args in ({},{'personagens':self.par[:1]},{'usar_padrao':True,'personagens':self.par},
                         {'personagens':[self.par[0],self.par[0].model_copy(update={'nome':'B'})]}):
                with self.assertRaisesRegex(ValueError,'ELENCO_'):s.criar_duelo(**args,renderizar=True)
            exportar.assert_not_called()
        with self.assertRaisesRegex(ValueError,'ELENCO_'):
            f.Filme(nome='teste',cenas=[dict(fonte='@duelo',duracao=9)])
        self.assertEqual(antes,list(f.pasta('projetos').iterdir()))
        self.assertEqual([],s.preparar_duelo()['atores'])
        self.assertEqual(['A','B'],s.preparar_duelo(personagens=['A','B'])['atores'])

    def test_arte_invalida(self):
        for cor in ((0,0,0,0),(254,12,34,255)):
            Image.new('RGBA',(110,180),cor).save(f.pasta('midia')/'a.png')
            self.par[0]=f.Lutador(nome='C',imagem='midia/a.png')
            with self.assertRaisesRegex(ValueError,'ELENCO_INVALIDO'):s.criar_duelo(personagens=self.par)
        self.par[0]=f.Lutador(nome='X',imagem='midia/../x.png')
        with self.assertRaisesRegex(ValueError,'ELENCO_INVALIDO'):s.criar_duelo(personagens=self.par)

    def test_midia_inalterada(self):
        r=s.criar_duelo(personagens=self.par)
        self.assertEqual(r['atores'],['A','B'])
        self.assertFalse(r['substituicoes'])
        f.recurso(self.par[0].imagem).write_bytes(f.recurso(self.par[1].imagem).read_bytes())
        with self.assertRaisesRegex(ValueError,'arte mudou'):f.abrir(r['projeto'])

    def test_quadro_usa_as_duas_artes(self):
        d=elenco2d.validar_elenco(self.par)
        self.assertEqual([a['metodo'] for a in d['atores']],['grade','grade'])
        r=s.criar_duelo(personagens=self.par,direcao=f.DirecaoAcao(passe='atores'))
        c=f.abrir(r['projeto'])[0].cenas[0]
        palco=duelo.Duelo(480,270,c)
        with patch('corpo_acao.desenhar',side_effect=AssertionError),patch('vesper.desenhar',side_effect=AssertionError):
            a=palco.quadro(1.68)
        self.assertGreater(np.count_nonzero((a[:,:,0]>200)&(a[:,:,1]<70)),500)
        self.assertGreater(np.count_nonzero((a[:,:,1]>180)&(a[:,:,0]<70)),500)
        self.assertEqual({palco.artes[0].selecionar(t/60)[0] for t in range(540)},set(range(9)))

    def test_juntas_e_guia(self):
        j=[(.5,.1),(.5,.25),(.38,.25),(.26,.4),(.14,.51),(.62,.25),(.74,.4),(.86,.51),
           (.43,.5),(.39,.69),(.35,.91),(.57,.5),(.61,.69),(.65,.91)]+[(.5,.1)]*4
        im=Image.new('RGBA',(240,320))
        b=ImageDraw.Draw(im)
        for i,k in ((1,0),(1,2),(1,5),(1,8),(1,11),(2,3),(3,4),(5,6),(6,7),(8,9),(9,10),(11,12),(12,13),(8,11)):
            b.line([(int(j[a][0]*240),int(j[a][1]*320)) for a in (i,k)],fill='#39acec',width=26)
        im.save(f.pasta('midia')/'a.png')
        self.par[0]=f.Lutador(nome='C',imagem='midia/a.png',juntas=j)
        r=elenco2d.Arte(self.par[0])
        for t in (0.,.81,1.68,3.08,4.72,6.12):
            q=r.adaptar(duelo.ator(t,1,480,(0,180,210)))[0]
            p=r.rig.p
            for i,k in ((1,0),(2,3),(3,4),(5,6),(6,7),(8,9),(9,10),(11,12),(12,13)):
                self.assertAlmostEqual(esqueleto.tam(q[i]-q[k]),esqueleto.tam(p[i]-p[k]),places=4)
        guia=s.estudio_acao.poses_duelo(fps=12)['fonte']
        projeto=s.estudio_acao.animar_poses(guia,personagens=self.par,resolucao='rascunho')
        self.assertTrue(s.previa(projeto['projeto'],1.5).data)
        with self.assertRaisesRegex(ValueError,'ELENCO_INCOMPLETO'):
            s.estudio_acao.animar_poses(guia,personagens=self.par[:1])

    def test_mascara_sincrona(self):
        p=s.criar_duelo(personagens=self.par,resolucao='rascunho',direcao=f.DirecaoAcao())
        cfg={'proteger_elenco':p['projeto']}
        info=dict(largura=640,altura=360,duracao=9)
        aplicar=redesenho._protecao(cfg,info,540,60)
        antes=np.full((360,640,3),12,np.uint8)
        final=aplicar(101,antes,np.full_like(antes,205))
        self.assertTrue(np.any(final==12) and np.any(final==205))
        with self.assertRaisesRegex(ValueError,'ELENCO_TEMPO'):redesenho._protecao(cfg,info,540,30)

    def test_som(self):
        fontes=[]
        for i in range(2):
            a=f.pasta('midia')/f'ruido{i}.wav'
            with wave.open(str(a),'wb') as w:
                w.setparams((1,2,12000,0,'NONE','NONE'))
                w.writeframes(np.random.default_rng(i).integers(-5000,5000,1800,dtype='<i2').tobytes())
            fontes.append('midia/'+a.name)
        with self.assertRaisesRegex(ValueError,'SOM_REPETIDO'):
            sonoplastia.sonorizar_duelo([fontes[0]]*2,fontes,fontes)
        r=sonoplastia.sonorizar_duelo(fontes,fontes,fontes,detritos=fontes)
        self.assertEqual(tuple(e['instante'] for e in r['marcas'] if e['camada']=='contato'),duelo.CONTATOS)
        with wave.open(str(f.recurso(r['fonte'],f.AUDIOS))) as w:
            self.assertEqual((w.getnchannels(),w.getnframes()),(2,9*48000))


if __name__=='__main__':
    unittest.main()
