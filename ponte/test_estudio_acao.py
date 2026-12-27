"""Regressões de direção, remontagem e pós-produção em CPU, sem pesos externos."""
from pathlib import Path
import asyncio, base64, os, subprocess, sys, tempfile, unittest

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
tmp=tempfile.TemporaryDirectory()
os.environ['TRAVESSIA_MCP_HOME']=tmp.name
import acabamento_acao as acabamento, coreografia, duelo, estudio_acao as e
import filme as f, fotografia, intercambio, midia, servidor as s


class Estudio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pose=e.poses_duelo(fps=12)['fonte']
        cls.video=f.pasta('midia')/'teste.mp4'
        subprocess.run([midia.EXE,'-loglevel','error','-f','lavfi','-i','testsrc2=size=160x96:rate=24:duration=0.5',
                        '-f','lavfi','-i','anullsrc=r=44100:cl=mono:d=0.5','-c:v','libx264','-threads','1',
                        '-pix_fmt','yuv420p','-c:a','aac',str(cls.video)],check=True,timeout=20)

    def test_ferramentas(self):
        nomes={t.name for t in asyncio.run(s.mcp.list_tools())}
        self.assertFalse(set('recursos_acao poses_duelo importar_poses capturar_movimento montar_poses animar_poses planejar_3d estilizar_video finalizar_movimento'.split())-nomes)

    def test_tempo(self):
        cfg=f.DirecaoAcao(hitstop=3)
        for t in duelo.CONTATOS:
            self.assertEqual([fotografia.relogio(t+n/60,None,cfg) for n in range(3)],[t]*3)
            self.assertGreater(fotografia.relogio(t+4/60,None,cfg),t)
            self.assertAlmostEqual(fotografia.relogio(t+.25,None,cfg),t+.25)
        self.assertRaises(ValueError,f.DirecaoAcao,hitstop=5)
        self.assertRaises(ValueError,f.DirecaoAcao,tomadas=[dict(segundo=1),dict(segundo=1)])

    def test_corte_explicito(self):
        planos=[f.Tomada(segundo=0,x=-.1),f.Tomada(segundo=.5,x=.25,corte=True)]
        self.assertEqual(fotografia.chaves(planos,.49,lambda q:(q.x,)),(-.1,))
        self.assertEqual(fotografia.chaves(planos,.5,lambda q:(q.x,)),(.25,))

    def test_camadas(self):
        jpg=set()
        for canal in ('final','hana','vesper','mascara','efeitos','fundo','atores'):
            projeto=s.criar_duelo(usar_padrao=True,direcao=f.DirecaoAcao(passe=canal,impacto_pb=True),resolucao='rascunho')
            jpg.add(s.previa(projeto['projeto'],duelo.CONTATOS[0]).data)
        self.assertEqual(len(jpg),7)

    def test_montagem(self):
        p=self.pose
        seq=coreografia.ler(p)[3]
        self.assertEqual(seq.shape,(108,2,18,3))
        cortes=[coreografia.Trecho(poses=p,fim=1,espelhar=True,trocar_atores=True),
                coreografia.Trecho(poses=p,inicio=1,fim=2,velocidade=2,reverso=True,fusao=.25)]
        novo=e.montar_poses(cortes,24)
        self.assertEqual(novo['quadros'],30)
        quadros=coreografia.ler(novo['fonte'])[3]
        self.assertAlmostEqual(quadros[0,0,1,0],1-seq[0,1,1,0],places=4)
        imagens=set()
        for canal in ('esqueleto','final','mascara'):
            r=e.animar_poses(novo['fonte'],elenco=('hana','vesper'),resolucao='rascunho',passe=canal)
            self.assertEqual(r['atores'],2)
            imagens.add(s.previa(r['projeto'],.25).data)
        self.assertEqual(len(imagens),3)
        self.assertRaises(ValueError,e.montar_poses,[cortes[1]])

    def test_guia(self):
        for p,tipo in ((self.video,'video'),(f.recurso(self.pose,('.json',)),'poses')):
            r=intercambio.importar_midia(base64.b64encode(p.read_bytes()).decode(),tipo)
            if tipo=='poses':
                self.assertEqual(e.importar_poses(r['fonte'])['quadros'],108)
            else:
                self.assertFalse(midia.sondar(f.recurso(r['fonte']))['audio'])
        self.assertRaises(ValueError,intercambio.importar_midia,'e30=','poses')

    def test_corte_e_pausa(self):
        a=np.zeros((64,96,3),np.uint8)
        self.assertEqual(acabamento.campos(a,a)[1],'pausa')
        self.assertEqual(acabamento.campos(a,255-a)[1],'corte')

    def test_intervalos_inseguros(self):
        from unittest.mock import patch
        op=dict(video='midia/teste.mp4',fps=48,desfoque=0,preservar=[.25],motor='rife')
        with patch('rife3d.carregar') as carregar, patch.object(acabamento,'campos',return_value=((), 'fluxo')), \
                patch.object(acabamento,'risco_distorcao',return_value=(.34,.42)):
            r=acabamento.executar(op,lambda *_:None,lambda:False)
            carregar.return_value.quadro.assert_not_called()
        self.assertEqual((r['quadros'],r['inferencias'],r['pares']['distorcao']),(24,0,9))
        self.assertEqual([p['apos_quadro'] for p in r['revisar_poses']],[0,1,2,3,4,7,8,9,10])
        self.assertAlmostEqual(r['revisar_poses'][0]['segundo'],.5/24,places=5)
        self.assertTrue(r['com_audio'])

    def test_fluidez(self):
        op=dict(video='midia/teste.mp4',fps=60,desfoque=.25,preservar=[.25])
        r=acabamento.executar(op,lambda *_:None,lambda:False)
        self.assertEqual(r['quadros'],30)
        self.assertGreater(r['pares']['protegido'],0)
        self.assertTrue(midia.sondar(f.recurso(r['fonte']))['audio'])
        self.assertRaises(InterruptedError,acabamento.executar,op,lambda *_:None,lambda:True)


if __name__=='__main__':
    unittest.main()
