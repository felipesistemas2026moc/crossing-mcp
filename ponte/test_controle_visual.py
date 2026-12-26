"""Exercita o MP4 real, o render por ator e a barreira antes da publicação."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import numpy as np
import captura3d, controle_visual as controle, encenacao3d as palco, filme, midia, objetiva3d


class Isolado(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(prefix='crossing-visual-')
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name).resolve()
        for modulo in (filme,midia):
            troca = patch.object(modulo,'HOME',self.raiz)
            troca.start()
            self.addCleanup(troca.stop)


class Video(Isolado):
    def gerar(self,cores,fps=24):
        path = filme.pasta('midia')/'cores.mp4'
        quadros = np.broadcast_to(np.array(cores,np.uint8)[:,None,None,:],(len(cores),64,96,3))
        cmd = [midia.EXE,'-hide_banner','-v','error','-f','rawvideo','-pix_fmt','rgb24',
               '-s','96x64','-framerate',str(fps),'-i','pipe:0','-c:v','libx264',
               '-threads','1','-pix_fmt','yuv420p',str(path)]
        subprocess.run(cmd,input=quadros.tobytes(),check=True,timeout=15,creationflags=midia.FLAGS)
        return path

    def test_corte_e_cor(self):
        path = self.gerar([(235,60,60)]*12+[(20,35,220)]*12)
        bruto = controle.video(path)
        self.assertFalse(bruto['erros'],bruto)
        m = bruto['metricas']
        self.assertEqual((m['amostras'],m['pares']),(24,23))
        self.assertEqual(m['ocorrencias']['troca_cor']['segundos'],[.5])
        corte = controle.video('midia/cores.mp4',[.5])
        self.assertFalse(corte['erros'],corte)
        self.assertEqual(corte['metricas']['cortes_descontados'],1)
        self.assertNotIn('troca_cor',corte['metricas']['ocorrencias'])
        json.dumps(corte,allow_nan=False)

    def test_pulso_pausa_e_fade_sao_avisos(self):
        path = self.gerar([(0,0,0)]*5+[(255,255,255)]+[(0,0,0)]*6)
        rel = controle.video(path)
        self.assertFalse(rel['erros'],rel)
        self.assertTrue(rel['alertas'])
        m = rel['metricas']
        self.assertEqual(m['pares_quase_iguais'],9)
        self.assertEqual(m['ocorrencias']['pulso']['total'],1)
        self.assertEqual(m['ocorrencias']['escuro']['total'],11)
        self.assertEqual(m['ocorrencias']['claro']['total'],1)
        self.assertNotIn('pulso',controle.video(path,[5/24])['metricas']['ocorrencias'])

    def test_limite_distribuido(self):
        path = self.gerar([(i//4+55,90,145) for i in range(600)],60)
        rel = controle.video(path)
        self.assertFalse(rel['erros'],rel)
        m = rel['metricas']
        self.assertEqual((m['amostras'],m['pares']),(96,88))
        self.assertGreater(m['janelas_s'][-1][-1],9.95)
        self.assertNotIn('troca_cor',m['ocorrencias'])

    def test_tempo_fracionario(self):
        path = self.gerar([(30,70,230)]*24+[(215,180,20)]*13,'24000/1001')
        rel = controle.video(path,[1.001])
        self.assertFalse(rel['erros'],rel)
        m = rel['metricas']
        self.assertEqual((m['amostras'],m['pares'],m['cortes_descontados']),(37,35,1))
        self.assertNotIn('troca_cor',m['ocorrencias'])

    def test_timeout_depois_da_primeira_janela(self):
        path = self.gerar([(90,90,90)]*24)
        ler = controle._janela
        def primeira(fonte,inicio,prazo):
            if inicio:
                raise TimeoutError
            return ler(fonte,inicio,prazo)
        with patch.object(controle,'_janela',side_effect=primeira):
            rel = controle.video(path)
        self.assertFalse(rel['erros'])
        self.assertEqual(rel['metricas']['amostras'],12)
        self.assertIn('parcial',rel['alertas'][0])

    def test_invalidos(self):
        path = self.raiz/'ruim.mp4'
        path.write_bytes(b'arquivo quebrado')
        for nome in (path,'https://exemplo.invalid/v.mp4','../algo.mp4','midia/a.m3u8'):
            with self.subTest(nome=nome):
                rel = controle.video(nome)
                self.assertTrue(rel['erros'])
                json.dumps(rel,allow_nan=False)
        path.write_bytes(b'\x00\x00\x00\x18ftypisom'+b'\x00'*128)
        self.assertTrue(controle.video(path)['erros'])
        with patch.object(controle,'_janela') as leitor:
            self.assertTrue(controle.video(path,[float('nan')])['erros'])
            leitor.assert_not_called()


class Atores(Isolado):
    def setUp(self):
        super().setUp()
        self.path = palco.coreografar_3d([palco.Golpe(segundo=.8,acao='jab',ator=0)],24)['fonte']
        self.data = captura3d.importar(self.path)
        self.camara = objetiva3d.Camera(320,180,np.array([0,1,0]),5.6,0,0,0,39)
        self.img = np.zeros((180,320,3),np.uint8)

    def config(self,fim):
        with patch.object(palco.tarefas,'iniciar',side_effect=lambda tipo,op:op):
            return palco.filmar_3d(self.path,resolucao='rascunho',inicio=1,fim=fim)

    def test_degenerado_antes_de_codificar(self):
        pessoa = self.data['quadros'][2][1]
        pessoa['elbow_l'] = pessoa['shoulder_l']
        with patch('bloqueio._encoder') as encoder:
            with self.assertRaisesRegex(ValueError,'Ator 1, quadro 2'):
                palco._render(self.config(4),self.data,lambda *a:None,lambda:False)
            encoder.assert_not_called()
        controle.Cena3D(self.data,3,6,[])

    def test_oclusao_e_troca_de_figurino(self):
        self.data['quadros'][1][1]['wrist_l'][1] += .5
        c = controle.Cena3D(self.data,0,3,[])
        v = np.eye(3)
        t = np.array([[0,1,2]])
        mesh = (v,t,np.array([0xff0000]))
        for i in range(3):
            c.malhas([mesh,mesh if i==0 else (v,t,np.array([0x00ff00]))])
            c.quadro(self.camara,[True,False],self.img)
        with patch.object(controle,'video',return_value=dict(erros=[],alertas=[],metricas={})):
            rel = c.finalizar(self.raiz/'teste.mp4',[])
        self.assertTrue(rel['alertas'])
        self.assertFalse(rel['erros'])
        a,b = rel['metricas']['atores']
        self.assertEqual((a['quadros_visiveis'],b['quadros_visiveis']),(3,0))
        self.assertEqual(b['maior_ausencia_s'],.125)
        self.assertEqual(b['ocorrencias']['figurino']['total'],2)
        self.assertIn('proporcoes',b['ocorrencias'])
        json.dumps(rel,allow_nan=False)

    def test_ausencia_total_e_malha_invalida(self):
        c = controle.Cena3D(self.data,0,1,[])
        malha = np.eye(3),np.array([[0,1,9]]),np.array([0])
        with self.assertRaisesRegex(ValueError,'Malha'):
            c.malhas([malha,malha])
        c.quadro(self.camara,[False,False],self.img)
        with self.assertRaisesRegex(ValueError,'nenhum personagem'):
            c.finalizar(self.raiz/'teste.mp4',[])

    def test_estabilidade_desconta_cortes(self):
        outra = objetiva3d.Camera(320,180,np.array([0,1,0]),5.6,0,0,0,39)
        outra.offset[0] += 66
        for cortes in ([],[1/24]):
            c = controle.Cena3D(self.data,0,2,cortes)
            c.quadro(self.camara,[True,True],self.img)
            c.quadro(outra,[True,True],self.img)
            for ator in c.atores:
                self.assertEqual('salto_projetado' in ator['ocorrencias'],not cortes)

    def test_enquadramento_e_resolucao(self):
        c = controle.Cena3D(self.data,0,1,[],(320,180))
        self.camara.offset[1] -= 140
        c.quadro(self.camara,[True,True],self.img)
        for ator in c.atores:
            self.assertIn('cabeca_fora',ator['ocorrencias'])
        with patch.object(controle,'video',return_value=dict(erros=[],alertas=[],
                          metricas=dict(largura=640,altura=360))):
            with self.assertRaisesRegex(ValueError,'resolução'):
                c.finalizar(self.raiz/'outra.mp4',[])

    def test_temporario_com_alias(self):
        from contextlib import contextmanager
        criar=tempfile.TemporaryDirectory
        @contextmanager
        def alias(*args,**kwargs):
            with criar(*args,**kwargs) as d:
                atalho=Path(d)/'alias'
                atalho.mkdir()
                yield str(atalho/'..')
        with patch.object(palco.tempfile,'TemporaryDirectory',alias):
            r=palco.executar('filmagem3d',self.config(4),lambda *a:None,lambda:False)
        self.assertFalse(r['controle_visual']['erros'])
        self.assertTrue(filme.recurso(r['fonte']).is_file())

    def test_publicacao_somente_apos_exame(self):
        with patch.object(controle,'video',return_value=dict(erros=['MP4 ilegível'],alertas=[],metricas={})), \
                patch.object(midia,'publicar') as publicar:
            with self.assertRaisesRegex(ValueError,'MP4 ilegível'):
                palco.executar('filmagem3d',self.config(2),lambda *a:None,lambda:False)
            publicar.assert_not_called()
        saida = palco.executar('filmagem3d',self.config(4),lambda *a:None,lambda:False)
        rel = saida['controle_visual']
        self.assertFalse(rel['erros'])
        self.assertEqual(rel['metricas']['video']['amostras'],3)
        self.assertEqual([a['quadros_visiveis'] for a in rel['metricas']['atores']],[3,3])
        self.assertTrue(filme.recurso(saida['fonte']).is_file())
        json.dumps(saida,allow_nan=False)


if __name__=='__main__':
    unittest.main(verbosity=2)
