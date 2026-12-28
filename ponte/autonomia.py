"""Studio and MCP director. Only operator-configured renderers can receive media."""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path
import re
from contextlib import contextmanager
import subprocess as sp
import sys
import tempfile
import time
from typing import Literal
import unicodedata

if __name__=='__main__':
    here=Path(__file__).resolve().parent
    sys.path[:0]=[str(here),str(here.parent)]

import filme as f
import tomadas

RATIOS={'16:9':(1280,720),'9:16':(720,1280),'1:1':(720,720)}
BASE=Path(os.environ.get('CROSSING_MODEL_ROOT','/opt/crossing-modelos'))
CPU=BASE/'scail-2-cpu'
VACE=BASE/'wan-vace-cpu'/'vace.gguf'
FAST=BASE/'fastwan-cpu'/'FastWan2.2-TI2V-5B-Q6_K.gguf'
FAST_VAE=FAST.parent/'wan2.2_vae.safetensors'
SD=f.BASE/'modelos'/'ilustracao'/'sd-cli'
def _compartilhado(name):
    path=BASE/'wan-shared'/name
    return path if path.is_file() else CPU/'weights'/name

T5=_compartilhado('umt5-xxl-encoder-Q4_K_M.gguf')
VAE=_compartilhado('Wan2_1_VAE_fp32.safetensors')
VISION=_compartilhado('clip_vision_h.safetensors')
ANIMEGEN=BASE/'animegen-cpu'
ANISORA=BASE/'anisora-cpu'/'AniSora-v3-Q4_K_M.gguf'
ANIME_FILES={
    'animegen':[(ANIMEGEN/'I2V_high_noise_Q4_K_M.gguf',9661569664),
                (ANIMEGEN/'I2V_low_noise_Q4_K_M.gguf',9661569664),
                (ANIMEGEN/'high_noise_model.safetensors',1226977424),
                (ANIMEGEN/'low_noise_model.safetensors',1226977424)],
    'anisora':[(ANISORA,10860150144),(VISION,1264219396)]}
NOMES={'animegen':'AnimeGen I2V','anisora':'AniSora v3','fastwan':'FastWan 2.2','wan':'Wan VACE'}
STEPS={'previa':8,'producao':18,'alta':30}
SEEDS=2**31-1
class Pedido(ValueError):pass
def exige(ok,msg):
    if not ok:raise Pedido(msg)

def norm(s):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD',s.casefold()) if not unicodedata.combining(c)).split())

def pede_elenco(text):
    p=norm(text)
    return bool(not re.search(r'\b(?:sem|nao) (?:trocar|troque|troca|substituir|substitua|alterar)\b',p)
                and (re.search(r'\b(no lugar d[aeo]|recast|replace|face ?swap)\b',p)
                     or re.search(r'\b(substitu\w*|troc\w*|troqu\w*|transform\w*|transfer\w*|transfir\w*|alter\w*|coloq\w*|mude)\b.{0,85}\b(elenco|personage\w*|ator\w*|lutador\w*|rosto\w*|por @image[12])\b',p)))

def capacidades(sondar=False):
    def presente(p,tam=0):
        try:return p.is_file() and os.access(p,os.R_OK) and (not tam or p.stat().st_size==tam)
        except OSError:return False
    wan=all((presente(VACE,1856825120),presente(T5,3655145312),presente(VAE,507591244),os.access(SD,os.X_OK)))
    fast=all((presente(FAST,4141808800),presente(FAST_VAE,1409400960),presente(T5,3655145312),os.access(SD,os.X_OK)))
    base_i2v=presente(T5,3655145312) and presente(VAE,507591244) and os.access(SD,os.X_OK)
    anime={k:base_i2v and all(presente(p,t) for p,t in items) for k,items in ANIME_FILES.items()}
    scail=all((presente(CPU/'runner.py'),os.access(CPU/'.venv/bin/python',os.X_OK),presente(T5),presente(VAE),
               presente(CPU/'weights/vision.json'),presente(f.BASE/'modelos/u2netp.onnx'),
               presente(CPU/'weights/SCAIL-2-Q4_K_M.gguf',10862812832),presente(CPU/'weights/clip_vision_h.safetensors'),
               presente(CPU/'weights/tokenizer.json'),presente(CPU/'libggml-base.so.0.29.0')))
    gpu=[]
    if sondar:
        import neural_atores
        gpu=[k for k in neural_atores.AMBIENTES if neural_atores._perfil(k)['disponivel']]
    return dict(crossing=True,anime=True,wan=wan,wan_cpu=wan,wan_foto=wan,fastwan=fast,**anime,
                anime_neural=any(anime.values()) or fast,cast=scail or bool(gpu),cast_cpu=scail,
                gpu=gpu,pranchas=presente(f.BASE/'modelos/rife49.onnx'),
                imagem=presente(SD.parent/'dream8.safetensors') and presente(SD.parent/'taesd.safetensors') and os.access(SD,os.X_OK))

def planejar(prompt,video,fotos,segundos,*,recursos=None,motor='auto',qualidade='producao',formato='16:9',semente=42,interno=False,coreografia='livre',consultar_fluxo=False):
    exige(formato in RATIOS and type(semente)==int and 0<=semente<=SEEDS,'Formato ou semente inválida.')
    exige(coreografia in ('livre','aereo','corporal','espada','poderes'),'Coreografia inválida.')
    if motor=='auto' and isinstance(prompt,str) and re.match(r'^\s*anime\s+neural\s*:',prompt,re.I):
        motor='anime-neural'
    if coreografia!='livre' and motor not in ('anime-neural',*tomadas.ANIME_I2V):
        exige(motor in ('auto','anime'),'Escolha o diretor de anime para usar coreografias.')
        motor='anime'
    plan=_roteiro(prompt,video,fotos,segundos,recursos=recursos,motor=motor,qualidade=qualidade,formato=formato,semente=semente,interno=interno,coreografia=coreografia,consultar_fluxo=consultar_fluxo)
    if plan.get('consultar_fluxo'):return plan
    if not video and plan['motor'] not in ('anime','anime-neural'):
        _descrever(plan,_programar(plan,None,segundos,0,lambda:False))
    return plan

def _roteiro(prompt,video,fotos,segundos,*,recursos=None,motor='auto',qualidade='producao',formato='16:9',semente=42,interno=False,coreografia='livre',consultar_fluxo=False):
    exige(isinstance(prompt,str) and 1<=len(prompt.strip())<=2500 and '\0' not in prompt,'Descreva a cena em até 2500 caracteres.')
    exige(type(segundos)==int and 1<=segundos<=120 and type(fotos)==int and 0<=fotos<=6 and type(video)==bool,'Use de 1 a 120 segundos e até seis fotos.')
    exige(motor in ('anime','anime-neural','auto',*tomadas.GERACAO,*tomadas.GUIA,'prancha') and qualidade in STEPS,'Motor ou qualidade inválidos.')
    c=recursos if recursos is not None else capacidades(True)
    p=norm(prompt)
    exige(not re.search(r'(?<!\w)(?:falando|dublagem|dublad[oa]|narra[cç]ao|locu[cç]ao|com musica|legendas?|trilha sonora)\b',re.sub(r'\bsem (?:dublagem|locucao|musica|legendas?|narracao|trilha sonora)\b','',p)),
          'Esta produção não sintetiza voz, música nem legendas. Faça a sonorização e legendagem em etapa separada.')
    exige(not re.search(r'@video(?!1\b)',p) and ('@video1' not in p or video),'Falta o vídeo indicado.')
    exige(all(1<=int(n)<=fotos for n in re.findall(r'@image(\d+)',p)),'Falta uma foto citada no pedido.')
    grade=re.search(r'\b(\d{1,2})\s*[x×]\s*(\d{1,2})\b',p)
    group=bool(re.search(r'\b(prancha|mosaico|sprites?|folha de poses|sequencia de poses|poses consecutivas|sequencia de desenhos|interpolar)\b',p))
    swap=bool(re.search(r'\b(?:troqu\w*|troca\w*|substitu\w*|no lugar|recri\w*|refaca|refazer|transfer\w*|transfir\w*|redesenh\w*|replace|recast|face ?swap)\b',p))
    partes=[t.strip() for t in prompt.split('|')]
    exige(all(partes),'Há um plano vazio. Informe uma ação entre os cortes.')
    exige(not (video or group or motor=='prancha') or not re.search(r'->|→',prompt),'O guia e a prancha já definem a ordem dos movimentos.')
    exige(1<=len(partes)<=min(32,segundos),'Separe até 32 planos com |, reservando ao menos um segundo para cada.')
    if motor in ('anime','anime-neural'):
        exige(not (video or fotos or group or len(partes)!=1),'Para anime use um pedido de luta com o elenco do acervo, sem anexos.')
    estilo=re.sub(r'^(?:por favor )?anime (?=(?:a |o |uma |um |esta |essa |este |esse ))','',p)
    if motor=='auto' and fotos==1 and not (video or group) and re.search(r'\b(?:anime|manga|animegen|anisora)\b',estilo):
        explicit=[x for x in tomadas.ANIME_I2V if re.search(r'\b'+x+r'\b',p)]
        exige(len(explicit)<=1,'Escolha um motor de anime por solicitação.')
        motor=explicit[0] if explicit else next((x for x in tomadas.ANIME_I2V if c.get(x)),'animegen')
    if motor=='anime-neural':
        motor=next((x for x in (*tomadas.ANIME_I2V,'fastwan') if c.get(x)),None)
        exige(motor,'ANIME_NEURAL_AUSENTE: configure AnimeGen ou AniSora. FASTWAN_AUSENTE.')
        import anime_neural
        return anime_neural.preparar(prompt,segundos,formato,semente,interno,coreografia,motor)
    if motor in tomadas.ANIME_I2V:
        exige(not (video or group or pede_elenco(p) or (swap and not re.search(r'\btroc\w* (?:de )?(?:golpes|socos|chutes)\b',p))) and fotos<=1,
              'AnimeGen e AniSora recebem uma cena inicial ou um duelo do acervo. Não fazem troca de elenco por vídeo.')
        exige(c.get(motor),motor.upper()+'_AUSENTE: confira os arquivos do modelo de anime selecionado.')
        if not fotos:
            exige(len(partes)==1,'Para o diretor use uma cena por pedido ou envie uma imagem inicial.')
            import anime_neural
            return anime_neural.preparar(prompt,segundos,formato,semente,interno,coreografia,motor)
        exige(coreografia=='livre','Com uma imagem inicial, descreva a ação no texto.')
        return dict(motor=motor,tipos=[motor]*len(partes),planos=partes,experimental=True,desenhar=False,
                    observacao=NOMES[motor]+'. Uma imagem inicial. Revise o traço, os rostos e o movimento.')
    if motor=='fastwan':
        exige(not (video or group or swap or pede_elenco(p)) and fotos<=1,
              'FastWan recebe texto ou uma imagem. Para transferência use um guia e SCAIL.')
        exige(c.get('fastwan'),'FASTWAN_AUSENTE: confira FastWan 2.2 5B, VAE 2.2, umT5 e sd-cli. Sem substituição.')
        return dict(motor=motor,tipos=[motor]*len(partes),planos=partes,experimental=True,desenhar=False,
                    observacao='FastWan 2.2 TI2V 5B, três passos. Revise identidade e ação.')
    if video or motor in ('scail-2','scail-cpu','multianimate'):
        exige(video and fotos in (1,2),'Para a transferência envie um vídeo e uma foto por ator, de um a dois, da esquerda para a direita.')
        exige(fotos==2 or not re.search(r'\b(?:dois|duas|ambos|ambas|2) (?:atores|personagens|lutadores)\b',p),'Envie uma referência para cada um dos dois atores.')
        exige(not group and len(partes)==1 and motor not in ('wan','prancha'),'A transferência usa o vídeo como guia de tempo e cortes.')
        exige(not re.search(r'\b(?:sem|nao) (?:trocar|troque|troca|substituir|substitua|alterar)\b',p),'O modo de transferência exige trocar o elenco. Para cortes use Codex.')
        exige(swap or pede_elenco(p) or re.search(r'\b(anim\w*|coreografia)\b',p) or motor!='auto','Para cortes use Codex. Para transferência descreva qual ator deve ser substituído.')
        if motor=='auto':motor=next((x for x in c.get('gpu',[]) if x!='multianimate' or fotos==2),'scail-cpu')
        exige(c.get('cast_cpu') if motor=='scail-cpu' else motor in c.get('gpu',[]),'O motor de transferência solicitado não está disponível. Nenhum elenco foi substituído.')
        exige(motor!='multianimate' or fotos==2,'MultiAnimate requer dois atores.')
        return dict(motor=motor,planos=[prompt],experimental=True,observacao='Uma foto por ator em ordem da esquerda para a direita. Inferência pode levar horas. Confira identidade e contatos.')
    exige(not (pede_elenco(p) or swap and re.search(r'@video|no lugar|substitu|personage|elenco|face ?swap|recast',p)),'Para trocar personagens envie também o vídeo de origem.')
    if motor=='prancha' or group:
        exige(len(partes)==1 and motor!='wan' and (fotos>=2 and not grade or fotos==1 and grade),'Envie uma prancha com grade, por exemplo 2x4, ou fotos de poses consecutivas.')
        g=list(map(int,grade.groups())) if grade else [1,1]
        exige(min(g)>=1 and 2<=g[0]*g[1]*fotos<=96 and max(g)<=16,'Use uma grade de 2 a 96 desenhos, até 16 por linha ou coluna.')
        exige(c['pranchas'],'RIFE indisponível para esta sequência.')
        return dict(motor='prancha',grade=g,planos=[prompt],experimental=False)
    exige(fotos<=1,'Para várias imagens especifique sequência de poses ou envie um vídeo guia com as referências.')
    import intencoes
    if not fotos and motor in ('auto','anime') and c.get('anime'):
        from diretor_auto import candidato
        if motor=='anime' or candidato(prompt):
            import producao_dirigida
            try:return producao_dirigida.preparar(prompt,segundos,formato,semente,interno,coreografia)
            except ValueError as exc:raise Pedido(str(exc)) from exc
    exige(motor!='anime','O diretor de anime está indisponível.')
    # Only use an authored scene when its entire request is covered.
    def escolher(s):
        if fotos or motor=='wan':return 'wan'
        t=norm(s).strip(' .!?')
        t=re.sub(r'^(?:gere |crie |mostre |faca |renderize )?(?:(?:um |uma )?(?:video de |cena de |animacao de ))?(?:um |uma |a |o )?','',t)
        for token,pat in [('supernova',r'(?:explosao (?:de (?:uma )?)?)?supernova(?: com colapso e onda de choque)?'),
          ('buraco_negro',r'buraco negro(?: com disco de acrecao)?'),('orbita',r'planeta(?: girando)? com (?:um )?satelite(?: em orbita| orbitando)?'),
          ('estrela',r'estrela(?: com superficie turbulenta)?'),('duelo',r'(?:duelo|luta)(?: de anime)? (?:com |entre )?hana (?:e|vs\.?|contra) vesper(?: na arena do eclipse)?')]:
            if re.fullmatch(pat,t):return token
        return intencoes.espaco(s,segundos) or 'wan'
    tipos=[escolher(q) for q in partes]
    if consultar_fluxo and 'wan' in tipos and all(x=='wan' or x in tomadas.ESPACO for x in tipos):
        return dict(consultar_fluxo=True,tipos=tipos)
    if 'wan' in tipos:
        exige(c.get('wan') and (not fotos or c.get('wan_foto')),'O pedido exige geração neural Wan, indisponível neste servidor. Nenhum vídeo genérico será criado.')
        exige(not re.search(r'\b(?:mosaico|prancha)\b',p),'Indique as dimensões da prancha.')
    return dict(motor=tipos[0] if len(tipos)==1 else 'sequencia',tipos=tipos,planos=partes,experimental='wan' in tipos,
                desenhar=bool('wan' in tipos and not fotos and c.get('imagem')),
                observacao='Geração local experimental. Confira a fidelidade do elenco.' if 'wan' in tipos else 'Animação procedural dirigida.')

def _run(cmd,cancel,erro,*,env=None,cwd=None,timeout=None,progresso=None):
    if cancel():raise InterruptedError()
    t=time.monotonic()
    with sp.Popen([str(x) for x in cmd],cwd=cwd,env=env,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,
                  creationflags=getattr(sp,'CREATE_NO_WINDOW',0)) as proc:
        try:
            while proc.poll() is None:
                if cancel():raise InterruptedError()
                if timeout and time.monotonic()-t>timeout:raise Pedido(erro+' Tempo esgotado.')
                if progresso:progresso(time.monotonic()-t)
                time.sleep(.35)
        finally:
            if proc.poll() is None:proc.kill()
            proc.wait()
        exige(proc.returncode==0,erro+f' Código de saída {proc.returncode}.')

def _ff(args,cancel):
    import midia
    _run([*midia.BASE,'-y','-filter_threads','2','-threads','2',*args],cancel,'Falha ao finalizar os quadros no FFmpeg.',timeout=420)

def _env(folder):
    e={k:v for k,v in os.environ.items() if k in ('PATH','LANG','SYSTEMROOT','WINDIR','LD_LIBRARY_PATH')}
    e.update(HOME=str(folder),TMPDIR=str(folder),TMP=str(folder),TEMP=str(folder),HF_HUB_OFFLINE='1',
             TRANSFORMERS_OFFLINE='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='3',OMP_NUM_THREADS='3',
             TOKENIZERS_PARALLELISM='false')
    return e

def _timed(text,cb):
    def tick(seconds):
        cb(min(.87,.87*seconds/(seconds+300)),f'{text} · {int(seconds//60)} min {int(seconds%60):02}s')
    return tick

def _span(cb,lo,hi):
    return lambda p,s:cb(lo+(hi-lo)*min(1,max(0,p)),s)

def _size(w,h,q):
    spec=os.getenv('CROSSING_NATIVE_'+q.upper())
    if spec is not None:
        from resolucao import dimensoes
        x,y=dimensoes(spec)
        if w==h:return y,y
        return (x,y) if w>h else (y,x)
    side={'previa':256,'producao':448,'alta':704}[q]
    if w==h:return (side*3//4,)*2
    short=round(side*9/16/32)*32
    return (side,short) if w>h else (short,side)

def _desenhar(text,folder,w,h,q,seed,cb,cancel):
    import imagem_prompt
    from PIL import Image, ImageStat
    style='anime' if re.search(r'\b(anime|manga|cel shading)\b',norm(text)) else 'livre'
    aspect='quadrado' if w==h else 'horizontal' if w>h else 'vertical'
    brief=re.sub(r'[<>\\/\x00-\x1f]',' ',text).strip().replace('__',' ')
    config=imagem_prompt._pedido(brief[:650],style,aspect,'previa' if q=='previa' else 'final',seed)
    exe,weights,_=imagem_prompt._arquivos()
    file=imagem_prompt._processar(exe,weights,folder,config,cb,cancel)
    with Image.open(file) as im:
        exige(max(ImageStat.Stat(im.convert('RGB')).stddev)>3,'Desenho inicial sem detalhes. Revise a descrição.')
    return file

def _wan(text,ref,folder,seconds,w,h,q,seed,cb,cancel,*,fast=False,anime=None):
    width,height=_size(w,h,q)
    if anime is not None:
        exige(anime in tomadas.ANIME_I2V and ref and not fast,'O gerador de anime requer uma imagem inicial.')
    control=folder.parent/(ref.stem+'-contexto') if not anime and not fast and ref and ref.parent==folder.parent and ref.name.startswith('continuidade-') else None
    overlap=4 if control and control.is_dir() else 0
    count=4*math.ceil(seconds*16/4)+1+overlap
    cfg=_env(folder)
    cfg['LD_LIBRARY_PATH']=str(SD.parent)
    prompt=folder/'prompt.txt'
    # Model prompts are data, never command options or DGL expressions.
    desc=re.sub(r'[<>\x00-\x1f]',' ',text).strip()
    model=FAST if fast else VACE
    if anime:
        model=ANISORA if anime=='anisora' else ANIMEGEN/'I2V_low_noise_Q4_K_M.gguf'
        desc='Japanese anime style, '+desc
        if anime=='animegen':
            desc+=' <lora:low_noise_model:1><lora:|high_noise|high_noise_model:1>'
    prompt.write_text(desc,encoding='utf8')
    args=[SD,'-M','vid_gen','--diffusion-model',model,'--t5xxl',T5,'--vae',FAST_VAE if fast else VAE,'--mmap',
          '-W',width,'-H',height,'--video-frames',count,'--fps',16,'-t',3,'--seed',seed,'--batched-cfg','off',
          '--prompt-file',prompt,'-o',folder/'frame-%03d.png']
    if anime=='animegen':
        args+=['--high-noise-diffusion-model',ANIMEGEN/'I2V_high_noise_Q4_K_M.gguf',
               '--lora-model-dir',ANIMEGEN,'--lora-apply-mode','forward','--cfg-scale',1,
               '--sampling-method','euler','--flow-shift',3,'--steps',4,'--high-noise-steps',-1,
               '--moe-boundary',0.9,'--sigmas','1,0.90012,0.75037,0.501,0','-n','3d, cg, photo, stop, wait']
    elif anime=='anisora':
        args+=['--clip_vision',VISION,'--cfg-scale',1,'--sampling-method','euler','--steps',8,'--flow-shift',5]
    elif fast:
        args+=['--steps',3,'--cfg-scale',1,'--sampling-method','lcm','--sigmas','1,0.757,0.522,0']
    else:
        args+=['--steps',STEPS[q],'--cfg-scale',5.5,'--sampling-method','euler','--flow-shift',3,
               '-n','still, static image, watermark, deformed hands, duplicated limbs, ghosting, blurry, frozen']
    if width*height*count>3_000_000:
        args+=['--vae-tiling','--vae-tile-size','256x256']
    if ref:
        from PIL import Image,ImageOps
        with Image.open(ref,formats=('JPEG','PNG','WEBP')) as pic:
            exige(pic.width*pic.height<=32000000,'Referência acima de 32 megapixels.')
            rgb=ImageOps.exif_transpose(pic).convert('RGBA')
            bg=Image.new('RGB',rgb.size,(128,128,128))
            bg.paste(rgb,mask=rgb.getchannel('A'))
            ImageOps.pad(bg,(width,height),color=(128,128,128)).save(folder/'anchor.png')
        args+=['-i',folder/'anchor.png']
    if overlap:args+=['--control-video',control]
    model=NOMES[anime or ('fastwan' if fast else 'wan')]
    _run(args,cancel,model+' não concluiu a tomada.',env=cfg,cwd=folder,progresso=_timed('Gerando vídeo neural com '+model,cb))
    files=sorted(folder.glob('frame-*.png'))
    exige(len(files)==count,model+' não produziu todos os quadros pedidos.')
    out=folder/'wan.mp4'
    ajustar=['-vf',f'trim=start_frame={overlap},setpts=PTS-STARTPTS'] if overlap else []
    _ff(['-framerate','16','-i',folder/'frame-%03d.png',*ajustar,'-c:v','libx264','-crf','13','-pix_fmt','yuv420p','-threads','2',out],cancel)
    return out

def _scail(guia,fotos,pasta,inicio,frames,text,w,h,q,seed,cb,cancel,*,guia_frames):
    import transferencia_auto
    cb(.02,'Separando o elenco e conferindo as máscaras')
    transferencia_auto.preparar(guia,fotos,pasta,inicio,guia_frames/16,
                                 cancelar=cancel,quadros_saida=frames)
    width,height=_size(w,h,q)
    env=_env(pasta)
    steps=STEPS[q]
    args=[CPU/'.venv/bin/python','-IBu',CPU/'runner.py']
    for stage,opts,frac in [('prep',['--frames',frames,'--width',width,'--height',height],.09),
                            ('text',['--prompt='+text],.18),
                            ('render',['--steps',steps,'--seed',seed],.22),
                            ('decode',[],.95)]:
        def tick(t):
            metrics=pasta/'metrics.json'
            n=0
            if stage=='render' and metrics.exists():
                try:n=len(json.loads(metrics.read_bytes())['seconds'])
                except (OSError,ValueError,KeyError):pass
            cb(frac+.70*n/steps,'SCAIL-2 · '+stage+f' · {n}/{steps} · {round(t/60)} min')
        _run([*args,stage,pasta,*opts],cancel,'SCAIL-2 não concluiu a etapa '+stage+'. Verifique a memória do servidor.',cwd=pasta,env=env,progresso=tick)
    return pasta/f'test-{steps}.mp4'

def _poses(fotos,grade,pasta,seconds,w,h,cb,cancel,*,inicio_quadro=0,total_quadros=None,quadros_trecho=None):
    import cv2 as cv
    import numpy as np
    import acabamento_acao as post
    import rife3d
    from PIL import Image,ImageOps
    nx,ny=grade
    rw,rh=(w//2,h//2)
    frames=[]
    for path in fotos:
        with Image.open(path,formats=('PNG','JPEG','WEBP')) as img:
            exige(img.width*img.height<=32000000,'Imagem acima do limite de 32 megapixels.')
            im=ImageOps.exif_transpose(img).convert('RGB')
            cw,ch=im.width//nx,im.height//ny
            exige(min(cw,ch)>=48,'Há menos de 48 pixels em uma dimensão da pose. Confira a grade.')
            for y in range(ny):
                for x in range(nx):
                    cell=im.crop((x*cw+2,y*ch+2,(x+1)*cw-2,(y+1)*ch-2))
                    frames.append(cv.cvtColor(np.asarray(ImageOps.pad(cell,(rw,rh),color=(12,16,24))),cv.COLOR_RGB2BGR))
    n=total_quadros or round(24*seconds)
    fim=inicio_quadro+(quadros_trecho or n)
    exige(0<=inicio_quadro<fim<=n,'Janela da prancha inválida.')
    exige(len(frames)<=n,'Use um tempo maior para mostrar todas as poses.')
    marks=np.rint(np.linspace(0,n-1,len(frames))).astype(int)
    import cadencia_adaptativa
    model=cadencia_adaptativa._rede(cancel)
    writer=cv.VideoWriter(str(pasta/'intra.avi'),cv.VideoWriter_fourcc(*'MJPG'),24,(rw,rh))
    exige(writer.isOpened(),'Codificador intermediário ausente.')
    skipped=[]
    made=0
    try:
        for j,(a,b) in enumerate(zip(frames,frames[1:])):
            count=int(marks[j+1]-marks[j])
            lo=max(0,inicio_quadro-marks[j])
            hi=min(count,fim-marks[j])
            if hi<=lo:continue
            data,reason=post.proteger_intervalo(a,b,*post.campos(a,b))
            # Holding unrelated drawings would silently turn the result into a slideshow.
            if not data and count>5:skipped.append((j+1,reason))
            mask=post.fundo_estavel(a,b)
            for k in range(lo,hi):
                if cancel():raise InterruptedError()
                cb((marks[j]+k-inicio_quadro)/(fim-inicio_quadro),'Animando pose '+str(j+1))
                if k and data is not None:
                    exige(not model.meio or count==2,'Esta versão de RIFE exige uma exposição dupla.')
                    frame=post.ancorar(model.quadro(a,b,k/count),a,mask)
                    made+=1
                else:frame=a
                writer.write(frame)
        if fim==n:writer.write(frames[-1])
    finally:writer.release()
    exige(not skipped,'Faltam desenhos intermediários depois das poses '+', '.join(str(k) for k,r in skipped[:12])+'. A sequência teria saltos ou deformações.')
    exige(made or len(frames)>=n*.75,'As poses não permitem interpolação contínua. Envie mais desenhos da mesma tomada.')
    out=pasta/'poses.mp4'
    _ff(['-i',pasta/'intra.avi','-c:v','libx264','-pix_fmt','yuv420p','-threads','2',out],cancel)
    return out

def _review(path,cancel,neural=False):
    from cadencia_visual import CadenciaVisual
    from estabilidade import Estabilidade
    cadence=CadenciaVisual()
    estabilidade=Estabilidade()
    import cv2 as cv
    import numpy as np
    v=cv.VideoCapture(str(path))
    try:
        fps=v.get(cv.CAP_PROP_FPS)
        old=None
        diffs=cadence.diferencas;edges=[];details=[]
        runs=still=0
        while v.grab():
            if cancel():raise InterruptedError()
            ok,im=v.retrieve()
            exige(ok,'Decodificação incompleta.')
            mini=cv.resize(im,(160,90),interpolation=cv.INTER_AREA)
            if neural:
                gray=cv.cvtColor(mini,cv.COLOR_BGR2GRAY)
                estabilidade.observar(gray,len(diffs)+(2 if old is not None else 1))
                edges.append(float(np.count_nonzero(cv.Canny(cv.GaussianBlur(gray,(3,3),.8),50,110))/gray.size))
                details.append(float(np.abs(cv.Laplacian(gray,cv.CV_32F)).mean()))
            if old is not None:
                change=cadence.observar(mini,old)
                still=still+1 if change<.55 else 0
                runs=max(runs,still)
            old=mini
        exige(fps>0 and len(diffs)>1,'O motor não entregou vídeo legível.')
        motion=float(np.mean(np.array(diffs)>=.55))
        blank=bool(edges and np.median(edges)<.002)
        # A reference can dissolve into moving colour fields. Check one
        # continuous take at a time. Do not flag a brief smear on impact.
        streak=longest=0
        if edges and edges[0]>=.02 and details[0]>=5:
            for edge,detail in zip(edges[1:],details[1:]):
                streak=streak+1 if edge<.28*edges[0] and detail<.35*details[0] else 0
                longest=max(streak,longest)
        detail_loss=longest>=max(4,math.ceil(.30*fps),math.ceil(.25*len(edges)))
        timing=cadence.resumo(fps)
        return dict(quadros=len(diffs)+1,fps=round(fps,3),variacao=round(motion,4),pausa_s=round(runs/fps,3),
                    exposicoes_similares_pct=round((1-motion)*100,2),repeticoes_quase_exatas_pct=round(100*sum(d<.09 for d in diffs)/len(diffs),2),
                    sem_contornos=blank,perda_detalhe=detail_loss,baixa_definicao_quadros=longest,
                    estabilidade=estabilidade.resumo() if neural else None,
                    cadencia_visual=timing,
                    revisar=bool(blank or detail_loss or motion<.20 or runs/fps>1.15 or timing['alertas']))
    finally:v.release()

def _divisao(count,limit=80):
    return tomadas.dividir(count,limit)

def _programar(plan,guia,duracao,inicio,cancel):
    cortes=None
    if guia:
        import transferencia_auto
        cortes=transferencia_auto.dividir(guia,inicio,duracao,cancelar=cancel)
    try:return tomadas.programar(plan,duracao,cortes)
    except ValueError as exc:raise Pedido(str(exc)) from exc

def _descrever(plan,shots):
    plan['tomadas']=[s.resumo(i+1) for i,s in enumerate(shots)]
    plan['acoes']=list(dict((s.cena,s.texto) for s in shots).values())

def _shots(plan,guia,duracao,inicio,cancel):
    for s in _programar(plan,guia,duracao,inicio,cancel):
        yield s.motor,s.texto,s.segundos,s.origem,s.inferencia

def _join(parts,dst,w,h,seconds,guia,inicio,cancel,*,audio=None,terminais=(),qualidade='producao',relatorio=None):
    import midia
    args=[];filters=[];pairs=[]
    # Match every cut to the same 24/30 fps timeline, not the GOP boundary.
    fps=30 if all(k=='duelo' for _,_,k in parts) else 24
    manter=audio or guia
    elapsed=0;entradas=0
    for i,(path,span,kind) in enumerate(parts):
        begin=round(elapsed*fps)
        elapsed+=span
        frames=round(elapsed*fps)-begin
        info=midia.sondar(path)
        vi=ai=entradas
        entradas+=1
        convertido=False
        report=None
        if kind=='comfyui' or kind in tomadas.GERACAO or kind in tomadas.GUIA:
            from cadencia_adaptativa import converter
            novo=dst.parent/f'{dst.stem}-cadencia-{i}.mp4'
            report=converter(path,novo,frames,fps,qualidade,cancel,terminal=i in terminais)
            convertido=report['usado']
            if relatorio is not None:relatorio.append(dict(plano=i+1,**report))
        args+=['-threads','1',*midia.entrada(novo if convertido else path)]
        if convertido and info['audio'] and not manter:
            ai=entradas
            entradas+=1
            args+=['-threads','1',*midia.entrada(path)]
        fit=f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1'
        if convertido or (report and report['metodo']=='nativo'):
            # The interpolator already consumed the endpoint. A native 4n+1
            # shot still has it, so trim on frame count before concatenation.
            clock=f'trim=end_frame={frames},settb=AVTB,setpts=N/({fps}*TB)'
        else:
            dur=info['duracao']
            trim=''
            if report:
                usable=report['quadros_origem']-int(report['ancora_terminal'])
                dur=usable/report['fps_origem']
                trim=f'trim=end_frame={usable},'
            clock=(f'{trim}settb=AVTB,setpts={frames/fps/dur:.10f}*(PTS-STARTPTS),fps={fps},'
                   f'tpad=stop_mode=clone:stop_duration=0.2,trim=end_frame={frames},setpts=PTS-STARTPTS')
        filters.append(f'[{vi}:v]{clock},{fit},format=yuv420p[v{i}]')
        if not manter:
            stream=f'[{ai}:a:0]aresample=48000,aformat=channel_layouts=stereo,apad' if info['audio'] else 'anullsrc=r=48000:cl=stereo'
            filters.append(stream+f',atrim=end_sample={frames*(48000//fps)},asetpts=PTS-STARTPTS[a{i}]')
        pairs.append(f'[v{i}]'+('' if manter else f'[a{i}]'))
    filters.append(''.join(pairs)+f'concat=n={len(parts)}:v=1:a={int(not manter)}[v]'+('' if manter else '[a]'))
    if manter:args+=midia.entrada(manter,0 if audio else inicio)
    _ff([*args,'-filter_complex_threads','2','-filter_complex',';'.join(filters),'-map','[v]','-map',f'{entradas}:a:0?' if manter else '[a]',
        '-t',seconds,'-ar','48000','-ac','2','-map_metadata','-1','-map_chapters','-1','-c:v','libx264','-crf','17','-threads','3','-preset','veryfast',
        '-r',fps,'-fps_mode','cfr','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart',dst],cancel)
    return fps

@contextmanager
def _vaga(plan,progress,cancel):
    shared=BASE/'inferencia.lock'
    if os.name=='posix' and plan['experimental'] and shared.is_file():
        import tarefas
        with shared.open('rb') as stream:
            progress(.008,'Aguardando o motor neural compartilhado')
            tarefas.reservar(stream,cancel)
            yield
    else:
        yield

def _digest(path,cancel):
    h=hashlib.sha256()
    with path.open('rb') as src:
        for chunk in iter(lambda:src.read(1024*1024),b''):
            if cancel():raise InterruptedError()
            h.update(chunk)
    return h.hexdigest()

def _modelo(kind,desenhar):
    arquivos=[]
    if kind in tomadas.ANIME_I2V:
        arquivos=[SD,T5,VAE]+[p for p,_ in ANIME_FILES[kind]]
    if kind=='fastwan':arquivos=[FAST,T5,FAST_VAE,SD]
    if kind=='wan':
        arquivos=[VACE,T5,VAE,SD]
        if desenhar:arquivos+=[SD.parent/'dream8.safetensors',SD.parent/'taesd.safetensors']
    if kind=='prancha':arquivos=[f.BASE/'modelos/rife49.onnx']
    if kind=='scail-cpu':arquivos=[CPU/'runner.py',CPU/'weights/SCAIL-2-Q4_K_M.gguf',T5,VAE]
    for nome in ('autonomia','cenas_autonomas','tomadas','emendas','intencoes','continuidade_auto','duelo','astrofisica','transferencia_auto'):
        arquivos.append(Path(__file__).with_name(nome+'.py'))
    versoes=[]
    for p in arquivos:
        if p.is_file():
            st=p.stat()
            versoes.append((p.name,st.st_size,st.st_mtime_ns))
    if kind in (*tomadas.GERACAO,'scail-cpu'):
        versoes.append(('native',*(os.getenv('CROSSING_NATIVE_'+q.upper()) for q in STEPS)))
    return versoes

def _chave_espaco(motor,texto,quadros,largura,altura,qualidade,semente):
    """A full procedural scene is independent of its position on the timeline."""
    import intencoes
    import retomada_tomadas
    from versao import VERSAO
    return retomada_tomadas.chave(dict(versao=VERSAO,motor=motor,quadros=quadros,
        orbital=motor=='buraco_negro' and intencoes.orbital(texto),semente=semente,
        resolucao=[largura,altura],qualidade=qualidade,modelos=_modelo(motor,False)))


def _refazer(valores,n):
    if valores is None:return set()
    exige(isinstance(valores,list) and len(valores)<=n and all(type(i)==int and 1<=i<=n for i in valores),
          'Indique números de tomadas existentes, começando em 1.')
    return set(valores)

def _render(s,folder,elenco,guia,identity,plan,w,h,q,key,notify,cancel):
    if s.motor in tomadas.ANIME_I2V:
        return _wan(s.texto,identity,folder,s.segundos,w,h,q,key,notify,cancel,anime=s.motor)
    if s.motor=='fastwan':
        return _wan(s.texto,identity,folder,s.segundos,w,h,q,key,notify,cancel,fast=True)
    if s.motor=='wan':
        if not identity and plan['desenhar']:
            identity=_desenhar(s.texto,folder,w,h,q,key,_span(notify,0,.12),cancel)
        return _wan(s.texto,identity,folder,s.segundos,w,h,q,key,_span(notify,.12,.97),cancel)
    if s.motor=='scail-cpu':
        return _scail(guia,elenco,folder,s.origem,s.inferencia,s.texto,w,h,q,key,notify,cancel,
                      guia_frames=s.n)
    if s.motor in ('scail-2','multianimate'):
        import transferencia_auto
        return transferencia_auto.executar_gpu(s.motor,guia,elenco,folder,s.origem,s.inferencia,s.texto,key,cancel)
    if s.motor=='prancha':
        return _poses(elenco,plan['grade'],folder,s.segundos,w,h,notify,cancel,**s.janela(24))
    import cenas_autonomas
    src=folder/'cena.mp4'
    import intencoes
    opcoes={'orbital':True} if s.motor=='buraco_negro' and intencoes.orbital(s.texto) else {}
    cenas_autonomas.renderizar(s.motor,src,s.segundos,w,h,key,progresso=notify,cancelar=cancel,**opcoes,
                               **s.janela(30 if s.motor=='duelo' else 24))
    return src

def _verificar(src,s,anterior,cancel):
    import emendas
    check=_review(src,cancel,s.motor in tomadas.GERACAO or s.motor in tomadas.GUIA)
    if check.get('perda_detalhe'):
        return check,'Perda persistente de contornos e detalhes'
    if check['revisar']:
        alertas=(check.get('cadencia_visual') or {}).get('alertas')
        if alertas:return check,', '.join(alertas)
        return check,'Sem contornos reconhecíveis' if check['sem_contornos'] else 'Pouco movimento'
    if s.motor in tomadas.GUIA:expected=s.inferencia
    elif s.motor in tomadas.GERACAO:expected=4*math.ceil(s.segundos*4)+1
    else:expected=s.janela(30 if s.motor=='duelo' else 24)['quadros_trecho']
    if check['quadros']!=expected:return check,'Quantidade de quadros divergente'
    if s.ligacao=='continua':
        cut=emendas.avaliar(anterior,src,cancel)
        check['emenda']=cut['estado']
        if cut['revisar']:return check,cut['motivo']
    return check,''

def _preflight_audio(nome,seconds):
    if not nome:return None
    import midia
    path=f.recurso(nome,f.AUDIOS)
    # Read at most the requested range. Truncation or undecodable audio must
    # be reported before an expensive video is started.
    with tempfile.TemporaryDirectory(prefix='crossing-audio-') as td:
        pcm=Path(td)/'audio.raw'
        _ff([*midia.entrada(path),'-t',seconds,'-map','0:a:0','-ac','1','-ar','8000','-f','s16le',pcm],lambda:False)
        exige(pcm.stat().st_size>=seconds*16000-32,'A faixa contínua é mais curta que o filme.')
    return path

def produzir(op,progress,cancel):
    if 'roteiro' in op:
        from decupagem_ia import executar
        return executar(op,progress,cancel)
    import midia
    import retomada_tomadas as cache
    prompt,seconds=op['prompt'],op['segundos']
    fotos=[f.recurso(p,f.FOTOS) for p in op.get('fotos') or []]
    guia=f.recurso(op['video'],('.mp4','.mov')) if op.get('video') else None
    q=op.get('qualidade','producao')
    seed=op.get('semente',42)
    plan=planejar(prompt,bool(guia),len(fotos),seconds,motor=op.get('motor','auto'),qualidade=q,formato=op['formato'],semente=seed,interno=True,
                  coreografia=op.get('coreografia','livre'))
    if op.get('gerador') and plan.get('gerador')!=op['gerador']:
        raise Pedido('O gerador escolhido mudou após a validação. Valide novamente.')
    if op.get('assinatura') and plan.get('assinatura')!=op['assinatura']:
        raise Pedido('O acervo ou a seleção mudou depois da validação. Verifique o novo plano e envie novamente.')
    start=op.get('inicio',0.)
    exige(type(seed)==int and 0<=seed<=SEEDS and type(start) in (int,float) and 0<=start<=90 and (guia or not start),'Início ou semente inválidos.')
    exige(op['formato'] in RATIOS,'Formato inválido.')
    w,h=RATIOS[op['formato']]
    if op.get('nativa'):
        exige(op['nativa']==list(_size(w,h,q)),'A resolução nativa mudou. Valide o plano novamente.')
    progress(.01,'Conferindo mídia, duração e cortes')
    if cancel():raise InterruptedError()
    audio=_preflight_audio(op.get('audio_continuo'),seconds)
    if q=='previa' and min(w,h)>360:w,h=w//2,h//2
    if plan['motor']=='anime-neural':
        import anime_neural
        return anime_neural.produzir(plan,op,w,h,progress,cancel,audio)
    if plan['motor']=='anime':
        import producao_dirigida
        return producao_dirigida.produzir(plan,op,w,h,progress,cancel,audio)
    if guia:exige(midia.sondar(guia)['duracao']+.035>=seconds+start,'O vídeo é mais curto que o trecho solicitado.')
    shots=_programar(plan,guia,seconds,start,cancel)
    redo=_refazer(op.get('refazer'),len(shots))
    usar=op.get('reutilizar',True)
    exige(type(usar)==bool,'Informe reutilizar como booleano.')
    hashes=[_digest(p,cancel) for p in fotos+([guia] if guia else [])] if usar else []
    with _vaga(plan,progress,cancel),tempfile.TemporaryDirectory(prefix='crossing-producao-') as td:
        work=Path(td).resolve()
        parts=[];reviews=[];terminais=set()
        orders=[tuple(range(len(fotos)))]*len(shots)
        if guia and len(fotos)==2 and len(shots)>1:
            import transferencia_auto
            progress(.02,'Conferindo a posição dos dois atores depois dos cortes')
            orders=transferencia_auto.ordem_entre_planos(guia,[s.origem for s in shots],cancel)
        for i,s in enumerate(shots):
            if cancel():raise InterruptedError()
            kind=s.motor
            neural=kind in tomadas.GUIA or kind in tomadas.GERACAO
            elenco=[fotos[n] for n in orders[i]]
            cb=_span(progress,.04+.86*i/len(shots),.04+.86*(i+1)/len(shots))
            def notify(v,msg):cb(v,f'Tomada {i+1}/{len(shots)} · '+msg)
            notify(0.,kind)
            anterior=parts[-1][0] if parts else None
            anchor=fotos[0] if fotos else None
            ancora_hash=None
            contexto=None
            if kind in tomadas.GERACAO and s.ligacao=='continua':
                anchor=work/f'continuidade-{i}.png'
                from continuidade_auto import condicionar
                controle=work/(anchor.stem+'-contexto') if kind=='wan' and os.getenv('CROSSING_VACE_CONTEXTO')=='1' else None
                contexto=condicionar(anterior,anchor,cancel,controle=controle)
                exige(anchor.is_file(),'Não foi possível ancorar o próximo plano.')
                terminais.add(i-1)
                ancora_hash=_digest(anchor,cancel)
            # Procedural windows must share one seed. A new seed at each cut
            # would reset the sky, particles and sound field.
            base=(seed+1009*(i if neural else s.cena-1))%SEEDS
            signature=cache.chave(dict(v=2,trecho=vars(s),grade=plan.get('grade'),resolucao=[w,h],qualidade=q,
                semente=base,midia=hashes,ordem=orders[i],ancora=ancora_hash,historico=contexto and contexto.get('controle_sha256'),
                modelos=_modelo(kind,plan.get('desenhar'))))
            if kind in tomadas.ESPACO and s.local==0 and s.n==s.total:
                signature=_chave_espaco(kind,s.texto,round(24*s.segundos),w,h,q,base)
            cached=work/f'cache-{i}.mp4'
            hit=usar and i+1 not in redo and cache.recuperar(signature,cached)
            attempt=0
            key=None
            reason=''
            if hit:
                try:
                    check,reason=_verificar(cached,s,anterior,cancel)
                    hit=not reason
                except ValueError:hit=False
            if hit:
                src=cached
                notify(.99,'Trecho recuperado e revisto')
            else:
                for attempt in range(1,3 if neural else 2):
                    folder=work/f'take-{i}-{attempt}'
                    folder.mkdir()
                    key=(base+attempt-1+(2 if neural and i+1 in redo else 0))%SEEDS
                    src=_render(s,folder,elenco,guia,anchor,plan,w,h,q,key,notify,cancel)
                    check,reason=_verificar(src,s,anterior,cancel)
                    if not reason:break
                    exige(neural and attempt==1,reason+f' na tomada {i+1}. Revise as referências ou o corte.')
                    notify(.02,reason+'. Refazendo só esta tomada.')
                if cancel():raise InterruptedError()
                if usar:cache.guardar(signature,src)
            parts.append((src,s.segundos,kind))
            reviews.append(dict(**s.resumo(i+1),continuidade=contexto,semente=key,tentativas=attempt,reutilizada=hit,
                                referencias=[k+1 for k in orders[i]] if guia else [],**check))
        progress(.92,'Finalizando e verificando o MP4')
        out=work/'final.mp4'
        cadencia=[]
        rate=_join(parts,out,w,h,seconds,guia,start,cancel,audio=audio,terminais=terminais,qualidade=q,relatorio=cadencia)
        info=midia.sondar(out)
        final=_review(out,cancel)
        exige(final['fps']==rate and final['quadros']==rate*seconds,'O MP4 não preservou a cadência ou o número de quadros da montagem.')
        exige(abs(info['duracao']-seconds)<.09 and info['largura']==w and info['altura']==h,'Duração ou formato divergente.')
        exige(info['audio']==(bool(audio) or not guia or midia.sondar(guia)['audio']),'A faixa de áudio não foi preservada.')
        if cancel():raise InterruptedError()
        sha=_digest(out,cancel)
        fonte=midia.publicar(out,f.pasta('gerados')/('crossing-'+f.uid()+'.mp4'))
        return dict(fonte=fonte,duracao=info['duracao'],motor=plan['motor'],planos=reviews,experimental=plan['experimental'],video_final=final,
                    reutilizadas=sum(r['reutilizada'] for r in reviews),sha256=sha,cadencia=cadencia,
                    revisao_necessaria=final['revisar'] or any(t.get('revisar') for t in cadencia+reviews),
                    audio='faixa fornecida' if audio else 'guia' if guia else 'dos trechos',
                    aviso='A verificação mede movimento, emendas e integridade. Revise identidade, anatomia e intenção artística.')

def produzir_autonomo(prompt:str,segundos:int=6,formato:Literal['16:9','9:16','1:1']='16:9',
                      fotos:list[f.Arquivo]|None=None,video:f.Arquivo|None=None,inicio:float=0,
                      qualidade:Literal['previa','producao','alta']='producao',semente:int=42,
                      motor:Literal['auto','comfyui','anime','anime-neural','animegen','anisora','wan','fastwan','scail-cpu','scail-2','multianimate','prancha']='auto',
                      validar_apenas:bool=False,audio_continuo:f.Arquivo|None=None,
                      reutilizar:bool=True,refazer:list[int]|None=None,
                      coreografia:Literal['livre','corporal','aereo','espada','poderes']='livre')->dict:
    """Produza 1 a 120 s por chamada. Consulte plano.tomadas com validar_apenas e acompanhe com tarefa.
    auto considera ComfyUI para texto ou uma foto. comfyui exige fluxo disponível. Para controles use produzir_roteiro.
    animegen ou anisora animam uma imagem ou usam o diretor do acervo quando não há foto.
    Para anime com uma imagem, auto prioriza AnimeGen e depois AniSora. O motor explícito é obrigatório na execução quando informado.
    fastwan gera a partir de texto ou uma imagem. anime-neural usa o diretor e uma âncora por corte.
    Para pedir animação neural do acervo em auto, inicie com "Anime neural:". Sem troca de motor.
    Para uma luta descreva elenco, local e ações ou peça dois personagens. Motor anime usa o acervo privado.
    Expansão de domínio em 16:9 usa gesto e estudo privados aprovados. 4 a 7 s solo, 7 a 24 s em duelo.
    Confira estudo_tecnica nas tomadas. A rede controla luz e movimento, sem desenhar novas poses.
    Para coreografia aquática em 16:9, 15 a 20 s, descreva passos na água, câmera subindo,
    Rasengan, clone, Rasenshuriken, corrida lateral, lançamento e defesa. Requer poses marcadas.
    O gesto da palma também funciona em duelos com Rasengan quando houver desenhos e tempo.
    Para um estudo de 1 a 5 s peça "anime, close das mãos de [ator] usando [técnica]".
    Consulte consultar_atlas por inserto:gesto. Cada plano traz fundo e efeitos desenhados próprios.
    Para planos individuais peça close no rosto, corrida, preparo e reação. Para manter os dois use plano conjunto contínuo.
    Com tira facial e tempo, a câmera sustenta a decisão e mostra a reação durante a carga.
    Confira interpretacao nas tomadas de rosto. Peça "cortes rápidos" para priorizar montagem curta.
    Em duelos a partir de 9 s, guardas compatíveis permitem uma abertura de corpo inteiro com câmera lateral.
    Peça "plano de apresentação" para exigir a abertura ou "sem abertura" para entrar na ação.
    Para a guarda em três ângulos peça "três ângulos". Exige vistas cadastradas. Confira avisos e enquadramentos.
    Em tomadas, veja individual, direcao_neural, selecao_neural, ritmo_neural, vistas e desenhos por ator.
    Consulte licao para o objetivo do corte e decupagem para cada vista na linha do tempo em quadros a 24 fps.
    desenhos mede as poses de origem. Uma pose sustentada pode ter câmera ativa. Confira cadencia após renderizar.
    previa reduz a resolução. | corta. Em Wan, → continua outra ação usando contexto temporal.
    Wan aceita texto ou uma referência. Transferência usa guia com uma foto por ator da esquerda para a direita.
    Para prancha indique colunas x linhas. Máximo 30 s por prancha ou duelo nativo. SCAIL CPU é experimental.
    audio_continuo substitui o som por uma faixa completa. refazer=[2] recalcula a tomada 2 e dependentes.
    reutilizar=false desliga leitura e gravação do cache privado. A validação pode pontuar poses e câmera, sem render."""
    import tarefas
    from versao import conferir
    conferir()
    op=dict(prompt=prompt,segundos=segundos,formato=formato,fotos=fotos or [],video=video,inicio=inicio,
            qualidade=qualidade,semente=semente,motor=motor,audio_continuo=audio_continuo,
            reutilizar=reutilizar,refazer=refazer,coreografia=coreografia)
    exige(formato in RATIOS and type(semente)==int and 0<=semente<=SEEDS,'Formato ou semente inválida.')
    exige(0<=inicio<=90 and (video or inicio==0),'Início inválido.')
    for foto in fotos or []:f.recurso(foto,f.FOTOS)
    params=dict(qualidade=qualidade,formato=formato,semente=semente,coreografia=coreografia)
    args=(prompt,bool(video),len(fotos or []),segundos)
    consultar=(motor=='auto' and not video and len(fotos or [])<=1
               and coreografia=='livre' and isinstance(prompt,str))
    caps=capacidades(True)
    if motor=='comfyui':
        exige(not video and coreografia=='livre','Para transferências ou poses use produzir_roteiro.')
    plan=planejar(*args,motor='wan' if motor=='comfyui' else motor,recursos=caps,
                  consultar_fluxo=consultar or motor=='comfyui',**params)
    if plan.get('consultar_fluxo'):
        from decupagem_ia import automatico,SemFluxo
        try:
            return automatico(dict(op,tipos_fluxo=plan['tipos']),validar_apenas)
        except SemFluxo:
            if motor=='comfyui' or not (caps.get('wan') or caps.get('fastwan')):raise
            if len(set(plan['tipos']))>1:
                if not caps.get('wan'):raise
            else:
                op['motor']=motor='wan' if caps.get('wan') else 'fastwan'
            plan=planejar(*args,motor=motor,recursos=caps,**params)
            plan['aviso_motor']='Sem fluxo ComfyUI pronto. Motor local selecionado: '+motor
    elif motor=='comfyui':
        raise Pedido('Para vários cortes envie produzir_roteiro.')
    if plan['motor'] in (*tomadas.GERACAO,'scail-cpu','anime-neural'):
        plan['nativa']=list(_size(*RATIOS[formato],qualidade))
        op['nativa']=plan['nativa']
    if video:
        import midia
        path=f.recurso(video,('.mp4','.mov'))
        exige(path.stat().st_size<=1024**3 and midia.sondar(path)['duracao']+.035>=inicio+segundos,'Verifique tamanho e duração do guia.')
        _descrever(plan,_programar(plan,path,segundos,inicio,lambda:False))
    _refazer(refazer,len(plan['tomadas']))
    if audio_continuo:_preflight_audio(audio_continuo,segundos)
    if validar_apenas:return dict(plano=plan,validacao='Cronograma, arquivos e pré-requisitos. Sem síntese de vídeo ou render.')
    if plan.get('assinatura'):op['assinatura']=plan['assinatura']
    if plan['motor'] in (*tomadas.GUIA,*tomadas.ANIME_I2V):op['motor']=plan['motor']
    if plan['motor']=='anime-neural':
        op['gerador']=plan['gerador']
    return dict(**tarefas.iniciar('autonomo',op),plano=plan)

def motores_autonomos()->dict:
    """Verifique geração local, interpolação e transferência. Não transfere mídia nem baixa modelos."""
    import neural
    from versao import estado
    report=neural.diagnostico()
    return dict(**capacidades(True),versoes=estado(),comfyui=[d['id'] for d in report['fluxos'] if d['disponivel']],
        roteiros='produzir_roteiro',perfis_segundos=tomadas.PERFIS,limite_tomada=7,limite_neural=5,limite_producao=120,
        geracao='animegen e anisora: anime com uma imagem ou elenco do acervo. fastwan: FastWan 2.2 5B com texto ou uma foto. anime-neural: acervo e direção por corte. wan: VACE.',
        coreografias=['livre','corporal','aereo','espada','poderes'],interpolacao='DIS e RIFE por intervalo em tomadas neurais de 6/8/15/16 fps, inclusive ComfyUI. Corte e oclusão protegidos.',
        continuidade_wan='controle VACE experimental' if os.getenv('CROSSING_VACE_CONTEXTO')=='1' else 'imagem terminal filtrada com até cinco quadros',
        direcao='| corta e → continua em Wan. Verifique plano.tomadas com validar_apenas. Consulte tarefa após enviar.',cenas=['Luta entre dois personagens na floresta com poderes','Voo na velocidade da luz','Supernova com colapso e onda de choque','Buraco negro com disco de acreção',
               'Planeta girando com satélite','Estrela com superfície turbulenta','Duelo de anime com Hana e Vesper na arena do eclipse'],
        aviso='CPU experimental, sem garantia de identidade. A detecção de arquivos não substitui um teste de inferência.')

def _cli():
    import cv2
    cv2.setNumThreads(2)
    last=0.
    def report(p,s):
        nonlocal last
        if time.monotonic()-last>1.5 or p>=.9:
            last=time.monotonic()
            print(json.dumps({'p':float(p),'msg':str(s)[:220]}),flush=True)
    try:
        op=json.load(sys.stdin)
        result=produzir(op,report,lambda:False)
        print(json.dumps({'result':result}),flush=True)
    except (ValueError,TimeoutError) as exc:
        msg=str(exc)
        if not isinstance(exc,Pedido) and ('/' in msg or '\\' in msg):msg='Não foi possível validar a mídia para esta tomada.'
        print(json.dumps({'error':msg[:380]}),flush=True)
        raise SystemExit(2)

if __name__=='__main__':_cli()
