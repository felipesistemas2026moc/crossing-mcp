"""Private sheet ingest, cel exposure, sound and effects."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory(prefix='crossing-atlas-')
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import filme as f,atlas,planos2d
from roteiro2d import Plano,Efeito


def track(name,path,role='plano'):
    return dict(nome=name,imagem=path,papel=role,grade=[2,1],
                poses=[dict(segundo=0,altura=1),dict(segundo=.5,altura=1,celula=2)])


class Sheets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        target=f.pasta('midia')
        rgb=np.zeros((80,240,3),'uint8')
        rgb[:,:120,0]=230
        rgb[:,120:,2]=240
        Image.fromarray(rgb).save(target/'full.png')
        Image.fromarray(rgb[:,::-1]).save(target/'other.png')
        rgba=np.zeros((80,240,4),'uint8')
        rgba[10:60,40:80]=[20,10,5,255]
        rgba[10:60,170:202]=[20,200,5,255]
        Image.fromarray(rgba).save(target/'actor.png')
        with wave.open(str(target/'test.wav'),'wb') as fp:
            fp.setparams((1,2,16000,16000,'NONE',''))
            fp.writeframes(bytes(32000))

    def options(self):
        return dict(imagem='midia/actor.png',nome='Silhouette',grade=[2,1],margem=1,etiquetas=['leap'])

    def run_sheet(self,**op):
        with patch.object(atlas.tarefas,'iniciar',side_effect=lambda _,cfg:cfg):
            cfg=atlas.registrar_atlas(**op,validar_apenas=False)
        return atlas.executar(cfg,lambda *_:None,lambda:False)

    def test_catalog(self):
        op=self.options()
        self.assertEqual(atlas.registrar_atlas(**op)['tamanho_celula'],[118,78])
        r=self.run_sheet(**op)
        self.assertEqual(r['distintas'],2)
        self.assertEqual(atlas.consultar_atlas('LEAP')['itens'][0]['atlas'],r['atlas'])
        self.assertEqual(atlas.consultar_atlas(atlas=r['atlas'])['grade'],[2,1])
        f.recurso(r['fonte']).write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError,'ALTERADO'):atlas.consultar_atlas(atlas=r['atlas'])

    def test_selection(self):
        op=self.options()
        self.assertEqual(atlas.registrar_atlas(**op,selecionar=[2])['grade_saida'],[1,1])
        r=self.run_sheet(**op,selecionar=[2])
        self.assertEqual((r['grade_origem'], r['grade'],r['celulas']),([2,1],[1,1],1))
        with Image.open(f.recurso(r['fonte'])) as im:
            self.assertEqual(im.size,(118,78))
            self.assertEqual(im.getpixel((55,22))[1],200)
        r=self.run_sheet(**op,selecionar=[2,1])
        with Image.open(f.recurso(r['fonte'])) as im:
            self.assertEqual(im.getpixel((55,22))[1],200)

    def test_selection_validation(self):
        for indices in ([],[0],[-1],[1,1],[True],[3],[2,1,2]):
            with self.assertRaisesRegex(ValueError,'SELECAO'):
                atlas.registrar_atlas(**self.options(),selecionar=indices)

    def test_catalog_pages(self):
        import json
        with tempfile.TemporaryDirectory() as folder:
            # Match filme.pasta even when Windows supplies TEMP as an 8.3 alias.
            root=Path(folder).resolve(strict=True)
            for i in range(101):
                key='%016x'%i
                doc=dict(atlas=key,nome='repertorio',categoria='ator',etiquetas=[],
                         grade=[1,1],fonte='unused',distintas=1,motor='original')
                (root/(key+'.json')).write_text(json.dumps(doc))
            with patch.object(f,'pasta',return_value=root):
                first=atlas.consultar_atlas()
                self.assertEqual((len(first['itens']),first['proximo']),(100,100))
                last=atlas.consultar_atlas(inicio=first['proximo'])
                self.assertEqual(len({r['atlas'] for r in first['itens']+last['itens']}),101)
                self.assertIsNone(last['proximo'])

    def test_isolation(self):
        with self.assertRaisesRegex(ValueError,'ATLAS_ID'):
            atlas.consultar_atlas(atlas='f'*16)

    def test_paper(self):
        tile=np.full((100,80,4),255,'uint8')
        tile[12:87,16:64,:3]=20
        tile[16:44,20:60,:3]=236
        tile[55:,34:45,:3]=255
        a=atlas.matte(tile,'claro')[:,:,3]
        self.assertEqual((int(a[0,0]),int(a[23,34]),int(a[75,40])),(0,255,0))

    def test_black(self):
        tile=np.zeros((100,80,4),'uint8')
        tile[:,:,3]=255
        tile[26:40,:,2]=137
        rgba=atlas.matte(tile,'preto')
        self.assertTrue(rgba[0,0,3]==0 and 110<rgba[35,0,3]<150 and rgba[35,0,2]>250)

    def test_rejections(self):
        with self.assertRaisesRegex(ValueError,'ATLAS_FUNDO'):atlas.registrar_atlas(**self.options(),fundo='inteiro')
        with self.assertRaisesRegex(ValueError,'ATLAS_ALFA'):self.run_sheet(imagem='midia/full.png',nome='x',grade=[2,1])
        with self.assertRaisesRegex(ValueError,'ATLAS_GRADE'):atlas._dim(80,80,[8,8],0,1)
        with patch.dict(os.environ,TRAVESSIA_MODELS=tmp.name):
            with self.assertRaisesRegex(ValueError,'ATLAS_PESO'):atlas.registrar_atlas(**self.options(),escala=2)

    def test_tiles(self):
        class Net:
            def run(self,outputs,feed):
                return [feed['rgb'].repeat(4,axis=2).repeat(4,axis=3)]
        img=np.random.default_rng(71).integers(0,256,(217,216,4),'uint8')
        got=atlas.enhance(Net(),img,2,lambda:False)
        np.testing.assert_array_equal(got,img[:,:,:3].repeat(2,0).repeat(2,1))
        with self.assertRaises(InterruptedError):atlas.enhance(Net(),img,2,lambda:True)

    def test_split(self):
        a=track('a','midia/full.png')
        b=track('b','midia/other.png')
        p=Plano(tipo='anime',duracao=1,tela_dividida=True,camadas=[a,b])
        planos2d.verificar(p)
        stage=planos2d.Palco(p,160,90)
        for t,channel in [(0,0),(.49,0),(.5,2),(.99,2)]:
            image=stage.quadro(t)
            self.assertGreater(image[44,15,channel],210)
            self.assertGreater(image[44,134,2-channel],210)
        result=planos2d.criar_sequencia([p],audio='midia/test.wav',fps=30)
        film=f.abrir(result['projeto'])[0]
        self.assertEqual(film.trilha,'midia/test.wav')
        self.assertEqual(film.tempos()[1],[30])
        self.assertEqual(result['substituicoes'],[])

    def test_wrong_panel_count(self):
        with self.assertRaisesRegex(ValueError,'PLANO_INTEGRAL'):
            Plano(tipo='anime',duracao=1,tela_dividida=True,camadas=[track('a','midia/full.png')])

    def test_contact(self):
        a=track('a','midia/actor.png','ator')
        a['poses'][0].update(sombra=.6,chao=.9)
        p=Plano(tipo='anime',duracao=1,camadas=[a],fundo='midia/full.png',exigencias=['sombra'])
        planos2d.verificar(p)
        stage=planos2d.Palco(p,160,90)
        self.assertLess(int(stage.quadro(0)[81,80].max()),int(stage.quadro(.55)[81,80].max()))

    def test_effects(self):
        blank=np.zeros((90,160,3),'uint8')
        for name in ('penas','folhas','riscos','arco_eletrico','fagulhas','brilho'):
            e=Efeito(tipo=name,inicio=.1,fim=.9,destino=(.76,.8))
            def render(t):return planos2d.efeitos_tela(blank,[e],t,7)
            self.assertFalse(render(.99).any())
            self.assertTrue(render(.36).any(),name)
            self.assertFalse(np.array_equal(render(.36),render(.61)),name)
            np.testing.assert_array_equal(render(.36),render(.36))

if __name__=='__main__':unittest.main()
