"""Composição por passe, vínculo de auditoria e continuidade temporal."""
from pathlib import Path
import sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import numpy as np
from PIL import Image,ImageDraw
import coreografia,filme as f,planos2d as p,repertorio as r,qualidade_anime as qa
import test_repertorio as fixture
import vida_anime as va
from roteiro2d import VidaAnime,Plano

class Testes(unittest.TestCase):
    def setUp(self):
        data=fixture.Repertorio()
        data.setUp()
        self.addCleanup(data.doCleanups)
        self.data=data
        self.img=np.random.default_rng(7).integers(0,240,(180,320,3),np.uint8)
        Image.fromarray(self.img).save(f.pasta('midia')/'noite.png')
        self.clima=dict(chuva=.4,vento=.7,folhas=.6,luz=.4,vegetacao_ate=.4,reflexo=.6)

    def test_fase_e_seek(self):
        def frame(tempo,fase):
            v=va.Ambiente(VidaAnime(**self.clima,fase=fase),320,180,45)
            rgb=self.img.copy()
            v.fundo(rgb,tempo)
            v.frente(rgb,tempo)
            return rgb
        self.assertTrue(np.array_equal(frame(1.5,0),frame(.25,1.25)))
        self.assertFalse(np.array_equal(frame(1.5,0),frame(1.4,0)))

    def test_agua_e_vento_separados(self):
        v=va.Ambiente(VidaAnime(vento=.75,vegetacao_ate=.4,reflexo=.8),320,180,2)
        rgb=self.img.copy()
        v.fundo(rgb,.7)
        self.assertTrue(np.array_equal(rgb[80:120],self.img[80:120]))
        for rows in (slice(0,55),slice(150,180)):
            self.assertFalse(np.array_equal(rgb[rows],self.img[rows]))

    def test_impactos(self):
        for tipo in ('agua','poeira','luz'):
            p=VidaAnime(impactos=[dict(tipo=tipo,ponto=[.5,.72],segundo=.5)])
            v=va.Ambiente(p,320,180,92)
            for t,igual in ((.4,True),(.67,False),(1.5,True)):
                rgb=self.img.copy()
                v.fundo(rgb,t)
                v.frente(rgb,t)
                self.assertEqual(np.array_equal(rgb,self.img),igual)

    def test_plano(self):
        im=Image.new('RGBA',(64,64))
        ImageDraw.Draw(im).ellipse((10,10,54,54),fill='#fe1010')
        im.save(f.pasta('midia')/'bola.png')
        layer=dict(nome='bola',imagem='midia/bola.png',poses=[
            dict(segundo=0,centro=[.3,.5]),dict(segundo=.8,centro=[.7,.5])])
        data=dict(tipo='anime',duracao=1,fundo='midia/noite.png',camadas=[layer])
        with self.assertRaises(ValueError):Plano(**data,ambiente_anime={})
        a=p.Palco(Plano(**data),320,180).quadro(.4)
        b=p.Palco(Plano(**data,ambiente_anime=dict(luz=1)),320,180).quadro(.4)
        self.assertTrue(np.array_equal(a[90,160],b[90,160]))
        self.assertGreater(int(np.abs(a.astype(float)-b).sum()),100)

    def test_revisao_e_atores(self):
        op=self.data.opcoes(2)
        key=r.aplicar_movimento(**op,validar_apenas=False)['projeto']
        self.assertNotIn('projeto',va.animar_ambiente(key,1,self.clima))
        with self.assertRaises(ValueError):
            va.animar_ambiente(key,1,dict(impactos=[dict(ponto=[.1,.4],segundo=1)]))
        rev=va.animar_ambiente(key,1,self.clima,False)['projeto']
        film=f.abrir(rev)[0]
        self.assertIsNone(f.abrir(key)[0].cenas[0].ambiente_anime)
        motion=coreografia.Movimento(320,180,film.cenas[0])
        self.assertFalse(np.array_equal(motion.quadro(.1),motion.quadro(.3)))
        task=f.uid()
        actor=dict(plano=1,nome='Azul',marcas=[dict(segundo=0,caixa=[.1,.1,.3,.8])])
        doc=dict(tipo='render',estado='concluida',rascunho=True,resultado=dict(
            projeto=rev,fonte='exportados/test.mp4',controle_visual=dict(assinatura='a'*64)))
        with patch('tarefas.consultar',return_value=doc),patch('tarefas.iniciar') as send,patch.object(
                qa,'auditar_anime',return_value=dict(liberar_final=True,quadros=12,fps=24)) as audit:
            with self.assertRaises(ValueError):qa.exportar_anime_revisado(key,task,[actor])
            with self.assertRaises(ValueError):qa.exportar_anime_revisado(rev,task,[actor],[1])
            self.assertFalse(qa.exportar_anime_revisado(rev,task,[actor],None,False,True)['liberar_final'])
            pair=[actor,dict(actor,nome='Ouro')]
            self.assertFalse(qa.exportar_anime_revisado(rev,task,pair)['liberar_final'])
            audit.return_value.update(liberar_final=False)
            self.assertFalse(qa.exportar_anime_revisado(rev,task,pair,None,False,True)['enfileirado'])
            send.assert_not_called()
            audit.return_value.update(liberar_final=True)
            self.assertTrue(qa.exportar_anime_revisado(rev,task,pair,None,False,True)['enfileirado'])
            send.assert_called_once()
            self.assertEqual(send.call_args.args[1]['assinatura_rascunho'],'a'*64)

if __name__=='__main__':unittest.main()
