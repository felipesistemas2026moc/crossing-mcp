"""Small supervised inbetween model for authorized video. No external weights."""
from pathlib import Path
from typing import Literal
import math
import json
import hashlib

import numpy as np
import cv2 as cv

import captura
import filme as f
import midia
import tarefas

VERSION = 1
# Per-pixel MLP over two motion-compensated neighbourhoods. Outputs visibility
# and a signed detail gain. No material, paths or executable objects in weights.
SHAPES = ((32,40),(40,),(40,20),(20,),(20,4),(4,))
LIMITS = ('Interpola desenhos próximos. Não inventa uma coreografia nem reconstrói '
          'de forma confiável o que as duas poses ocultam. Preserve cortes e impactos.')


def _assert(ok, message):
    if not ok:
        raise ValueError('ENTREMEIO_' + message)


def _small(img, side):
    h,w = img.shape[:2]
    scale = min(1,side/max(h,w))
    if scale==1:
        return img
    return cv.resize(img,(max(16,round(w*scale)),max(16,round(h*scale))),interpolation=cv.INTER_AREA)


def _grid(w,h):
    return np.stack(np.meshgrid(np.arange(w,dtype=np.float32),np.arange(h,dtype=np.float32)),axis=2)


def _warp(img,grid):
    return cv.remap(img,grid,None,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)


def _norm(v):
    return cv.magnitude(v[...,0],v[...,1])


def motion(a,b):
    a,b = _small(a,512),_small(b,512)
    ga,gb = (cv.cvtColor(im,cv.COLOR_BGR2GRAY) for im in (a,b))
    err = cv.absdiff(ga,gb)
    if err.mean()<.48:
        return None,'pausa'
    if err.mean()>46 or (err>54).mean()>.36:
        return None,'corte'
    flow = cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_FAST)
    flow.setFinestScale(1)
    ab,ba = flow.calc(ga,gb,None),flow.calc(gb,ga,None)
    grid = _grid(ga.shape[1],ga.shape[0])
    def quality(v,r):
        delta = _norm(v+_warp(r,grid+v))
        return 1/(1+delta/(.7+.06*_norm(v)))
    qa,qb=quality(ab,ba),quality(ba,ab)
    if min(qa.mean(),qb.mean())<.39:
        return None,'oclusao'
    return (a,b,grid,ab,ba,qa,qb),'fluxo'


def _pair(data,t):
    a,b,g,ab,ba,qa,qb=data
    # Estimate inverse fields at time t (quadratic two-way approximation).
    left=t*((t-1)*ab+t*ba)
    right=(1-t)*((1-t)*ab-t*ba)
    la,lb=g+left,g+right
    A,B=_warp(a,la),_warp(b,lb)
    y,z=(cv.cvtColor(v,cv.COLOR_BGR2GRAY).astype(np.float32)/255 for v in (A,B))
    def around(v):
        v3=cv.blur(v,(3,3))
        detail=v-v3
        return [v-.4, detail*5, np.abs(detail)*5, cv.blur(np.abs(detail),(7,7))*7,
                (v3-cv.blur(v,(9,9)))*4,
                cv.Sobel(v,cv.CV_32F,1,0,ksize=3)*.4,cv.Sobel(v,cv.CV_32F,0,1,ksize=3)*.4]
    dif=np.abs(y-z)
    features=around(y)+around(z)+[np.full_like(y,2*t-1),_warp(qa,la),_warp(qb,lb),
         np.minimum(2,_norm(right-left)*.12),dif*4,cv.blur(dif,(7,7))*5,
         np.abs(y-cv.blur(z,(3,3)))*4,np.abs(z-cv.blur(y,(3,3)))*4]
    u,v=(cv.cvtColor(im,cv.COLOR_BGR2GRAY).astype('f')/255 for im in (a,b))
    for diff in [u-v,u-y,v-z,u-z,v-y]:
        features.extend([np.abs(diff)*4,cv.blur(np.abs(diff),(7,7))*5])
    return np.stack(features,-1),A,B,left,right


def _predict(weights,x):
    a,b,c,d,e,h=weights
    u=np.maximum(x@a+b,0)
    v=np.maximum(u@c+d,0)
    return np.tanh(v@e+h),u,v


def _apply(a,b,pa,pb,z,t,detail):
    k=t*(1-t)*2
    m=np.clip(t+k*z[:,:1],0,1)
    # The third and fourth outputs can correct bad vectors with local source detail.
    return a+(b-a)*m+k*(detail*z[:,1:2]+(pa-a)*z[:,2:3]+(pb-b)*z[:,3:4]),m


def _fit(train,epochs,progress,cancel):
    rng=np.random.default_rng(37)
    weights=[(rng.normal(size=s)*math.sqrt(1.5/s[0])).astype('f') if len(s)==2
             else np.zeros(s,'f') for s in SHAPES]
    weights[-2].fill(0)
    first=[np.zeros_like(w) for w in weights]
    second=[np.zeros_like(w) for w in weights]
    step=0
    for epoch in range(epochs):
        check=rng.permutation(len(train))
        for start in range(0,len(train),1024):
            if cancel():raise InterruptedError()
            batch=train[check[start:start+1024]]
            x,a,b,pa,pb,detail,t,truth=np.split(batch,[32,35,38,41,44,47,48],axis=1)
            out,u,v=_predict(weights,x)
            pred,m=_apply(a,b,pa,pb,out,t,detail)
            # Smooth L1 loss on the actual withheld RGB pixels.
            delta=pred-truth
            der=delta/np.sqrt(delta*delta+.00009)/len(batch)
            mask=(der*(b-a)).sum(1,keepdims=True)*((m>0)&(m<1))
            gain=(der*detail).sum(1,keepdims=True)
            dh=np.hstack([mask,gain,(der*(pa-a)).sum(1,keepdims=True),(der*(pb-b)).sum(1,keepdims=True)])*(2*t*(1-t))*(1-out*out)
            dv=(dh@weights[4].T)*(v>0)
            du=(dv@weights[2].T)*(u>0)
            grads=(x.T@du,du.sum(0),u.T@dv,dv.sum(0),v.T@dh,dh.sum(0))
            step+=1
            for w,g,p,q in zip(weights,grads,first,second):
                p*=.9
                p+=.1*g
                q*=.999
                q+=.001*g*g
                w-=.002*(p/(1-.9**step))/(np.sqrt(q/(1-.999**step))+1e-8)
        progress(.77+.20*(epoch+1)/epochs,f'Ajuste {epoch+1}/{epochs}')
    return weights


def _sample(data,truth,t,rng,test):
    x,a,b,_,_=_pair(data,t)
    mid=cv.addWeighted(a,1-t,b,t,0)
    detail=(mid.astype('f')-cv.blur(mid,(3,3)))/255
    block=np.concatenate([x,a.astype('f')/255,b.astype('f')/255,data[0].astype('f')/255,
                          data[1].astype('f')/255,detail,
                          np.full_like(detail[...,:1],t),truth.astype('f')/255],axis=2).reshape(-1,51)
    idx=rng.integers(len(block),size=512)
    if not test:
        ids=rng.integers(len(block),size=(128,4))
        score=block[ids,18]+block[ids,3]+block[ids,10]
        idx[:128]=ids[np.arange(128),score.argmax(1)]
    return block[idx]


def evaluate(weights,val):
    x,a,b,pa,pb,detail,t,truth=np.split(val,[32,35,38,41,44,47,48],axis=1)
    pred,_=_apply(a,b,pa,pb,_predict(weights,x)[0],t,detail)
    def mae(y):
        return round(float(np.abs(np.clip(y,0,1)-truth).mean()*255),4)
    return dict(pixels=len(val),mae_rede=mae(pred),mae_dissolucao=mae(pa*(1-t)+pb*t),mae_fluxo=mae((1-t)*a+t*b))

def _sources(videos):
    _assert(1<=len(videos)<=8 and len(set(videos))==len(videos),'VIDEOS: envie de 1 a 8 vídeos diferentes.')
    total=0
    fingerprints=set()
    for video in videos:
        path=f.recurso(video,('.mp4','.mov'))
        info=midia.sondar(path)
        total+=info['duracao']
        _assert(1<=info['duracao']<=60 and total<=120 and path.stat().st_size<=512*1024**2 and
                min(info['largura'],info['altura'])>=96 and max(info['largura'],info['altura'])<=4096 and
                max(info['largura'],info['altura'])<=5*min(info['largura'],info['altura']),
                'CLIPES: use clipes de 1 a 60 s, até 120 s no total, 96–4096 px e até 512 MiB por vídeo.')
        digest=hashlib.sha256()
        with path.open('rb') as fp:
            for block in iter(lambda:fp.read(1024*1024),b''):digest.update(block)
        _assert(digest.digest() not in fingerprints,'VIDEOS: conteúdo repetido em mais de um arquivo.')
        fingerprints.add(digest.digest())
        yield path,info


def treinar_entremeios(videos:list[f.Arquivo],autorizado:bool=False,nome:str='Movimento',
                       fps:Literal[12,15,24,25,30,48,50,60]=24,epocas:int=12)->dict:
    """Treine visibilidade e detalhe com MP4/MOV autorizados da conexão. Use a cadência real do material.
    Reserva o último quinto de cada vídeo para medir erro. Modelo privado. Acompanhe tarefa até concluir."""
    _assert(autorizado is True,'DIREITOS: confirme autorização para treinar com as referências.')
    _assert(1<=epocas<=80 and 1<=len(nome.strip())<=80,'CONFIG: use 1–80 épocas e nome curto.')
    list(_sources(videos))
    return tarefas.iniciar('treino2d',dict(videos=videos,nome=nome.strip(),fps=fps,epocas=epocas))


def _weights(meta):
    _assert(meta.get('versao')==VERSION,'VERSAO: versão de rede incompatível.')
    ws=[np.array(w,dtype=np.float32) for w in meta['pesos']]
    _assert(tuple(w.shape for w in ws)==SHAPES and all(np.isfinite(w).all() for w in ws),
            'MODELO: pesos inválidos.')
    return ws


def _read(modelo):
    path=f.registro(modelo,'entremeios')
    _assert(path.is_file() and path.stat().st_size<256*1024,'MODELO: rede ausente nesta conexão.')
    meta=json.loads(path.read_bytes())
    _assert(meta.get('modelo')==modelo,'MODELO: identificação inconsistente.')
    _weights(meta)
    return meta


def consultar_entremeios(modelo:f.Id|None=None)->dict:
    """Liste redes treinadas desta conexão, seus erros e o conector ToonCrafter. Sem treinamento implícito."""
    if modelo is None:
        files=sorted(f.pasta('entremeios').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
        ids=[p.stem for p in files if p.resolve()==p][:80]
    else:
        ids=[modelo]
    modelos=[]
    for ident in ids:
        meta=_read(ident)
        meta.pop('pesos')
        modelos.append(meta)
    return dict(modelos=modelos,uso='finalizar_movimento com motor=treinado e modelo=ID. Para dois desenhos use interpolar_desenhos.',
                limites=LIMITS,tooncrafter='Use recomendar_fluxo com referencia e final para verificar o nó externo.')


def executar(op,progress,cancel):
    cv.setNumThreads(2)
    fps=op['fps']
    rng=np.random.default_rng(134)
    train,test=[],[]
    materiais=[]
    fontes=list(_sources(op['videos']))
    for j,(path,info) in enumerate(fontes):
        n=int(info['duracao']*fps)
        split=int(.80*n)
        frames=captura._video(path,fps,0.,info['duracao'],n,cancel)
        buf=[]
        metrics=dict(treino=0,teste=0,descartados=0)
        stride=max(1,round(n*len(fontes)/900))
        try:
            for i,rgb in enumerate(frames):
                if cancel():raise InterruptedError()
                a=cv.cvtColor(_small(rgb,288),cv.COLOR_RGB2BGR)
                if i==split:buf.clear()
                if buf:_assert(buf[-1].shape==a.shape,'VIDEO: dimensões variáveis.')
                buf.append(a)
                if len(buf)>4:buf.pop(0)
                if i%4==0:progress(.76*(j+(i+1)/n)/len(fontes),f'Clipe {j+1}, quadro {i+1}/{n}')
                if len(buf)<3 or i%stride:continue
                width=3 if len(buf)==4 and (i//stride)%3==0 else 2
                seq=buf[-width-1:]
                if rng.random()<.5:seq=seq[::-1]
                data,reason=motion(seq[0],seq[-1])
                if data is None:
                    metrics['descartados']+=1
                    continue
                k=int(rng.integers(1,width))
                held=i>=split
                (test if held else train).append(_sample(data,seq[k],k/width,rng,held))
                metrics['teste' if held else 'treino']+=1
        finally:
            frames.close()
        _assert(metrics['treino'] and metrics['teste'],
                f'AMOSTRAS: clipe {j+1} sem movimento suficiente em ambas as partes. Recorte ação contínua.')
        materiais.append(metrics)
    _assert(len(train)>=8 and len(test)>=2,'AMOSTRAS: forneça mais quadros distintos.')
    val=np.concatenate(test)
    progress(.77,'Ajustando a rede')
    ws=_fit(np.concatenate(train),op['epocas'],progress,cancel)
    score=evaluate(ws,val)
    ident=f.uid()
    meta=dict(modelo=ident,nome=op['nome'],versao=VERSION,epocas=op['epocas'],fps=op['fps'],
              parametros=sum(w.size for w in ws),amostras=len(train)*512,clipes=materiais,
              validacao=score,limites=LIMITS)
    meta['metrica']='Erro absoluto em pixels reservados, antes do filtro de oclusões. Menor é melhor.'
    if score['mae_rede']>=min(score['mae_fluxo'],score['mae_dissolucao']):
        meta['aviso']='Ganho não confirmado contra todas as referências. Confira contornos, pausas e oclusões.'
    if cancel():raise InterruptedError()
    doc=dict(**meta,pesos=[w.tolist() for w in ws])
    _weights(doc)
    tarefas.gravar(f.registro(ident,'entremeios'),doc)
    return meta


class Rede:
    def __init__(self,modelo):
        self.ws=_weights(_read(modelo))

    def quadro(self,a,b,data,t):
        if t<=0:return a
        if t>=1:return b
        x,_,_,left,right=_pair(data,t)
        sh,sw=x.shape[:2]
        h,w=a.shape[:2]
        z=_predict(self.ws,x.reshape(-1,32))[0].reshape(sh,sw,4)
        z=cv.GaussianBlur(z,(3,3),.62)
        scale=np.float32([w/sw,h/sh])
        g=_grid(w,h)
        aa=_warp(a,g+cv.resize(left,(w,h))*scale)
        bb=_warp(b,g+cv.resize(right,(w,h))*scale)
        weight=np.clip(t+2*t*(1-t)*cv.resize(z[...,0],(w,h)),0,1)
        base=cv.blendLinear(aa,bb,1-weight,weight)
        sharp=cv.resize(z[...,1],(w,h))*2*t*(1-t)
        mid=cv.addWeighted(aa,1-t,bb,t,0)
        detail=mid.astype('f')-cv.blur(mid,(3,3))
        image=base+sharp[...,None]*detail
        for i,src,warped in ((2,a,aa),(3,b,bb)):
            coef=cv.resize(z[...,i],(w,h))*2*t*(1-t)
            image+=(src.astype('f')-warped)*coef[...,None]
        # Avoid a second outline when conflicting vectors would expose a hidden region.
        conflict=cv.absdiff(aa,bb).max(axis=2).astype('f')
        risk=cv.blur(conflict,(7,7))
        risk=np.clip((risk-13)/32,0,1)[...,None]
        preferred=aa if t<.5 else bb
        image+=risk*(preferred.astype('f')-image)
        return np.clip(np.rint(image),0,255).astype('uint8')

def _art(file):
    from PIL import Image,ImageOps
    with Image.open(f.recurso(file,f.FOTOS),formats=('JPEG','PNG','WEBP')) as img:
        _assert(96<=min(img.size) and max(img.size)<=4096 and img.width*img.height<=4096*2160,
                'IMAGEM: use imagens de 96 a 4096 px, até UHD.')
        img=ImageOps.exif_transpose(img)
        if 'A' in img.getbands() or 'transparency' in img.info:
            _assert(img.convert('RGBA').getchannel('A').getextrema()==(255,255),
                    'ALFA: componha as camadas com o fundo antes de interpolar.')
        return cv.cvtColor(np.asarray(img.convert('RGB')),cv.COLOR_RGB2BGR)


def _validate_drawings(images,intervals):
    _assert(2<=len(images)<=64 and len(intervals)==len(images)-1 and all(1<=n<=48 for n in intervals),
            'INTERVALOS: use 2 a 64 desenhos e um intervalo de 1 a 48 quadros por par.')
    last=None
    for i,name in enumerate(images):
        img=_art(name)
        h,w=img.shape[:2]
        _assert(not (w%2 or h%2),'IMAGEM: use dimensões pares.')
        if last is not None:
            _assert(last.shape==img.shape,'IMAGEM: mantenha o tamanho dos desenhos.')
            if intervals[i-1]>1:
                data,reason=motion(last,img)
                _assert(data is not None,
                        f'PAR: desenhos {i} e {i+1} com {reason}. Acrescente poses ou marque corte com intervalo 1.')
        last=img
    _assert(max(intervals)>1,'INTERVALOS: inclua ao menos um intervalo para interpolar.')
    return w,h


def interpolar_desenhos(imagens:list[f.Arquivo],motor:Literal['treinado','tooncrafter'],
                        modelo:f.Id|None=None,intervalos:list[int]|None=None,
                        fps:Literal[8,12,24,25,30,48,50,60]|None=None,
                        texto:str='',validar_apenas:bool=True)->dict:
    """Interpole desenhos consecutivos da mesma tomada. Treinado usa rede privada, imagens opacas,
    intervalos em quadros (1 corta). ToonCrafter usa o nó externo listado em recomendar_fluxo,
    dois desenhos 512x320 e 16 quadros a 8 fps. Nenhum motor substitui o outro."""
    if motor=='tooncrafter':
        import estudio_acao,neural
        _assert(len(imagens)==2 and modelo is None and intervalos is None and fps in (None,8),
                'CONFIG: ToonCrafter exige dois desenhos, sem ID local e sem intervalos, a 8 fps.')
        for image in imagens:
            _assert(_art(image).shape[:2]==(320,512),'IMAGEM: use 512x320 com ToonCrafter.')
        flow='tooncrafter-512'
        recurso=next((r for r in neural.diagnostico()['fluxos'] if r['id']==flow),None)
        _assert(recurso and (recurso['disponivel'] or recurso.get('preparavel') or recurso.get('instalado')),
                'TOONCRAFTER: confirme pesos, extensão e nó com recomendar_fluxo. Nada foi enviado.')
        if validar_apenas:
            return dict(motor=motor,quadros=16,fps=8,validar_apenas=True,instalacao=recurso)
        return estudio_acao.estilizar_video(fluxo=flow,texto=texto,referencia=imagens[0],final=imagens[1])
    _assert(modelo and not texto,'CONFIG: informe modelo de consultar_entremeios. O motor treinado não aceita texto.')
    _read(modelo)
    fps=fps or 24
    steps=intervalos if intervalos is not None else [2]*(len(imagens)-1)
    _assert(1+sum(steps)<=120*fps,'INTERVALOS: use até 120 segundos.')
    w,h=_validate_drawings(imagens,steps)
    if validar_apenas:
        return dict(validar_apenas=True,motor=motor,modelo=modelo,largura=w,altura=h,
                    fps=fps,quadros=1+sum(steps),inferencias=1+sum(steps)-len(imagens),limites=LIMITS)
    return tarefas.iniciar('desenhos2d',dict(modelo=modelo,imagens=imagens,intervalos=steps,fps=fps))


def desenhos(op,progress,cancel):
    import subprocess,tempfile,shutil
    cv.setNumThreads(2)
    imgs,steps,fps=op['imagens'],op['intervalos'],op['fps']
    net=Rede(op['modelo'])
    a=_art(imgs[0])
    h,w=a.shape[:2]
    n=sum(steps)+1
    with tempfile.TemporaryDirectory(prefix='crossing-poses-') as temp:
        _assert(min(shutil.disk_usage(temp).free,shutil.disk_usage(f.HOME).free)>max(64*1024**2,w*h*n*.3),
                'DISCO: espaço insuficiente.')
        path=Path(temp)/'take.mp4'
        cmd=midia.BASE+['-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r',str(fps),'-i','pipe:0',
             '-an','-c:v','libx264','-crf','14','-pix_fmt','yuv420p','-threads','3','-movflags','+faststart',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              creationflags=midia.FLAGS) as proc:
            try:
                proc.stdin.write(a.data)
                count=1
                for name,step in zip(imgs[1:],steps):
                    b=_art(name)
                    _assert(b.shape==a.shape,'IMAGEM: tamanho alterado.')
                    if step>1:
                        data,reason=motion(a,b)
                        _assert(data is not None,'PAR: mudança de conteúdo. Valide novamente.')
                    for k in range(1,step+1):
                        if cancel():raise InterruptedError()
                        frame=b if k==step else net.quadro(a,b,data,k/step)
                        proc.stdin.write(np.ascontiguousarray(frame).data)
                        count+=1
                        if count%4==0:progress(.97*count/n,f'Desenho {count}/{n}')
                    a=b
                proc.stdin.close()
                _assert(not proc.wait(timeout=90) and count==n,'VIDEO: falha de codificação.')
            finally:
                if proc.poll() is None:proc.kill()
        if cancel():raise InterruptedError()
        _assert(abs(midia.sondar(path)['duracao']-n/fps)<.055,'VIDEO: duração divergente.')
        out=midia.publicar(path,f.pasta('gerados')/('entremeios-'+f.uid()+'.mp4'))
    return dict(fonte=out,modelo=op['modelo'],motor='treinado',fps=fps,quadros=n,
                inferencias=n-len(imgs),duracao=n/fps,substituicoes=[])
