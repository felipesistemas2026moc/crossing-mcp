"""Public integration tests. In-memory ComfyUI transport, real MP4 encoding and decoding."""
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import numpy as np
import autonomia as au
import decupagem_ia as dec
import filme
import neural
import tarefas
import test_foto_neural
import versao
from estabilidade import Estabilidade


class Roteiro(unittest.TestCase):
    cliente=test_foto_neural.Foto.cliente
    atender=test_foto_neural.Foto.atender
    video=test_foto_neural.Foto.video
    setUp=test_foto_neural.Foto.setUp

    def test_roteamento(self):
        for s in ('Anime uma supernova','A star explodes into a supernova'):
            self.assertEqual(au.produzir_autonomo(s,2,validar_apenas=True)['plano']['motor'],'supernova')
        self.assertNotIn('/object_info',self.chamadas)
        r=au.produzir_autonomo('A câmera recua',5,fotos=[self.ref],validar_apenas=True)['plano']
        self.assertEqual(r['motor'],'comfyui')
        self.assertEqual([s['fluxo'] for s in r['tomadas']],['wan-foto-5b']*3)
        self.assertEqual([s['quadros'] for s in r['tomadas']],[49,49,25])
        self.assertEqual([s['continuar'] for s in r['tomadas']],[False,True,True])
        self.assertNotIn('/prompt',self.chamadas)
        self.assertNotIn('/upload/image',self.chamadas)
        with self.assertRaises(ValueError):
            au.produzir_autonomo('Troque o elenco no lugar de outro',2,fotos=[self.ref],validar_apenas=True)

    def test_pedidos_incompativeis(self):
        for opts in (dict(continuar=True),dict(guia=self.ref),dict(ignorar=True),
                     dict(fluxo='desconhecido'),dict(final=self.ref),dict(motor='espaco',pose=self.ref)):
            with self.assertRaises(ValueError):
                dec.produzir_roteiro([dict(segundos=2,acao='stars',**opts)])
        self.devices=[]
        with self.assertRaises(dec.SemFluxo):
            au.produzir_autonomo('A snowy hill',2,motor='comfyui',validar_apenas=True)
        self.assertNotIn('/prompt',self.chamadas)

    def test_controles(self):
        shots=[dict(segundos=2,acao='A leaf',referencia=self.ref,final=self.ref),
               dict(segundos=2,acao='Depth',profundidade=self.ref)]
        with self.assertRaises(ValueError):
            dec.produzir_roteiro(shots+[dict(segundos=1,acao='X',fluxo='unknown')])
        r=dec.produzir_roteiro([shots[0]])['plano']
        self.assertEqual(r['tomadas'][0]['fluxo'],'tooncrafter-512')
        with self.assertRaisesRegex(ValueError,'PLANO_ALTERADO'):
            dec.produzir_roteiro([shots[0]],semente=1,assinatura_esperada=r['assinatura'])
        self.assertNotIn('/upload/image',self.chamadas)

    def test_pipeline(self):
        shots=[dict(segundos=2,acao='A sailboat approaches'),dict(segundos=2,acao='Waves',continuar=True)]
        params=dict(roteiro=shots,qualidade='previa')
        plan=dec.produzir_roteiro(**params)['plano']
        self.assertEqual([t['fluxo'] for t in plan['tomadas']],['wan-texto-5b','wan-foto-5b'])
        self.video(dict(largura=832,altura=480,quadros=49,fps=24))
        with patch.object(tarefas,'iniciar',return_value={'tarefa':'fixture'}) as queue:
            dec.produzir_roteiro(**params,validar_apenas=False,assinatura_esperada=plan['assinatura'])
        op=queue.call_args.args[1]
        result=au.produzir(op,lambda *_:None,lambda:False)
        self.assertEqual(result['video_final']['quadros'],96)
        self.assertEqual(result['revisar'],[1,2])  # solid colour is intentionally flagged
        self.assertEqual(len(list(filme.pasta('gerados').glob('*.mp4'))),1)
        self.assertEqual(self.chamadas.count('/prompt'),2)
        self.assertEqual(self.chamadas.count('/upload/image'),1)
        with patch.dict(os.environ,CROSSING_WAN_SIZE='1280x704'):
            with self.assertRaisesRegex(ValueError,'PLANO_ALTERADO'):
                au.produzir(op,lambda *_:None,lambda:False)
        self.assertEqual(self.chamadas.count('/prompt'),2)

    def test_resolucao(self):
        with patch.dict(os.environ,CROSSING_NATIVE_ALTA='1920x1088',CROSSING_WAN_SIZE='1280x704'):
            self.assertEqual(au._size(720,1280,'alta'),(1088,1920))
            d,_=neural._pedido(dict(fluxo='wan-texto-5b',texto='test'),neural._catalogo())
            self.assertEqual(d['grafo']['6']['inputs']['width'],1280)
        with patch.dict(os.environ,CROSSING_NATIVE_ALTA='4096x4096'):
            with self.assertRaises(ValueError):au._size(1280,720,'alta')

    def test_sessao(self):
        with patch.object(versao,'VERSAO','old'):
            with self.assertRaisesRegex(ValueError,'SESSAO_DESATUALIZADA'):
                tarefas.iniciar('autonomo',{})

    def test_estabilidade(self):
        a=Estabilidade()
        for i in range(5):
            a.registrar(np.eye(2)*(1+i/20),i)
        self.assertFalse(a.alerts)
        a.registrar(np.diag([1.08,1.]),6)
        a.registrar(np.diag([.91,1.]),7)
        self.assertEqual(a.alerts,[7])

    def test_guias(self):
        self.video(dict(largura=320,altura=192,quadros=73,fps=24))
        for name,field,ref,duration in [('wan-vace-1_3b','guia',self.ref,3),
                                        ('wan-animate-14b','pose',self.ref,3),
                                        ('controlnet-profundidade','profundidade',None,2),
                                        ('controlnet-pose','pose',None,2)]:
            p=dict(acao='A jump',segundos=duration,referencia=ref,**{field:'midia/guia.mp4'})
            plan=dec.produzir_roteiro([p])['plano']
            self.assertEqual(plan['tomadas'][0]['fluxo'],name)
        self.assertNotIn('/prompt',self.chamadas)
        self.assertNotIn('/upload/image',self.chamadas)

    def test_tunel(self):
        from exemplos.gpu_tunnel import command
        cmd=command('gpu-box',8188,'/tmp/example.sock')
        self.assertIn('StrictHostKeyChecking=yes',cmd)
        self.assertIn('/tmp/example.sock:127.0.0.1:8188',cmd)
        for alias in ('-F','x y','http://example.org','name@host'):
            with self.assertRaises(ValueError):
                command(alias,8188,'/tmp/example.sock')


if __name__=='__main__':
    unittest.main()
