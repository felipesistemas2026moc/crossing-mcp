"""Exercise drawings, the actual project path, CPU export and MCP routing."""
from pathlib import Path
import asyncio
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import cv2
import numpy as np
import servidor
import filme as f
import capacidade, midia, montagem, tarefas, tracos


def amostra():
    return f.Tracos(fundo='#000000',camadas=[
        dict(nome='base',preenchimento='#ffc0a0',poses=[
            dict(segundo=0,caminho=[(.1,.45),(.2,.22,.75,.18,.9,.45),(.56,.72)])]),
        dict(nome='pálpebra',tinta='#151525',preenchimento='#ed3041',poses=[
            dict(segundo=0,ate_proxima='linear',caminho=[(.16,.45),(.25,.47,.6,.47,.75,.45)]),
            dict(segundo=.25,ate_proxima='segurar',caminho=[(.16,.45),(.25,.18,.6,.18,.75,.45)]),
            dict(segundo=.375,caminho=[(.1,.38),(.3,.35),(.8,.51)])]),
        dict(nome='brilho',tinta=None,preenchimento='#ffffff',fim=.375,poses=[
            dict(segundo=.25,caminho=[(.38,.33),(.48,.33),(.45,.41)])])])


class Tracos2D(unittest.TestCase):
    def setUp(self):
        work=Path(self.enterContext(tempfile.TemporaryDirectory(prefix='crossing-lines-'))).resolve()
        for mod in (f,midia,montagem,tarefas):
            self.enterContext(patch.object(mod,'HOME',work))

    def test_roteamento(self):
        env=dict(hardware=dict(ram_livre_mib=8000,gpus=[],disco_livre_mib=90000,
                 temporario_livre_mib=90000),vozes=[],whisper=False,colaborador=False)
        for pedido in ['Coreografe uma luta de anime','Anime é desenho em movimento e não modelagem 3D',
                       'Combate com traços de anime sem usar 3D','Luta 2D com sprites',
                       'Hand-drawn fight, no 3D','Create a video of an anime fight','cel animation',
                       'Crie um vídeo de uma luta de anime sem utilizar essas tecnologias 3D']:
            with self.subTest(pedido=pedido):
                r=capacidade.avaliar(pedido,env=env)
                self.assertEqual(['anime'],[e['tipo'] for e in r['etapas']])
                self.assertEqual('animar_tracos',r['execucao']['ferramentas_sugeridas'][0])
                self.assertNotIn('filmar_3d',str(r['etapas']))
        for pedido in ['Luta no 3D','luta 3D em estilo de anime','3D fight','coreografar_3d']:
            self.assertIn('atuacao_3d',capacidade.tipos(pedido))

    def test_desenho_e_tempo(self):
        for w,h in [(640,360),(360,640),(360,360)]:
            a=tracos.Tela(amostra(),w,h)
            inicio,meio,fixo,troca=[a.quadro(t) for t in (0,.125,.25,.375)]
            self.assertFalse(np.array_equal(inicio,meio))
            self.assertFalse(np.array_equal(meio,fixo))
            self.assertTrue(np.array_equal(a.quadro(.32),fixo))
            self.assertTrue(np.array_equal(troca,a.quadro(.4)))
            self.assertEqual(tuple(fixo[int(h*.36),int(w*.44)]),(255,255,255))
            self.assertTrue(fixo[int(h*.4),int(w*.51),0]>190)
            self.assertFalse(np.array_equal(fixo,troca))

    def test_validacao(self):
        for campos in [dict(tinta=None),dict(fim=.1)]:
            with self.assertRaises(ValueError):
                f.Traco(poses=[dict(segundo=.1,caminho=[[0,0],[1,1]])],**campos)
        for pts in [[(0,0),(0,1,1,1,0,0)],[(0,0),(float('nan'),1)],[(1,1),(2,2),(3,3)]]:
            with self.assertRaises(ValueError):
                f.Traco(poses=[dict(segundo=0,caminho=[(0,0),(1,1)]),dict(segundo=1,caminho=pts)])
        with self.assertRaises(ValueError):
            f.Filme(nome='x',cenas=[f.Cena(fonte='@tracos',duracao=1.)])
        with self.assertRaises(ValueError):
            tracos.animar_tracos(f.Tracos(camadas=[dict(poses=[dict(segundo=4,caminho=[(0,0),(1,1)])])]))

    def test_mcp_e_mp4(self):
        self.assertIn('animar_tracos',[tool.name for tool in asyncio.run(servidor.mcp.list_tools())])
        p=tracos.animar_tracos(amostra(),duracao=.5,resolucao='rascunho')
        projeto=f.abrir(p['projeto'])[0]
        self.assertEqual(projeto.cenas[0].tracos,amostra())
        previa=montagem.verificar_previa(projeto)
        saida=montagem.render(projeto,lambda *_:None,lambda:False,reutilizar=False,
                              previa_aprovada=previa['assinatura'])
        c=cv2.VideoCapture(str(f.recurso(saida['fonte'])))
        try:
            self.assertEqual(c.get(cv2.CAP_PROP_FPS),24)
            quadros=[]
            while True:
                ok,im=c.read()
                if not ok:break
                quadros.append(im)
            self.assertEqual(len(quadros),12)
            self.assertEqual(quadros[0].shape,(360,640,3))
            self.assertGreater(np.abs(quadros[0].astype(float)-quadros[6]).mean(),1)
        finally:c.release()


if __name__=='__main__':
    unittest.main(verbosity=2)
