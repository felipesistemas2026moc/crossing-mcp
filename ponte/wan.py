"""Adaptador restrito ao ComfyUI local. Sem acesso a APIs de geração pagas."""
import io
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time

import httpx
from PIL import Image, ImageOps
from filme import FOTOS, recurso, pasta,uid
from midia import publicar, sondar

PESOS={'UNETLoader':('unet_name','wan2.2_ti2v_5B_fp16.safetensors'),
       'CLIPLoader':('clip_name','umt5_xxl_fp8_e4m3fn_scaled.safetensors'),
       'VAELoader':('vae_name','wan2.2_vae.safetensors')}


def cliente():
    socket=os.environ.get('CROSSING_COMFY_SOCKET')
    if socket is not None:
        # O operador escolhe exclusivamente um socket do sistema de arquivos.
        # Configuração inválida nunca deve encaminhar material a outro motor.
        local=Path(socket)
        try:
            valido=(local.is_absolute() and '..' not in local.parts and
                    local.resolve(strict=True)==local and local.is_socket())
        except (OSError,ValueError,RuntimeError):
            valido=False
        if not valido:
            raise ValueError('CROSSING_COMFY_SOCKET deve apontar para um socket Unix absoluto e acessível.')
        transporte=httpx.HTTPTransport(uds=str(local),trust_env=False)
        return httpx.Client(base_url='http://127.0.0.1',transport=transporte,timeout=25,
                            trust_env=False,follow_redirects=False)
    porta=int(os.environ.get('TRAVESSIA_COMFY_PORT','8188'))
    if not 1024<=porta<=65535:
        raise ValueError('Porta local do ComfyUI inválida.')
    return httpx.Client(base_url=f'http://127.0.0.1:{porta}',timeout=25,trust_env=False,
                        follow_redirects=False)


def checar(http,fluxo='wan-foto-5b'):
    faltam=[]
    if fluxo=='wan-foto-5b':
        pesos=PESOS
        nos=('Wan22ImageToVideoLatent','ModelSamplingSD3','CLIPTextEncode')
    elif fluxo=='svd-xt':
        pesos={'ImageOnlyCheckpointLoader':('ckpt_name','svd_xt.safetensors')}
        nos=('SVD_img2vid_Conditioning','VideoLinearCFGGuidance')
    else:
        raise ValueError('Fluxo sem preparação local.')
    for tipo,(campo,modelo) in pesos.items():
        no=http.get('/object_info/'+tipo,timeout=4).raise_for_status().json().get(tipo)
        if not no or no.get('api_node'):
            faltam.append(tipo)
            continue
        spec=no['input']['required'][campo]
        opcoes=spec[0] if isinstance(spec[0],list) else spec[1].get('options',[]) if len(spec)>1 else []
        if modelo not in opcoes:
            faltam.append(modelo)
    dinamico=False
    for tipo in ('SaveVideo','CreateVideo','KSampler','VAEDecode','LoadImage',*nos):
        no=http.get('/object_info/'+tipo,timeout=4).raise_for_status().json().get(tipo)
        if not no or no.get('api_node'):
            faltam.append(tipo)
        elif tipo=='SaveVideo':
            formato=no.get('input',{}).get('required',{}).get('format',[])
            dinamico=bool(formato and formato[0]=='COMFY_DYNAMICCOMBO_V3')
    return dict(disponivel=not faltam,ausentes=faltam,savevideo_dinamico=dinamico)


def diagnostico(fluxo='wan-foto-5b'):
    try:
        with cliente() as http:
            stats=http.get('/system_stats',timeout=2).raise_for_status().json()
            ativos=[d for d in stats['devices'] if d.get('type') in ('cuda','hip','xpu','mps','privateuseone')]
            if not ativos:
                return dict(disponivel=False,motivo='ComfyUI sem dispositivo de aceleração ativo.')
            gpu=max(ativos,key=lambda d:int(d.get('vram_free') or 0))
            return dict(checar(http,fluxo),dispositivo=gpu.get('name','GPU'),
                        vram_mib=int(gpu.get('vram_total') or 0)//1048576,
                        livre_mib=int(gpu.get('vram_free') or 0)//1048576)
    except (httpx.HTTPError,KeyError,TypeError,IndexError,AttributeError,ValueError,OverflowError):
        return dict(disponivel=False,motivo='ComfyUI local ausente, inacessível ou incompatível.')


def grafo(texto,negativo,formato,duracao,semente,referencia=None):
    w,h={'vertical':(704,1280),'horizontal':(1280,704),'quadrado':(960,960)}[formato]
    if not 1<=duracao<=5 or (not referencia and not texto.strip()) or len(texto)>3000 or len(negativo)>1600:
        raise ValueError('Informe uma descrição ou uma foto e de 1 a 5 segundos por clipe.')
    def no(tipo,**inputs):
        return {'class_type':tipo,'inputs':inputs}
    graph={
        '1':no('UNETLoader',unet_name=PESOS['UNETLoader'][1],weight_dtype='default'),
        '2':no('CLIPLoader',clip_name=PESOS['CLIPLoader'][1],type='wan',device='default'),
        '3':no('VAELoader',vae_name=PESOS['VAELoader'][1]),
        '4':no('CLIPTextEncode',text=texto,clip=['2',0]),
        '5':no('CLIPTextEncode',text=negativo,clip=['2',0]),
        '6':no('Wan22ImageToVideoLatent',vae=['3',0],width=w,height=h,length=math.ceil(duracao*6)*4+1,batch_size=1),
        '7':no('ModelSamplingSD3',model=['1',0],shift=8.0),
        '8':no('KSampler',model=['7',0],positive=['4',0],negative=['5',0],latent_image=['6',0],
               seed=semente,steps=20,cfg=5.0,sampler_name='uni_pc',scheduler='simple',denoise=1.0),
        '9':no('VAEDecode',samples=['8',0],vae=['3',0]),
        '10':no('CreateVideo',images=['9',0],fps=24.0),
        '11':no('SaveVideo',video=['10',0],filename_prefix='Travessia/'+uid(),format='mp4',codec='h264')}
    if referencia:
        graph['12']=no('LoadImage',image=referencia)
        graph['6']['inputs']['start_image']=['12',0]
    return graph


def enviar(http,ref):
    with Image.open(recurso(ref,FOTOS),formats=['PNG','WEBP','JPEG']) as foto:
        if foto.width*foto.height>36000000:
            raise ValueError('Referência muito grande.')
        foto=ImageOps.exif_transpose(foto).convert('RGB')
        foto.thumbnail((2048,2048))
        buf=io.BytesIO()
        foto.save(buf,'PNG')
    name='travessia-'+uid()+'.png'
    item=http.post('/upload/image',files={'image':(name,buf.getvalue(),'image/png')}).raise_for_status().json()
    if item.get('name')!=name or item.get('subfolder',''):
        raise ValueError('O ComfyUI retornou um arquivo inesperado.')
    return name


def gerar(opcoes,progress,cancel):
    with cliente() as http:
        rel=checar(http)
        if not rel['disponivel']:
            raise ValueError('Os pesos ou nós do Wan 2.2 não estão instalados neste ComfyUI.')
        opts=dict(opcoes)
        if opts.get('referencia'):
            opts['referencia']=enviar(http,opts['referencia'])
        graph=grafo(**opts)
        if rel['savevideo_dinamico']:
            saida=graph['11']['inputs']
            saida['format.codec']=saida.pop('codec')
            saida['format.codec.encoding']='auto'
        if cancel(): raise InterruptedError()
        job=http.post('/prompt',json={'prompt':graph}).raise_for_status().json()['prompt_id']
        if not re.fullmatch(r'[\da-fA-F-]{1,64}',job):
            raise ValueError('Identificador de tarefa inesperado.')
        progress(.08,'Na fila local do ComfyUI. '+job)
        limite=time.monotonic()+7200
        while time.monotonic()<limite:
            if cancel():
                # /interrupt é global em algumas versões. Nunca parar outras gerações.
                http.post('/queue',json={'delete':[job]}).raise_for_status()
                raise InterruptedError()
            item=http.get('/history/'+job).raise_for_status().json().get(job)
            if item and item.get('status',{}).get('status_str')=='error':
                raise ValueError('O ComfyUI falhou. Confira os recursos disponíveis e os modelos.')
            if item and '11' in item.get('outputs',{}):
                break
            time.sleep(2)
        else:
            raise TimeoutError('Tempo de espera pelo Wan excedido.')
        saida=item['outputs']['11']
        obj=next((r for k in ('images','videos','gifs') for r in saida.get(k,[]) if
                  r.get('type')=='output' and re.fullmatch(r'[a-zA-Z0-9_.-]+\.mp4',r.get('filename','')) and
                  r.get('subfolder','') in ('Travessia','')),None)
        if not obj:
            raise ValueError('O modelo não retornou MP4.')
        progress(.92,'Validando clipe local')
        with tempfile.TemporaryDirectory(prefix='travessia-wan-') as d:
            f=Path(d)/'wan.mp4'
            params={k:obj.get(k,'') for k in ('filename','subfolder','type')}
            with http.stream('GET','/view',params=params) as resp, f.open('xb') as tmp:
                resp.raise_for_status()
                for chunk in resp.iter_bytes(1024**2):
                    if cancel():raise InterruptedError()
                    if tmp.tell()+len(chunk)>512*1024**2:
                        raise ValueError('O clipe excedeu 512 MiB.')
                    tmp.write(chunk)
            meta=sondar(f)
            nome=publicar(f,pasta('gerados')/('wan-'+uid()+'.mp4'))
            return dict(fonte=nome,modelo='Wan 2.2 TI2V 5B',**meta)
