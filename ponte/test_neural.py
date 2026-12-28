"""ComfyUI simulado por transporte HTTP em memória. Vídeos de teste reais."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE/'.deps'),str(HERE),str(HERE.parent)]

import httpx
from PIL import Image
import filme as f
import midia
import neural as n
import wan


def esquema():
    info={}
    for d in n._padroes().values():
        for no in d['grafo'].values():
            requer=info.setdefault(no['class_type'],{'input':{'required':{}}})['input']['required']
            for k,v in no['inputs'].items():
                if k in n.CAMPOS_PESO:
                    requer.setdefault(k,[[],{}])[0].append(v)
                else:
                    requer[k]=['STRING',{}]
    latent=info['Wan22ImageToVideoLatent']['input']
    latent['optional']={'start_image':latent['required'].pop('start_image')}
    info['LoraLoaderModelOnly']={'input':{'required':{
        'lora_name':['COMBO',{'options':['aquarela.safetensors']}],
        'model':['MODEL',{}],'strength_model':['FLOAT',{}]}}}
    return info


def gravar(local,obj):
    data=json.dumps(obj).encode()
    local.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


class Neural(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='crossing-teste-neural-')
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.raiz=self.base/'biblioteca'
        self.dir=self.base/'admin'
        self.dir.mkdir(mode=0o700)
        self.info=esquema()
        self.devices=[dict(name='GPU de teste',type='cuda',vram_total=24*1024**3,vram_free=8*1024**3)]
        self.chamadas=[]
        self.nomes=[]
        self.grafo=None
        self.saida=None
        self.invalido=False
        self.op={'fluxo':'wan-vace-1_3b','referencia':'midia/ref.png','guia':'midia/guia.mp4',
                 'texto':'Uma expedição no gelo','negativo':'letras','semente':758}
        for p in (patch.object(f,'HOME',self.raiz),patch.object(midia,'HOME',self.raiz),
                  patch.dict(os.environ,{'CROSSING_FLUXOS':'','CROSSING_CATALOGO_SHA256':'',
                                         'CROSSING_ATIVAR_LOCAL':''}),
                  patch.object(wan,'cliente',self.cliente)):
            p.start()
            self.addCleanup(p.stop)
        self.m=f.pasta('midia')
        Image.new('RGB',(48,40),'#5b6960').save(self.m/'ref.png')

    def cliente(self):
        return httpx.Client(transport=httpx.MockTransport(self.atender),base_url='http://127.0.0.1:8188')

    def atender(self,req):
        rota=req.url.path
        self.chamadas.append(rota)
        self.assertEqual(req.url.host,'127.0.0.1')
        if rota=='/system_stats':
            return httpx.Response(200,json={'devices':self.devices})
        if rota=='/object_info':
            return httpx.Response(200,json=self.info)
        if rota=='/upload/image':
            nome=re.search(rb'filename="(crossing-[0-9a-f]{16}\.(?:png|mp4))"',req.read())[1].decode()
            self.nomes.append(nome)
            return httpx.Response(200,json={'name':nome,'subfolder':'','type':'input'})
        if rota=='/prompt':
            self.grafo=json.loads(req.read())['prompt']
            return httpx.Response(200,json={'prompt_id':'facade-007'})
        if rota=='/queue':
            self.assertEqual(json.loads(req.read()),{'delete':['facade-007']})
            return httpx.Response(200)
        if rota=='/history/facade-007':
            node='91' if '91' in self.grafo else '11'
            prefixo=self.grafo[node]['inputs']['filename_prefix']
            item=dict(filename=self.saida or prefixo.split('/')[1]+'_00001_.mp4',
                      subfolder='Crossing',type='output')
            return httpx.Response(200,json={'facade-007':{'outputs':{node:{'images':[item]}}}})
        if rota=='/view':
            return httpx.Response(200,content=b'not mp4' if self.invalido else self.mp4)
        self.fail('Rota inesperada '+rota)

    def video(self,d):
        arq=self.m/'guia.mp4'
        fonte=f"color=blue:size={d['largura']}x{d['altura']}:rate={d['fps']}"
        subprocess.run(midia.BASE+['-f','lavfi','-i',fonte,'-frames:v',str(d['quadros']),
                       '-c:v','libx264','-preset','ultrafast','-threads','2',str(arq)],
                       check=True,timeout=30,creationflags=midia.FLAGS)
        self.mp4=arq.read_bytes()

    def habilitar(self,grafo=None):
        d=n._camera('Pan Right')
        g=d.pop('grafo')
        d['sha256']=gravar(self.dir/'camera-local.json',g if grafo is None else grafo)
        dados={'fluxos':{'camera-local':d},'loras':{
            'aquarela':{'peso':'aquarela.safetensors','fluxos':['wan-vace-1_3b','camera-local']}}}
        os.environ['CROSSING_FLUXOS']=str(self.dir)
        os.environ['CROSSING_CATALOGO_SHA256']=gravar(self.dir/'catalogo.json',dados)

    def executar(self,op,cancel=lambda:False):
        return n.executar(op,lambda *args:None,cancel)

    def test_diagnostico_e_falha_sem_alternativa(self):
        for d in n._padroes().values():
            n._validar(d)
        resp=n.diagnostico()
        self.assertEqual(len(resp['fluxos']),10)
        self.assertTrue(all(i['disponivel'] for i in resp['fluxos']))
        self.assertEqual(resp['gpus'][0]['livre_mib'],8192)
        self.info['UNETLoader']['input']['required']['unet_name'][0].remove(
            'wan2.1_vace_1.3B_fp16.safetensors')
        self.info.pop('WanVaceToVideo')
        (self.m/'guia.mp4').write_bytes(b'x')
        with self.assertRaisesRegex(ValueError,'WanVaceToVideo'):
            self.executar(self.op)
        self.assertNotIn('/upload/image',self.chamadas)
        self.assertNotIn('/prompt',self.chamadas)
        self.devices=[{'type':'cpu'}]
        self.assertFalse(n.diagnostico()['disponivel'])

    def test_vace_e_lora(self):
        self.habilitar()
        self.video(n._wan(False))
        result=self.executar(dict(self.op,lora='aquarela',forca_lora=.56))
        self.assertEqual(result['quadros'],49)
        self.assertTrue(result['fonte'].startswith('gerados/neural-'))
        self.assertEqual(f.recurso(result['fonte']).read_bytes(),self.mp4)
        g=self.grafo
        self.assertEqual(g['7']['inputs']['image'],self.nomes[0])
        self.assertEqual(g['8']['inputs']['file'],self.nomes[1])
        self.assertEqual(g['4']['inputs']['text'],self.op['texto'])
        self.assertEqual(g['11']['inputs']['seed'],758)
        self.assertEqual(g['12']['inputs']['trim_amount'],['10',3])
        self.assertEqual(g['6']['inputs']['model'],['crossing_lora',0])
        self.assertEqual(g['crossing_lora']['inputs']['strength_model'],.56)
        self.assertEqual(g['crossing_lora']['inputs']['model'],['1',0])
        self.assertNotIn(str(self.raiz),json.dumps(g))

    def test_vram_estimativa_nao_impede_experimento(self):
        self.devices=[dict(type='cpu')]
        self.video(n._wan(False))
        rel=next(i for i in n.diagnostico()['fluxos'] if i['id']==self.op['fluxo'])
        self.assertTrue(rel['instalado'])
        self.assertFalse(rel['disponivel'])
        with self.assertRaisesRegex(ValueError,'GPU ativa'):
            self.executar(dict(self.op,experimentar=False))
        self.assertEqual(self.executar(dict(self.op,experimentar=True))['quadros'],49)

    def test_triagem_vram_por_fluxo(self):
        self.devices[0]['vram_total']=4096*n.MIB
        self.assertFalse(n.diagnostico()['disponivel'])
        self.habilitar()
        conf=self.dir/'catalogo.json'
        dados=json.loads(conf.read_bytes())
        dados['pisos_vram_mib']={'controlnet-pose':4096}
        os.environ['CROSSING_CATALOGO_SHA256']=gravar(conf,dados)
        self.assertEqual([d['id'] for d in n.diagnostico()['fluxos'] if d['disponivel']],['controlnet-pose'])
        dados['pisos_vram_mib']['nao-existe']=0
        os.environ['CROSSING_CATALOGO_SHA256']=gravar(conf,dados)
        self.assertFalse(n.diagnostico()['disponivel'])

    def test_fluxo_externo_e_savevideo_dinamico(self):
        self.habilitar()
        self.video(n._camera('Pan Right'))
        self.info['SaveVideo']['input']['required']['format']=['COMFY_DYNAMICCOMBO_V3',{}]
        r=self.executar(dict(fluxo='camera-local',texto='Floresta'))
        self.assertEqual(r['modelo'],'cameractrl')
        self.assertEqual(self.grafo['91']['inputs']['format.codec'],'h264')
        self.assertNotIn('/upload/image',self.chamadas)
        (self.dir/'camera-local.json').write_text('{}')
        self.assertTrue(n.diagnostico()['avisos'])
        with self.assertRaises(ValueError):
            self.executar(dict(fluxo='camera-local'))

    def test_bloqueia_opcoes_externas(self):
        for campos in ({'grafo':{}},{'url':'https://example.org'},{'fluxo':'../troca'},
                       {'referencia':'../fora.png'},{'guia':'file:///teste.mp4'},
                       {'lora':'outro.safetensors'},{'texto':'http://externo'},
                       {'semente':True},{'forca_lora':float('nan')}):
            (self.m/'guia.mp4').write_bytes(b'x')
            with self.subTest(campos=campos),self.assertRaises(ValueError):
                self.executar(dict(self.op,**campos))
        self.assertFalse(self.chamadas)
        g=n._camera('Pan Right')['grafo']
        g['5']['class_type']='ExecutarCodigo'
        self.habilitar(g)
        self.assertTrue(n.diagnostico()['avisos'])
        os.environ['CROSSING_FLUXOS']=str(self.m)
        self.assertTrue(n.diagnostico()['avisos'])

    def test_cancelamento_so_da_tarefa(self):
        with self.assertRaises(InterruptedError):
            self.executar({'fluxo':'cameractrl-pan'},lambda:'/prompt' in self.chamadas)
        self.assertEqual(self.chamadas[-1],'/queue')
        self.assertNotIn('/interrupt',self.chamadas)

    def test_mp4_recusado(self):
        self.saida='../outro.mp4'
        with self.assertRaises(ValueError):
            self.executar({'fluxo':'cameractrl-pan'})
        self.assertNotIn('/view',self.chamadas)
        self.saida=None
        self.invalido=True
        with self.assertRaises(ValueError):
            self.executar({'fluxo':'cameractrl-pan'})
        self.invalido=False
        self.video(dict(n._camera('Pan Right'),quadros=12))
        with self.assertRaisesRegex(ValueError,'quadros'):
            self.executar({'fluxo':'cameractrl-pan'})
        self.assertFalse(list(f.pasta('gerados').iterdir()))


if __name__=='__main__':
    unittest.main()
