"""Vídeo condicionado em ComfyUI local. A chamada seleciona um fluxo, nunca fornece um."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time

import httpx
from PIL import Image, ImageOps

import filme as f
import midia
import wan


MIB = 1024**2
ALIAS = re.compile(r'[a-z][a-z0-9_-]{0,47}')
NO = re.compile(r'[0-9]{1,12}(?::[0-9]{1,12}){0,5}')
PESO = re.compile(r'[\w .()+-]{1,144}\.(?:safetensors|ckpt|pth|pt|bin)')
MIDIAS = ('referencia', 'final', 'guia', 'pose', 'profundidade')
CAMPOS = set(MIDIAS) | {'fluxo','texto','negativo','lora','forca_lora','semente','movimento','experimentar'}
DIRETOS = ('svd-xt','wan-foto-5b')
LEITORES = {'LoadImage': 'image', 'LoadVideo': 'file'}
MODELOS = {
    'svd-xt': {'ImageOnlyCheckpointLoader','SVD_img2vid_Conditioning','VideoLinearCFGGuidance'},
    'wan-foto': {'Wan22ImageToVideoLatent'},
    'vace': {'WanVaceToVideo'},
    'wan-animate': {'WanAnimateToVideo'},
    'tooncrafter': {'ToonCrafterNode'},
    'cameractrl': {'ADE_LoadAnimateDiffModelWithCameraCtrl',
                   'ADE_ApplyAnimateDiffModelWithCameraCtrl'},
    'controlnet-pose': {'ControlNetLoader', 'ControlNetApplyAdvanced'},
    'controlnet-profundidade': {'ControlNetLoader', 'ControlNetApplyAdvanced'},
}
PERMITIDOS = set.union(*MODELOS.values()) | {
    'LoadImage','LoadVideo','GetVideoComponents','CreateVideo','SaveVideo',
    'UNETLoader','CLIPLoader','VAELoader','CLIPTextEncode','ModelSamplingSD3',
    'KSampler','KSamplerAdvanced','VAEDecode','VAEDecodeTiled','VAEEncode',
    'TrimVideoLatent','CLIPVisionLoader','CLIPVisionEncode','ImageFromBatch',
    'ImageScale','ImageScaleBy','ImageBatch','ImageToMask','MaskToImage',
    'CheckpointLoaderSimple','EmptyLatentImage','RepeatLatentBatch',
    'ConditioningCombine','LoraLoader','LoraLoaderModelOnly','ImageCrop',
    'ADE_CameraPoseBasic','ADE_CameraPoseAdvanced','ADE_CameraPoseCombo',
    'ADE_CameraCtrlAnimateDiffKeyframe','ADE_UseEvolvedSampling',
    'ADE_StandardStaticContextOptions','ADE_StandardUniformContextOptions',
    'ADE_AnimateDiffSamplingSettings','ADE_AnimateDiffKeyframe',
}
CAMPOS_PESO = {'unet_name','vae_name','clip_name','ckpt_name','lora_name',
               'control_net_name','camera_ctrl','model_name'}


def _n(tipo, **dados):
    return {'class_type':tipo, 'inputs':dados}


def _saida(imagens, fps):
    return {
        '90': _n('CreateVideo', images=imagens, fps=float(fps)),
        '91': _n('SaveVideo', video=['90',0], filename_prefix='', format='mp4', codec='h264'),
    }


def _svd():
    """SVD-XT usa intensidade como condicionamento real da sequência."""
    g={
        '1':_n('ImageOnlyCheckpointLoader',ckpt_name='svd_xt.safetensors'),
        '2':_n('LoadImage',image=''),
        '3':_n('SVD_img2vid_Conditioning',clip_vision=['1',1],init_image=['2',0],
               vae=['1',2],width=1024,height=576,video_frames=25,motion_bucket_id=127,
               fps=6,augmentation_level=0.),
        '4':_n('VideoLinearCFGGuidance',model=['1',0],min_cfg=1.),
        '5':_n('KSampler',model=['4',0],positive=['3',0],negative=['3',1],
               latent_image=['3',2],seed=0,steps=20,cfg=2.5,sampler_name='euler',
               scheduler='karras',denoise=1.),
        '6':_n('VAEDecode',samples=['5',0],vae=['1',2]),
        **_saida(['6',0],6),
    }
    return dict(modelo='svd-xt',grafo=g,entradas={'referencia':'2'},saida='91',
                movimento='3',semente='5',largura=1024,altura=576,fps=6,quadros=25,
                vram_mib=8192)


def _foto_wan():
    """O mesmo TI2V do motor opcional, em uma tomada curta de 49 quadros."""
    g=wan.grafo('','','horizontal',2,0,'referencia.png')
    g['6']['inputs'].update(width=832,height=480)
    g['12']['inputs']['image']=''
    g['11']['inputs']['filename_prefix']=''
    return dict(modelo='wan-foto',grafo=g,entradas={'referencia':'12'},saida='11',
                texto='4',negativo='5',semente='8',alvo_lora='7',largura=832,altura=480,
                fps=24,quadros=49,vram_mib=8192)


def _texto_wan():
    d=_foto_wan()
    d['entradas']={}
    del d['grafo']['12'],d['grafo']['6']['inputs']['start_image']
    return d


def _wan(animar):
    """Wan-Animate usa poses já estimadas. VACE aceita um vídeo de controle."""
    peso = ('wan2.2_animate_14B_bf16.safetensors' if animar
            else 'wan2.1_vace_1.3B_fp16.safetensors')
    cond = dict(positive=['4',0],negative=['5',0],vae=['3',0],width=832,height=480,
                length=49,batch_size=1,reference_image=['7',0])
    g = {
        '1':_n('UNETLoader',unet_name=peso,weight_dtype='default'),
        '2':_n('CLIPLoader',clip_name='umt5_xxl_fp8_e4m3fn_scaled.safetensors',type='wan',device='default'),
        '3':_n('VAELoader',vae_name='wan_2.1_vae.safetensors'),
        '4':_n('CLIPTextEncode',text='',clip=['2',0]),
        '5':_n('CLIPTextEncode',text='',clip=['2',0]),
        '6':_n('ModelSamplingSD3',model=['1',0],shift=8.0),
        '7':_n('LoadImage',image=''),
        '8':_n('LoadVideo',file=''),
        '9':_n('GetVideoComponents',video=['8',0]),
        '11':_n('KSampler',model=['6',0],positive=['10',0],negative=['10',1],
                latent_image=['10',2],seed=0,steps=24,cfg=5.,sampler_name='uni_pc',
                scheduler='simple',denoise=1.),
        '12':_n('TrimVideoLatent',samples=['11',0],trim_amount=['10',3]),
        '13':_n('VAEDecode',samples=['12',0],vae=['3',0]),
        **_saida(['13',0],16),
    }
    if animar:
        g['14']=_n('CLIPVisionLoader',clip_name='clip_vision_h.safetensors')
        g['15']=_n('CLIPVisionEncode',clip_vision=['14',0],image=['7',0],crop='center')
        g['10']=_n('WanAnimateToVideo',**cond,clip_vision_output=['15',0],pose_video=['9',0],
                   continue_motion_max_frames=5,video_frame_offset=0)
    else:
        g['10']=_n('WanVaceToVideo',**cond,control_video=['9',0],strength=1.)
    return dict(modelo='wan-animate' if animar else 'vace', grafo=g,
                entradas={'referencia':'7',('pose' if animar else 'guia'):'8'},
                saida='91',texto='4',negativo='5',semente='11',alvo_lora='6',
                largura=832,altura=480,fps=16,quadros=49,vram_mib=20480 if animar else 8192)


def _controlnet(pose):
    """Condicionamento por quadro, sem prometer coerência temporal."""
    tipo='pose' if pose else 'profundidade'
    peso='control_v11p_sd15_openpose_fp16.safetensors' if pose else 'control_v11f1p_sd15_depth_fp16.safetensors'
    g = {
        '1':_n('CheckpointLoaderSimple',ckpt_name='v1-5-pruned-emaonly.safetensors'),
        '2':_n('CLIPTextEncode',text='',clip=['1',1]),
        '3':_n('CLIPTextEncode',text='',clip=['1',1]),
        '4':_n('LoadVideo',file=''),
        '5':_n('GetVideoComponents',video=['4',0]),
        '6':_n('ControlNetLoader',control_net_name=peso),
        '7':_n('ControlNetApplyAdvanced',positive=['2',0],negative=['3',0],
               control_net=['6',0],image=['5',0],strength=1.,start_percent=0.,end_percent=1.),
        '8':_n('EmptyLatentImage',width=512,height=320,batch_size=16),
        '9':_n('KSampler',model=['1',0],positive=['7',0],negative=['7',1],latent_image=['8',0],
               seed=0,steps=20,cfg=7.,sampler_name='euler',scheduler='normal',denoise=1.),
        '10':_n('VAEDecode',samples=['9',0],vae=['1',2]),
        **_saida(['10',0],8),
    }
    return dict(modelo='controlnet-'+tipo,grafo=g,entradas={tipo:'4'},saida='91',
                texto='2',negativo='3',semente='9',alvo_lora='9',
                largura=512,altura=320,fps=8,quadros=16,vram_mib=8192)


def _tooncrafter():
    g = {'1':_n('LoadImage',image=''),'2':_n('LoadImage',image=''),
         '3':_n('ToonCrafterNode',image=['1',0],image2=['2',0],
                ckpt_name='tooncrafter_512_interp_v1/model.ckpt',vram_opt_strategy='low',
                prompt='',seed=0,eta=1.,cfg_scale=7.5,steps=50,frame_count=16,fps=8),
         **_saida(['3',0],8)}
    return dict(modelo='tooncrafter',grafo=g,entradas={'referencia':'1','final':'2'},
                texto='3',semente='3',saida='91',largura=512,altura=320,fps=8,quadros=16,vram_mib=10240)


def _camera(movimento):
    g={
        '1':_n('CheckpointLoaderSimple',ckpt_name='v1-5-pruned-emaonly.safetensors'),
        '2':_n('CLIPTextEncode',text='',clip=['1',1]),
        '3':_n('CLIPTextEncode',text='',clip=['1',1]),
        '4':_n('ADE_LoadAnimateDiffModelWithCameraCtrl',model_name='v3_sd15_mm.ckpt',
               camera_ctrl='CameraCtrl_pruned.safetensors'),
        '5':_n('ADE_CameraPoseBasic',motion_type=movimento,speed=1.,frame_length=16),
        '6':_n('ADE_ApplyAnimateDiffModelWithCameraCtrl',motion_model=['4',0],
               cameractrl_poses=['5',0],start_percent=0.,end_percent=1.),
        '7':_n('ADE_UseEvolvedSampling',model=['1',0],m_models=['6',0],beta_schedule='autoselect'),
        '8':_n('EmptyLatentImage',width=512,height=320,batch_size=16),
        '9':_n('KSampler',model=['7',0],positive=['2',0],negative=['3',0],latent_image=['8',0],
               seed=0,steps=20,cfg=7.,sampler_name='euler',scheduler='normal',denoise=1.),
        '10':_n('VAEDecode',samples=['9',0],vae=['1',2]),
        **_saida(['10',0],8),
    }
    return dict(modelo='cameractrl',grafo=g,entradas={},saida='91',
                texto='2',negativo='3',semente='9',alvo_lora='7',
                largura=512,altura=320,fps=8,quadros=16,vram_mib=8192)


def _padroes():
    return {'svd-xt':_svd(),'wan-foto-5b':_foto_wan(),'wan-texto-5b':_texto_wan(),
            'wan-vace-1_3b':_wan(False),'wan-animate-14b':_wan(True),
            'tooncrafter-512':_tooncrafter(),'controlnet-pose':_controlnet(True),
            'controlnet-profundidade':_controlnet(False),
            'cameractrl-zoom':_camera('Zoom In'),'cameractrl-pan':_camera('Pan Right')}


def _exigir(condicao, mensagem='Configuração neural local inválida.'):
    if not condicao:
        raise ValueError(mensagem)


def _nome(valor):
    return isinstance(valor,str) and ALIAS.fullmatch(valor)


def _protegido(caminho, pasta=False):
    st=caminho.lstat()
    _exigir(caminho.resolve(strict=True)==caminho and
            not getattr(st,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024))
    _exigir(stat.S_ISDIR(st.st_mode) if pasta else
            stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=MIB)
    if os.name=='posix':
        _exigir(st.st_uid in (0,os.geteuid()) and st.st_mode&0o022==0)


def _ler(caminho, assinatura):
    _protegido(caminho)
    with caminho.open('rb') as arquivo:
        bruto=arquivo.read(MIB+1)
    _exigir(len(bruto)<=MIB and hashlib.sha256(bruto).hexdigest()==assinatura)
    dados=json.loads(bruto)
    _exigir(isinstance(dados,dict))
    return dados


def _peso(valor):
    return (isinstance(valor,str) and len(valor)<=180 and '..' not in valor
            and all(re.fullmatch(r'[\w()+ .-]{1,60}',x) and x==x.strip('. ')
                    for x in valor.split('/')[:-1])
            and PESO.fullmatch(valor.split('/')[-1]))


def _validar(d):
    g=d['grafo']
    _exigir(set(d)<=set(('modelo','grafo','entradas','saida','texto','negativo','semente','movimento',
                          'alvo_lora','largura','altura','fps','quadros','vram_mib')))
    _exigir(d['modelo'] in MODELOS and 1<=len(g)<=128)
    for campo, minimo, maximo in [('largura',64,1920),('altura',64,1920),('fps',1,60),
                                   ('quadros',1,241),('vram_mib',0,524288)]:
        numero=d.get(campo,0)
        _exigir(type(numero) is int and minimo<=numero<=maximo)
    _exigir(d['largura']%2==d['altura']%2==0 and d['largura']*d['altura']<=1920*1080
            and d['quadros']<=d['fps']*15 and d['quadros']*d['largura']*d['altura']<=150_000_000)
    entradas=d['entradas']
    _exigir(isinstance(entradas,dict) and set(entradas)<=set(MIDIAS)
            and len(set(entradas.values()))==len(entradas))
    for nome,i in entradas.items():
        tipo=g[i]['class_type']
        _exigir(tipo in LEITORES)
        if nome in ('referencia','final'):
            _exigir(tipo=='LoadImage')
        if nome=='guia':
            _exigir(tipo=='LoadVideo')
    _exigir(g[d['saida']]['class_type']=='SaveVideo')
    _exigir(MODELOS[d['modelo']] <= {n['class_type'] for n in g.values()})
    if 'alvo_lora' in d:
        _exigir(isinstance(g[d['alvo_lora']]['inputs']['model'],list))
    if 'movimento' in d:
        no=g[d['movimento']]
        _exigir(no['class_type']=='SVD_img2vid_Conditioning'
                and type(no['inputs']['motion_bucket_id']) is int)
    for nome in ('texto','negativo','semente'):
        if nome not in d:
            continue
        no=g[d[nome]]
        _exigir(no['class_type'] in (('KSampler','KSamplerAdvanced','ToonCrafterNode')
                 if nome=='semente' else ('CLIPTextEncode','ToonCrafterNode')))
        _exigir(_chave(no,nome) in no['inputs'])
    if 'texto' in d:
        _exigir(d['texto']!=d.get('negativo'))
    links={}
    for i,no in g.items():
        cls=no['class_type']
        _exigir(NO.fullmatch(i) and cls in PERMITIDOS and set(no)<={'class_type','inputs','_meta'})
        no.pop('_meta',None)
        campos=no['inputs']
        _exigir(isinstance(campos,dict))
        if cls in LEITORES:
            _exigir(i in entradas.values() and set(campos)=={LEITORES[cls]})
            campos[LEITORES[cls]]=''
        if cls=='SaveVideo':
            _exigir(i==d['saida'])
            no['inputs']=campos=dict(video=campos['video'],filename_prefix='',format='mp4',codec='h264')
        links[i]=set()
        for k,v in campos.items():
            _exigir(re.fullmatch(r'[A-Za-z0-9_]{1,80}',k))
            if isinstance(v,list):
                _exigir(len(v)==2 and v[0] in g and type(v[1]) is int and 0<=v[1]<100)
                links[i].add(v[0])
            elif k in CAMPOS_PESO:
                _exigir(_peso(v))
            elif isinstance(v,str):
                _exigir(len(v)<=3000 and not re.search(r'[/\\\x00]|\.\.|://',v))
            else:
                _exigir(type(v) in (bool,float,int) and math.isfinite(v))
    # Não aceitar nós desconectados, fontes escondidas ou ciclos.
    vistos=set()
    ativos=set()
    def visitar(i):
        _exigir(i not in ativos)
        if i in vistos:
            return
        ativos.add(i)
        for j in links[i]:
            visitar(j)
        ativos.remove(i)
        vistos.add(i)
    visitar(d['saida'])
    _exigir(vistos==set(g))
    return d


def _chave(no,nome):
    tipo=no['class_type']
    if nome=='semente':
        return 'noise_seed' if tipo=='KSamplerAdvanced' else 'seed'
    return 'prompt' if tipo=='ToonCrafterNode' else 'text'


def _catalogo():
    padroes=_padroes()
    local=os.environ.get('CROSSING_FLUXOS')
    if not local:
        return padroes,{},[]
    try:
        pasta=Path(local)
        _exigir(pasta.is_absolute() and not pasta.is_relative_to(f.HOME)
                and not pasta.is_relative_to(f.BASE) and not str(pasta).startswith(('//','\\\\')))
        _protegido(pasta,True)
        conf=_ler(pasta/'catalogo.json',os.environ.get('CROSSING_CATALOGO_SHA256'))
        extras=conf.get('fluxos',{})
        loras=conf.get('loras',{})
        pisos=conf.get('pisos_vram_mib',{})
        _exigir(set(conf)<={'fluxos','loras','pisos_vram_mib'} and isinstance(pisos,dict)
                and isinstance(extras,dict) and isinstance(loras,dict)
                and len(extras)<=32 and len(loras)<=128)
        localizados={}
        for nome,d in extras.items():
            _exigir(_nome(nome) and nome not in padroes and isinstance(d,dict) and 'grafo' not in d)
            d['grafo']=_ler(pasta/(nome+'.json'),d.pop('sha256'))
            localizados[nome]=_validar(d)
        todos=deepcopy(padroes)|localizados
        for i,piso in pisos.items():
            _exigir(i in todos and type(piso) is int and 0<=piso<=524288)
            todos[i]['vram_mib']=piso
        for alias,reg in loras.items():
            _exigir(_nome(alias) and set(reg)=={'peso','fluxos'} and _peso(reg['peso'])
                    and reg['peso'].endswith('.safetensors') and isinstance(reg['fluxos'],list)
                    and reg['fluxos'] and all('alvo_lora' in todos[i] for i in reg['fluxos']))
        return todos,loras,[]
    except (KeyError,IndexError,TypeError,ValueError,OSError,RecursionError,OverflowError,AttributeError,RuntimeError):
        return padroes,{},['Catálogo externo recusado. Confira permissões, SHA-256 e esquema.']


def _json(http, rota, metodo='GET', limite=MIB, **kwargs):
    with http.stream(metodo,rota,**kwargs) as resp:
        resp.raise_for_status()
        buf=bytearray()
        for parte in resp.iter_bytes(65536):
            _exigir(len(buf)+len(parte)<=limite,'Resposta local acima do limite.')
            buf.extend(parte)
    obj=json.loads(buf)
    _exigir(isinstance(obj,dict),'Resposta inesperada do ComfyUI local.')
    return obj


def _opcoes(spec):
    if isinstance(spec,list) and spec:
        if isinstance(spec[0],list):
            return spec[0]
        if len(spec)>1 and isinstance(spec[1],dict):
            opcoes=spec[1].get('options')
            if isinstance(opcoes,list):
                return opcoes
    return None


def _inspecionar(d,info,gpus):
    faltam=set()
    requisitos=set()
    classes=set()
    for no in d['grafo'].values():
        cls=no['class_type']
        classes.add(cls)
        requisitos.update(v for k,v in no['inputs'].items() if k in CAMPOS_PESO and isinstance(v,str))
        definicao=info.get(cls)
        if not isinstance(definicao,dict) or not isinstance(definicao.get('input'),dict):
            faltam.add(cls)
            continue
        if definicao.get('api_node'):
            faltam.add(cls+' requer serviço externo')
        esquema=definicao['input']
        obrigatorios=esquema.get('required',{})
        campos=obrigatorios|esquema.get('optional',{})
        for k in obrigatorios:
            if k not in no['inputs']:
                faltam.add(cls+'.'+k)
        for k,v in no['inputs'].items():
            if k in CAMPOS_PESO:
                if not isinstance(v,str) or v not in (_opcoes(campos.get(k)) or []):
                    faltam.add(v if isinstance(v,str) else cls+'.'+k)
            elif k not in campos:
                if not (cls=='SaveVideo' and k=='codec'):
                    faltam.add(cls+'.'+k)
            elif cls not in LEITORES and isinstance(v,str):
                opcoes=_opcoes(campos[k])
                if opcoes is not None and all(isinstance(x,str) for x in opcoes) and v not in opcoes:
                    faltam.add(cls+'.'+k)
    minimo=d.get('vram_mib',0)
    candidatas=[g for g in gpus if g['vram_mib']>=minimo]
    gpu=max(candidatas,key=lambda g:(g['livre_mib'],g['vram_mib']),default=None)
    avisos=[]
    instalado=not faltam
    if not gpus:
        faltam.add('GPU ativa')
    elif not candidatas:
        faltam.add(f'{minimo} MiB de VRAM')
    elif gpu.get('livre_informada',True) and gpu['livre_mib']<minimo*.65:
        avisos.append('Pouca VRAM livre agora. Libere a GPU ou teste uma tomada curta.')
    entradas={k:('imagem' if d['grafo'][i]['class_type']=='LoadImage' else 'video')
              for k,i in d['entradas'].items()}
    return dict(modelo=d['modelo'],entradas=entradas,instalado=instalado,disponivel=not faltam,ausentes=sorted(faltam),
                requisitos=sorted(requisitos),nos=sorted(classes),vram_minima_mib=minimo,
                controles=[k for k in ('texto','negativo','semente','movimento') if k in d],
                gpu_candidata=gpu,avisos=avisos,
                largura=d['largura'],altura=d['altura'],quadros=d['quadros'],fps=d['fps'])


def _descobrir(http,catalogo):
    fluxos,loras,avisos=catalogo
    stats=_json(http,'/system_stats',timeout=4)
    gpus=[]
    for gpu in stats['devices']:
        if gpu.get('type') in ('cuda','hip','xpu','mps','privateuseone'):
            total=max(0,int(gpu.get('vram_total') or 0))//MIB
            livre=max(0,int(gpu.get('vram_free') or 0))//MIB
            gpus.append(dict(tipo=gpu['type'],nome=str(gpu.get('name','GPU'))[:160],
                             indice=gpu.get('index'),vram_mib=total,livre_mib=min(livre,total),
                             livre_informada=gpu.get('vram_free') is not None))
    info=_json(http,'/object_info',limite=48*MIB,timeout=15)
    formato=info.get('SaveVideo',{}).get('input',{}).get('required',{}).get('format',[])
    dinamico=bool(formato and formato[0]=='COMFY_DYNAMICCOMBO_V3')
    rel=[dict(id=i,**_inspecionar(d,info,gpus)) for i,d in fluxos.items()]
    loader=info.get('LoraLoaderModelOnly',{})
    modelos=_opcoes(loader.get('input',{}).get('required',{}).get('lora_name')) or []
    aliases=[dict(id=i,fluxos=reg['fluxos'],disponivel=reg['peso'] in modelos and not loader.get('api_node'))
             for i,reg in loras.items()]
    return dict(disponivel=any(x['disponivel'] for x in rel),gpus=gpus,fluxos=rel,
                criterio='Pisos de VRAM total configuráveis por fluxo. Triagem local sem garantia de execução.',
                loras=aliases,avisos=avisos,savevideo_dinamico=dinamico)


def diagnostico()->dict:
    """Apenas leitura. Não inicia o motor nem instala dependências."""
    catalogo=_catalogo()
    try:
        with wan.cliente() as http:
            rel=_descobrir(http,catalogo)
    except (httpx.HTTPError,KeyError,TypeError,ValueError,AttributeError,OverflowError,RecursionError):
        fluxos,loras,avisos=catalogo
        rel=dict(disponivel=False,gpus=[],
                    fluxos=[dict(id=i,**_inspecionar(d,{},[])) for i,d in fluxos.items()],
                    loras=[dict(id=i,fluxos=v['fluxos'],disponivel=False) for i,v in loras.items()],
                    avisos=avisos+['ComfyUI local indisponível ou resposta incompatível.'])
    if os.environ.get('CROSSING_ATIVAR_LOCAL') in ('1','pacotes'):
        import acelerador
        rel['preparacao']=acelerador.preparacao_local()
        for d in rel['fluxos']:
            perfil=rel['preparacao'].get(d['id'])
            if perfil and not d['disponivel']:
                d['preparavel']=perfil['apto'] and perfil['vram_mib']>=d['vram_minima_mib']
    # Descoberta leve. O teste dos imports e da GPU fica em diagnosticar_elenco_neural.
    import neural_atores
    rel["elenco_neural"] = [neural_atores._perfil(m, sondar=False)
                             for m in neural_atores.AMBIENTES]
    return rel


def _foto(arquivo):
    try:
        with Image.open(arquivo,formats=('JPEG','PNG','WEBP')) as img:
            _exigir(img.width*img.height<=36_000_000,'Referência acima de 36 megapixels.')
            imagem=ImageOps.exif_transpose(img)
            w,h=imagem.size
    except (OSError,Image.DecompressionBombError) as exc:
        raise ValueError('Não consegui ler a imagem de referência.') from exc
    formato='vertical' if h>w*1.18 else ('horizontal' if w>h*1.18 else 'quadrado')
    return dict(largura=w,altura=h,formato=formato)


def _proporcao_saida(formato):
    if formato is None:
        return None
    proporcoes={'16:9':16/9,'9:16':9/16,'1:1':1.}
    _exigir(isinstance(formato,str) and formato in proporcoes,'Formato de saída inválido.')
    return proporcoes[formato]


def _dimensoes(nome,fluxo,foto,formato=None):
    w,h=fluxo['largura'],fluxo['altura']
    orientacao=foto['formato'] if nome in DIRETOS and foto else None
    lado=768  # SVD-XT
    if nome in ('wan-foto-5b','wan-texto-5b'):
        lado=640
        if 'CROSSING_WAN_SIZE' in os.environ:
            from resolucao import dimensoes
            w,h=dimensoes(os.environ['CROSSING_WAN_SIZE'])
            lado=h
        # A tomada segue a tela do roteiro, inclusive se o quadro anterior
        # veio de um fluxo de formato fixo. Avulsas seguem a foto de origem.
        if formato is not None:
            orientacao={'16:9':'horizontal','9:16':'vertical','1:1':'quadrado'}[formato]
    if orientacao=='vertical':
        return h,w
    if orientacao=='quadrado':
        return lado,lado
    return w,h


def _margens(origem,destino):
    # Imagem inteira centralizada (ImageOps.pad / scale + pad no FFmpeg).
    return 1-min(origem/destino,destino/origem)


def _validar_movimento(valor):
    _exigir(valor is None or (type(valor) in (float,int) and 0<=valor<=1),
            'Movimento deve estar entre zero e um.')


def recomendar(referencia:str|None=None,final:str|None=None,guia:str|None=None,
               pose:str|None=None,profundidade:str|None=None,texto:str='',
               movimento:float|None=None)->dict:
    """Orienta sem gerar, instalar, enviar fotos ou descartar entradas do pedido."""
    return _recomendar(referencia,final,guia,pose,profundidade,texto,movimento)


def camera_solicitada(texto):
    """Only opt into a fixed trajectory when its direction is actually requested."""
    if re.search(r'\b(?:sem|evite|no|without|avoid|n[aã]o|left|esquerda|out|recuo|afastar)\b',texto,re.I):
        return None
    if re.search(r'\b(?:pan(?:ning)?|panor[aâ]mica)\s+(?:(?:to|the|para|à|a)\s+)*(?:direita|right)\b',texto,re.I):
        return 'cameractrl-pan'
    if re.search(r'\bzoom\s+(?:in|de aproxima[cç][aã]o)\b',texto,re.I):
        return 'cameractrl-zoom'
    return None


def _recomendar(referencia=None,final=None,guia=None,pose=None,profundidade=None,
                texto='',movimento=None,*,inventario=None,anterior=None,formato=None):
    saida=_proporcao_saida(formato)
    _validar_movimento(movimento)
    _exigir(isinstance(texto,str) and len(texto)<=3000 and not
            re.search(r'[/\\\x00]|\.\.|(?:https?|file|data):',texto,re.I),'Descrição inválida.')
    pedidos={'referencia':'imagem'} if anterior else {}
    tamanhos={'anterior':anterior} if anterior else {}
    foto=anterior
    for campo,valor in zip(MIDIAS,(referencia,final,guia,pose,profundidade)):
        if valor is None:
            continue
        _exigir(isinstance(valor,str) and 0<len(valor)<=220,'Informe um arquivo da biblioteca.')
        tipos=f.FOTOS if campo in ('referencia','final') else f.VIDEOS if campo=='guia' else f.FOTOS+f.VIDEOS
        arquivo=f.recurso(valor,tipos)
        imagem=arquivo.suffix.lower() in f.FOTOS
        pedidos[campo]='imagem' if imagem else 'video'
        if imagem:
            dados=_foto(arquivo)
            if campo=='referencia':
                foto=dados
        else:
            _exigir(arquivo.stat().st_size<=512*MIB,'Vídeo de controle acima de 512 MiB.')
            dados=midia.sondar(arquivo)
        tamanhos[campo]=dados
    rel=diagnostico() if inventario is None else inventario
    avisos=list(rel['avisos'])
    candidatos=[]
    for d in rel['fluxos']:
        if d['entradas']!=pedidos or (not pedidos and not texto.strip()):
            continue
        if (texto.strip() and 'texto' not in d['controles']) or (
                movimento is not None and 'movimento' not in d['controles']):
            continue
        nome=d['id']
        w,h=_dimensoes(nome,d,foto,formato)
        observacoes=list(d['avisos'])
        if saida is not None:
            bordas=_margens(w/h,saida)
            if bordas>=.01:
                observacoes.append(f'Saída {formato} a partir de {w}x{h} com margens estimadas em {bordas:.1%} da área.')
            for campo,dados in tamanhos.items():
                x,y=dados['largura'],dados['altura']
                bordas=_margens(x/y,w/h)
                if bordas>=.10:
                    observacoes.append(f'Controle {campo} de {x}x{y} ajustado para {w}x{h} com margens estimadas em {bordas:.1%} da área.')
        if foto:
            if saida is None and _margens(foto['largura']/foto['altura'],w/h)>.20:
                observacoes.append('A proporção da imagem exige margens visíveis.')
            if max(foto['largura']/w,foto['altura']/h)<.75:
                observacoes.append('A imagem será ampliada. Prefira uma referência maior.')
        if nome=='wan-foto-5b' and not texto.strip():
            observacoes.append('Descreva a ação para dirigir o Wan.')
        gpu=d.get('gpu_candidata') or {}
        margem=(gpu.get('livre_mib',0)/max(1,d['vram_minima_mib'])
                if gpu.get('livre_informada') else 0.)
        prioridade=0
        if nome=='svd-xt' and not texto.strip():
            prioridade=2
        if nome==camera_solicitada(texto):
            prioridade=2
        if nome=='wan-texto-5b':
            prioridade=1
        estado=3 if d['disponivel'] else 2 if d.get('preparavel') else int(bool(d.get('instalado')))
        if estado==1:observacoes.append('Nós e pesos presentes. Pode testar com experimentar=true independentemente da estimativa de VRAM.')
        candidatos.append(((estado,not d['avisos'],prioridade,margem),
                           dict(id=nome,modelo=d['modelo'],disponivel=d['disponivel'],
                                preparavel=bool(d.get('preparavel')),experimentavel=bool(d.get('instalado')),largura=w,altura=h,
                                quadros=d['quadros'],fps=d['fps'],vram_minima_mib=d['vram_minima_mib'],
                                gpu_candidata=gpu or None,ausentes=d['ausentes'],avisos=observacoes)))
    candidatos.sort(key=lambda x:x[0],reverse=True)
    melhor=candidatos[0][1] if candidatos and candidatos[0][0][0]>=2 else None
    teste=next((d['id'] for _,d in candidatos if d['experimentavel'] and not d['disponivel']),None)
    if not candidatos:
        avisos.append('Não há fluxo para a combinação exata de mídias e controles. Consulte recursos_acao.')
    elif not melhor and teste:
        avisos.append('Pronto para teste com experimentar=true. A memória estimada está abaixo do perfil recomendado.')
    elif not melhor:
        avisos.append('Nenhum fluxo compatível está pronto. Confira os recursos ausentes por fluxo.')
    if not rel.get('preparacao') and any(d[1]['id'] in DIRETOS for d in candidatos):
        import acelerador
        rel['preparacao']=acelerador.preparacao_local()
    return dict(recomendado=melhor['id'] if melhor else None,experimental=teste,
                recomendacoes=[d for _,d in candidatos],imagem=foto,gpus=rel['gpus'],
                preparacao=rel.get('preparacao',{}),avisos=avisos)


def _pedido(op,catalogo,*,anterior=None,formato=None):
    _proporcao_saida(formato)
    fluxos,loras,_=catalogo
    _exigir(isinstance(op,dict) and set(op)<=CAMPOS,'Opções de vídeo neural inválidas.')
    _exigir(type(op.get('experimentar',False)) is bool,'experimentar deve ser booleano.')
    nome=op.get('fluxo')
    _exigir(_nome(nome) and nome in fluxos,'Selecione um fluxo listado no diagnóstico local.')
    d=deepcopy(fluxos[nome])
    origens={}
    for campo in MIDIAS:
        valor=op.get(campo)
        if anterior and campo=='referencia':
            _exigir(campo in d['entradas'] and valor is None,'O fluxo precisa aceitar a imagem anterior.')
            continue
        if campo not in d['entradas']:
            _exigir(valor is None,'Este fluxo não aceita '+campo+'.')
            continue
        _exigir(isinstance(valor,str) and 0<len(valor)<=220,'Informe '+campo+' da biblioteca.')
        no=d['grafo'][d['entradas'][campo]]
        origens[campo]=f.recurso(valor,f.FOTOS if no['class_type']=='LoadImage' else f.VIDEOS)
    if nome in DIRETOS or nome=='wan-texto-5b':
        w,h=_dimensoes(nome,d,anterior or (_foto(origens['referencia']) if origens else None),formato)
        d.update(largura=w,altura=h)
        d['grafo']['3' if nome=='svd-xt' else '6']['inputs'].update(width=w,height=h)
    movimento=op.get('movimento')
    _validar_movimento(movimento)
    if movimento is not None:
        _exigir('movimento' in d,'Este fluxo não admite intensidade de movimento.')
        d['grafo'][d['movimento']]['inputs']['motion_bucket_id']=round(1+252*movimento)
    for chave,teto in [('texto',3000),('negativo',1600),('semente',2**63-1)]:
        valor=op.get(chave,0 if chave=='semente' else '')
        if chave=='semente':
            _exigir(type(valor) is int and 0<=valor<=teto,'Semente inválida.')
        else:
            _exigir(isinstance(valor,str) and len(valor)<=teto and
                    not re.search(r'[/\\\x00]|\.\.|(?:https?|file|data):',valor,re.I),
                    'Use texto sem endereços ou caminhos.')
        if chave not in d:
            _exigir(not valor,'Este fluxo não aceita '+chave+'.')
        else:
            no=d['grafo'][d[chave]]
            no['inputs'][_chave(no,chave)]=valor
    lora=op.get('lora')
    intensidade=op.get('forca_lora',1.)
    _exigir(type(intensidade) in (float,int) and 0<=intensidade<=2,'Força da LoRA inválida.')
    if lora is not None:
        _exigir(_nome(lora) and lora in loras and nome in loras[lora]['fluxos'],
                'LoRA local não aprovada para este fluxo.')
        alvo=d['grafo'][d['alvo_lora']]['inputs']
        d['grafo']['crossing_lora']=_n('LoraLoaderModelOnly',model=alvo['model'],
                                        lora_name=loras[lora]['peso'],strength_model=float(intensidade))
        alvo['model']=['crossing_lora',0]
    else:
        _exigir(intensidade==1.,'Indique a LoRA para ajustar sua intensidade.')
    return d,origens


def _parar(cancel):
    if cancel():
        raise InterruptedError('Geração local cancelada.')


def _ffmpeg(args,cancel,limite=100):
    with subprocess.Popen(midia.BASE+args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,creationflags=midia.FLAGS) as proc:
        prazo=time.monotonic()+limite
        try:
            while proc.poll() is None:
                _parar(cancel)
                if time.monotonic()>=prazo:
                    raise TimeoutError('Tempo de verificação de mídia excedido.')
                time.sleep(.08)
            _exigir(not proc.returncode,'Falha ao processar a mídia de vídeo.')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def _preparar(arquivo,pasta,d,cancel):
    nome='crossing-'+f.uid()
    w,h,n,fps=(d[k] for k in ('largura','altura','quadros','fps'))
    if arquivo.suffix.lower() in f.FOTOS:
        destino=pasta/(nome+'.png')
        with Image.open(arquivo,formats=('JPEG','PNG','WEBP')) as img:
            _exigir(img.width*img.height<=36_000_000,'Referência acima de 36 megapixels.')
            imagem=ImageOps.exif_transpose(img).convert('RGB')
            imagem=ImageOps.pad(imagem,(w,h),method=Image.Resampling.LANCZOS)
            imagem.save(destino,'PNG')
        return destino,'image/png'
    _exigir(arquivo.stat().st_size<=512*MIB,'Vídeo de controle acima de 512 MiB.')
    destino=pasta/(nome+'.mp4')
    filtros=(f'fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,'
             f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,'
             f'tpad=stop_mode=clone:stop_duration={n/fps+.2:.6f}')
    _ffmpeg(['-max_pixels','36000000','-threads','2',*midia.entrada(arquivo),
             '-map','0:V:0','-an','-map_metadata','-1','-map_chapters','-1',
             '-vf',filtros,'-frames:v',str(n),'-c:v','libx264','-threads','2',
             '-crf','13','-pix_fmt','yuv420p','-fs',str(96*MIB),str(destino)],cancel)
    _exigir(0<destino.stat().st_size<96*MIB,'Controle inválido ou excessivo.')
    _verificar(destino,d,pasta,cancel)
    return destino,'video/mp4'


def _verificar(arquivo,d,pasta,cancel):
    with arquivo.open('rb') as inp:
        _exigir(inp.read(12)[4:8]==b'ftyp','O fluxo não devolveu um MP4.')
    # Decodificar de fato até um quadro além do solicitado. O relatório tem
    # uma linha por quadro e o limite independe das tags do contêiner.
    rel=pasta/(f.uid()+'.crc')
    _ffmpeg(['-max_pixels','8294400','-threads','2',*midia.entrada(arquivo),
             '-map','0:V:0','-an','-threads','1','-vsync','0',
             '-frames:v',str(d['quadros']+1),'-f','framecrc','-fs',str(MIB),str(rel)],cancel)
    linhas=rel.read_bytes().splitlines()
    _exigir(sum(l.startswith(b'0,') for l in linhas)==d['quadros'],'Contagem de quadros inesperada.')
    tamanho=next((l.split(b':',1)[1].strip() for l in linhas if l.startswith(b'#dimensions 0:')),None)
    _exigir(tamanho==f"{d['largura']}x{d['altura']}".encode(),'Resolução de saída inesperada.')
    meta=midia.sondar(arquivo)
    _exigir(abs(meta['duracao']-d['quadros']/d['fps'])<=.05,'Duração de saída inesperada.')
    return meta


def _enviar(http,no,origem,pasta,d,cancel):
    arquivo,mime=_preparar(origem,pasta,d,cancel)
    _parar(cancel)
    with arquivo.open('rb') as fp:
        obj=_json(http,'/upload/image','POST',files={'image':(arquivo.name,fp,mime)},timeout=90)
    _exigir(obj.get('name')==arquivo.name and obj.get('subfolder','')==''
            and obj.get('type','input')=='input','Nome de mídia inesperado no envio local.')
    no['inputs'][LEITORES[no['class_type']]]=arquivo.name


def _aguardar(http,d,progress,cancel):
    from eventos_comfy import Eventos
    _parar(cancel)
    eventos=Eventos(http)
    job=None
    try:
        _parar(cancel)
        resposta=_json(http,'/prompt','POST',json={'prompt':d['grafo'],**eventos.cliente},timeout=60)
        job=resposta.get('prompt_id')
        _exigir(isinstance(job,str) and re.fullmatch(r'[0-9a-fA-F-]{1,64}',job)
                and not resposta.get('node_errors'),'O ComfyUI não aceitou o fluxo selecionado.')
        progress(.18,'Aguardando a geração na GPU local.')
        prazo=time.monotonic()+7200
        while time.monotonic()<prazo:
            _parar(cancel)
            hist=_json(http,'/history/'+job,limite=8*MIB).get(job)
            if hist:
                status=hist.get('status',{})
                _exigir(status.get('status_str')!='error','Falha na GPU local. Confira o console do ComfyUI.')
                if d['saida'] in hist.get('outputs',{}):
                    return hist['outputs'][d['saida']]
                _exigir(not status.get('completed'),'Geração encerrada sem o MP4 esperado.')
            eventos.esperar(job,prazo,cancel,progress)
        raise TimeoutError('O ComfyUI excedeu duas horas de espera.')
    except (TimeoutError,InterruptedError):
        # /interrupt também pode atingir tarefas independentes em andamento.
        try:
            if job is not None:
                http.post('/queue',json={'delete':[job]},timeout=5)
        except httpx.HTTPError:
            pass
        raise
    finally:
        eventos.fechar()


def _baixar(http,saidas,prefixo,arquivo,cancel):
    obj=next((v for chave in ('images','videos','gifs') for v in saidas.get(chave,[])
              if isinstance(v,dict) and v.get('type')=='output' and v.get('subfolder')=='Crossing'
              and isinstance(v.get('filename'),str) and
              re.fullmatch(prefixo+r'_[0-9]{1,12}_?\.mp4',v['filename'])),None)
    _exigir(obj,'O fluxo não retornou o MP4 com o prefixo desta tarefa.')
    parametros={k:obj[k] for k in ('filename','type','subfolder')}
    with http.stream('GET','/view',params=parametros,timeout=60) as resp, arquivo.open('xb') as out:
        resp.raise_for_status()
        for chunk in resp.iter_bytes(MIB):
            _parar(cancel)
            _exigir(out.tell()+len(chunk)<=512*MIB,'O MP4 excede 512 MiB.')
            out.write(chunk)


def executar(op:dict,progress,cancel)->dict:
    """Executa uma única receita aprovada ou uma transferência temporal de elenco."""
    _parar(cancel)
    if isinstance(op, dict) and set(op) == {"elenco_neural"}:
        import neural_atores
        return neural_atores.executar(op["elenco_neural"],progress,cancel)
    catalogo=_catalogo()
    d,origens=_pedido(op,catalogo)
    if op['fluxo'] in DIRETOS and os.environ.get('CROSSING_ATIVAR_LOCAL') in ('1','pacotes'):
        atual=next(x for x in diagnostico()['fluxos'] if x['id']==op['fluxo'])
        if not atual['disponivel'] and atual.get('preparavel') and not (op.get('experimentar',True) and atual.get('instalado')):
            _exigir(not op.get('lora'),'A LoRA selecionada requer o ComfyUI já configurado.')
            import acelerador
            with acelerador.motor(lambda p,s:progress(.46*p,s),cancel,guiado=op['fluxo'],
                                  minimo=d['vram_mib']) as backend:
                res=_executar(op,catalogo,d,origens,lambda p,s:progress(.46+.54*p,s),cancel)
                return dict(res,backend=backend)
    return _executar(op,catalogo,d,origens,progress,cancel)


def _executar(op,catalogo,d,origens,progress,cancel,*,destino=None):
    _parar(cancel)
    prefixo='crossing-'+f.uid()
    d['grafo'][d['saida']]['inputs']['filename_prefix']='Crossing/'+prefixo
    progress(.02,'Conferindo GPU, pesos e nós do fluxo.')
    try:
        with wan.cliente() as http, tempfile.TemporaryDirectory(prefix='crossing-neural-') as tmp:
            rel=_descobrir(http,catalogo)
            if rel['savevideo_dinamico']:
                saida=d['grafo'][d['saida']]['inputs']
                saida['format.codec']=saida.pop('codec')
                saida['format.codec.encoding']='auto'
            fluxo=next(reg for reg in rel['fluxos'] if reg['id']==op['fluxo'])
            _exigir(fluxo['disponivel'] or (op.get('experimentar',True) and fluxo.get('instalado')),'Faltam recursos locais: '+', '.join(fluxo['ausentes']))
            if op.get('lora'):
                _exigir(any(l['id']==op['lora'] and l['disponivel'] for l in rel['loras']),
                        'A LoRA selecionada não está instalada neste motor.')
            pasta=Path(tmp)
            for i,(campo,origem) in enumerate(origens.items()):
                _parar(cancel)
                progress(.06+.10*i/len(origens),'Preparando controle de '+campo+'.')
                _enviar(http,d['grafo'][d['entradas'][campo]],origem,pasta,d,cancel)
            saidas=_aguardar(http,d,progress,cancel)
            progress(.91,'Conferindo duração, resolução e quadros do MP4.')
            _parar(cancel)
            arquivo=pasta/'clip.mp4'
            _baixar(http,saidas,prefixo,arquivo,cancel)
            meta=_verificar(arquivo,d,pasta,cancel)
            _parar(cancel)
            if destino is None:
                fonte=midia.publicar(arquivo,f.pasta('gerados')/('neural-'+f.uid()+'.mp4'))
            else:
                import shutil
                with destino.open('xb') as out, arquivo.open('rb') as src:
                    shutil.copyfileobj(src,out)
                fonte=None
            resultado=dict(fonte=fonte,fluxo=op['fluxo'],modelo=d['modelo'],lora=op.get('lora'),
                           quadros=d['quadros'],fps=d['fps'],**meta)
            if 'movimento' in d:
                resultado['motion_bucket_id']=d['grafo'][d['movimento']]['inputs']['motion_bucket_id']
            return resultado
    except (httpx.HTTPError,KeyError,TypeError,AttributeError,OverflowError,RecursionError,
            json.JSONDecodeError) as exc:
        raise ValueError('ComfyUI local indisponível ou incompatível. Confira o diagnóstico.') from exc
