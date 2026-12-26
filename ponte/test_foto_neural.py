"""Foto para vídeo e seleção de hardware. Nenhuma GPU, rede ou peso externo."""
from pathlib import Path
import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]
import httpx
from PIL import Image
import acelerador
import neural
import test_neural as apoio
import wan


def computador():
    return dict(sistema='Linux',arquitetura='x86_64',ram_mib=32000,ram_livre_mib=22000,
                disco_livre_mib=80000,temporario_livre_mib=30000,
                gpus=[dict(id=0,nome='GPU A',fabricante='NVIDIA',vram_mib=24576,livre_mib=1000,
                           arquitetura='8.9',driver='575.22'),
                      dict(id=1,nome='GPU B',fabricante='NVIDIA',vram_mib=12288,livre_mib=10000,
                           arquitetura='12.0',driver='580.10')])


class Foto(unittest.TestCase):
    cliente=apoio.Neural.cliente
    atender=apoio.Neural.atender
    video=apoio.Neural.video
    executar=apoio.Neural.executar

    def setUp(self):
        apoio.Neural.setUp(self)
        self.ref='midia/ref.png'
        simulado=patch.object(acelerador,'preparacao_local',return_value={})
        simulado.start()
        self.addCleanup(simulado.stop)

    def test_svd_movimento_e_vertical(self):
        Image.new('RGB',(100,200),'#e7cc30').save(self.m/'ref.png')
        op=dict(referencia=self.ref,movimento=.75)
        r=neural.recomendar(**op)
        self.assertEqual(r['recomendado'],'svd-xt')
        self.assertEqual(r['imagem']['formato'],'vertical')
        self.assertNotIn('/upload/image',self.chamadas)
        self.video(r['recomendacoes'][0])
        res=self.executar(dict(op,fluxo=r['recomendado']))
        self.assertEqual((res['largura'],res['altura'],res['quadros']),(576,1024,25))
        self.assertEqual(res['motion_bucket_id'],190)
        self.assertEqual(self.grafo['3']['inputs']['motion_bucket_id'],190)
        self.assertEqual(self.grafo['3']['inputs']['init_image'],['2',0])
        self.assertEqual(self.grafo['2']['inputs']['image'],self.nomes[0])

    def test_wan_com_texto(self):
        dados=neural.recomendar(referencia=self.ref,texto='A câmera recua')
        self.assertEqual(dados['recomendado'],'wan-foto-5b')
        d,_=neural._pedido(dict(fluxo=dados['recomendado'],texto='A câmera recua',referencia=self.ref),
                           neural._catalogo())
        self.assertEqual(d['grafo']['6']['inputs']['start_image'],['12',0])
        self.assertEqual(d['grafo']['6']['inputs']['length'],49)
        self.assertEqual(d['grafo']['4']['inputs']['text'],'A câmera recua')
        self.assertFalse(neural.recomendar(referencia=self.ref,texto='Gelo',movimento=.1)['recomendado'])

    def test_sem_descarte_de_midia(self):
        r=neural.recomendar(referencia=self.ref,final=self.ref)
        self.assertEqual(r['recomendado'],'tooncrafter-512')
        self.assertEqual(neural.recomendar(texto='panorâmica para a direita')['recomendado'],'cameractrl-pan')
        self.devices=[dict(type='cuda',name='Pequena',vram_total=4*1024**3)]*3
        trial=neural.recomendar(referencia=self.ref)
        self.assertFalse(trial['recomendado'])
        self.assertEqual(trial['experimental'],'svd-xt')
        self.assertNotIn('/prompt',self.chamadas)

    def test_controles_invalidos(self):
        for valor in (-.1,1.5,float('inf'),float('nan'),True,'fraco'):
            with self.assertRaises(ValueError):
                self.executar(dict(fluxo='svd-xt',movimento=valor,referencia=self.ref))
        with self.assertRaises(ValueError):
            self.executar(dict(fluxo='wan-foto-5b',movimento=.3,referencia=self.ref))
        with self.assertRaises(ValueError):
            neural.recomendar(referencia='https://example.org/imagem.png')
        self.assertFalse(self.chamadas)

    def test_combo_v3_e_codec(self):
        def resposta(req):
            classe=req.url.path.split('/')[-1]
            no=self.info[classe]
            if classe in wan.PESOS:
                campo,nome=wan.PESOS[classe]
                no['input']['required'][campo]=['COMBO',{'options':[nome]}]
            if classe=='SaveVideo':
                no['input']['required']['format']=['COMFY_DYNAMICCOMBO_V3',{}]
            return httpx.Response(200,json={classe:no})
        with httpx.Client(transport=httpx.MockTransport(resposta),base_url='http://127.0.0.1:8188') as http:
            d=wan.checar(http)
            self.assertTrue(d['disponivel'])
            self.assertTrue(d['savevideo_dinamico'])


class Hardware(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='crossing-local-')
        self.addCleanup(tmp.cleanup)
        self.raiz=Path(tmp.name).resolve()
        self.base=self.raiz/'modelos oficiais'
        self.arq=self.base/'diffusion_models'/'exemplo.safetensors'
        self.arq.parent.mkdir(mode=0o700,parents=True)
        self.arq.write_bytes(b'peso artificial')
        sha=hashlib.sha256(self.arq.read_bytes()).hexdigest()
        self.componentes=[('repo','diffusion_models',self.arq.name,self.arq.stat().st_size,sha)]
        for p in (patch.object(acelerador,'RAIZ',self.raiz/'motor'),
                  patch.object(acelerador,'PESOS',self.componentes),
                  patch.object(acelerador.sys,'version_info',(3,12,0)),
                  patch.object(acelerador.shutil,'disk_usage',return_value=type('Disco',(),{'free':80*1024**3})),
                  patch.dict(os.environ,{'CROSSING_MODELOS_COMFY':str(self.base),'CROSSING_ATIVAR_LOCAL':'1'})):
            p.start()
            self.addCleanup(p.stop)

    def instalar_simulado(self):
        root=acelerador.RAIZ/('cu128-'+acelerador.VERSAO)
        (root/'bin').mkdir(parents=True)
        (root/'ok').touch()
        (root/'bin/python').touch()
        codigo=acelerador.RAIZ/('ComfyUI-'+acelerador.VERSAO)
        codigo.mkdir()
        (codigo/'main.py').touch()

    def test_selecao_e_memoria(self):
        hw=computador()
        d=acelerador.diagnostico(hw)
        self.assertTrue(d['apto'],d)
        self.assertEqual(d['indice'],'1')
        self.assertEqual(d['pesos_pendentes_bytes'],0)
        hw['gpus'][1].update(arquitetura='12.1')
        self.assertEqual(acelerador.diagnostico(hw)['backend'],'cu130')
        hw['gpus'][1]['livre_mib']=15
        self.assertFalse(acelerador.diagnostico(hw)['apto'])

    def test_opt_in_e_pesos(self):
        h=computador()
        def perfil():
            return acelerador.preparacao_local(h)['wan-foto-5b']
        self.assertFalse(perfil()['apto'])
        os.environ['CROSSING_ATIVAR_LOCAL']='pacotes'
        self.assertTrue(perfil()['instala_dependencias'])
        self.assertFalse(perfil()['baixa_pesos'])
        os.environ['CROSSING_ATIVAR_LOCAL']=''
        self.assertFalse(perfil()['apto'])
        self.arq.write_bytes(b'arquivo truncado')
        self.assertFalse(acelerador.diagnostico(h)['apto'])

    def test_nao_inicia_peso_adulterado(self):
        self.instalar_simulado()
        self.arq.write_bytes(b'0'*self.arq.stat().st_size)
        with patch('capacidade.hardware',return_value=computador()),patch.object(acelerador,'baixar') as rede, \
             patch.object(acelerador,'executar') as processo:
            with self.assertRaisesRegex(ValueError,'SHA-256'):
                with acelerador.motor(lambda *a:None,lambda:False,guiado='wan-foto-5b'):
                    self.fail('O motor não poderia iniciar.')
            rede.assert_not_called()
            processo.assert_not_called()

    def test_motor_privado_sem_download_nem_copia(self):
        self.instalar_simulado()
        antiga=os.environ.get('TRAVESSIA_COMFY_PORT')
        with patch('capacidade.hardware',return_value=computador()),patch.object(acelerador,'baixar') as rede, \
             patch.object(acelerador,'executar') as teste,patch.object(acelerador.subprocess,'Popen') as abrir, \
             patch.object(wan,'diagnostico',return_value={'disponivel':True}):
            abrir.return_value.poll.return_value=None
            with acelerador.motor(lambda *a:None,lambda:False,guiado='wan-foto-5b') as backend:
                self.assertEqual(backend,'cu128')
                cmd=abrir.call_args.args[0]
                self.assertIn('--offline',cmd)
                self.assertIn('--disable-all-custom-nodes',cmd)
                self.assertEqual(cmd[cmd.index('--listen')+1],'127.0.0.1')
                conf=Path(cmd[cmd.index('--extra-model-paths-config')+1])
                self.assertEqual(Path(json.loads(conf.read_bytes())['travessia']['diffusion_models']),
                                 self.arq.parent)
            self.assertFalse(conf.exists())
            self.assertEqual(os.environ.get('TRAVESSIA_COMFY_PORT'),antiga)
            self.assertFalse((acelerador.RAIZ/'modelos').exists())
            teste.assert_called_once()
            rede.assert_not_called()


if __name__=='__main__':
    unittest.main()
