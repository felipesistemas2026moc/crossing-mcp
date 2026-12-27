"""Interpolação de clipes curtos com proteção contra cortes, pausas e áreas ocultas."""
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

import cv2 as cv
import numpy as np

import filme as f
import midia


def conferir(op):
    path=f.recurso(op['video'],('.mp4',))
    if path.stat().st_size>1024**3:raise ValueError('Limite de 1 GiB por tomada.')
    with path.open('rb') as arquivo:
        if arquivo.read(12)[4:8]!=b'ftyp':raise ValueError('Use um contêiner MP4.')
    if op['fps'] not in (24,25,30,48,50,60) or not 0<=op['desfoque']<=1:raise ValueError('Configuração de fluidez inválida.')
    if op.get('motor','fluxo') not in ('fluxo','rife','treinado'):raise ValueError('Motor de interpolação desconhecido.')
    if len(op['preservar'])>960 or not all(0<=s<=120 for s in op['preservar']):raise ValueError('Indique até 960 instantes de proteção entre 0 e 120 s.')
    if op.get('motor')=='treinado':
        import entremeios
        if not op.get('modelo'):raise ValueError('ENTREMEIO_MODELO: indique a rede desta conexão.')
        entremeios._read(op['modelo'])
        if op['desfoque']:raise ValueError('ENTREMEIO_CONFIG: use desfoque=0 para preservar os traços.')
    elif op.get('modelo') is not None:raise ValueError('ENTREMEIO_MOTOR: modelo exige motor treinado.')
    info=midia.sondar(path)
    if (not 0<info['duracao']<=120.04 or info['largura']*info['altura']>3840*2160 or
            max(info['largura'],info['altura'])>4096 or (info['largura']|info['altura'])%2):
        raise ValueError('Use MP4 de até 120 s com dimensões pares até UHD.')
    return path,info


def campos(a,b):
    h,w=a.shape[:2]
    k=min(1.,768/max(h,w))
    size=(max(2,round(w*k)),max(2,round(h*k)))
    def reduzir(x):return cv.resize(cv.cvtColor(x,cv.COLOR_BGR2GRAY),size,interpolation=cv.INTER_AREA)
    x,y=reduzir(a),reduzir(b)
    erro=cv.absdiff(x,y)
    if erro.mean()<.55:return None,'pausa' if cv.absdiff(a,b).mean()<2 else 'corte'
    if erro.mean()>44 or (erro>55).mean()>.33:return None,'corte'
    def estimar(i,j):
        return cv.calcOpticalFlowFarneback(i,j,None,.5,4,17,3,5,1.2,0)
    ida,volta=estimar(x,y),estimar(y,x)
    grade=np.stack(np.meshgrid(np.arange(size[0]),np.arange(size[1])),axis=-1).astype(np.float32)
    def valido(a,b):
        teste=cv.remap(b,grade+a,None,cv.INTER_LINEAR,borderMode=cv.BORDER_CONSTANT,borderValue=(1e4,1e4))
        return (np.sum((a+teste)**2,axis=2)<1.6+.02*np.sum(a**2,axis=2)).astype(np.float32)
    va,vb=valido(ida,volta),valido(volta,ida)
    if min(va.mean(),vb.mean())<.54:return None,'oclusao'
    # Two views can have identical palettes. Check correspondence after motion,
    # ignoring padded pixels. Reject a large unsupported change of background.
    def residual(src,dst,flow,mask):
        aligned=cv.remap(dst,grade+flow,None,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
        error=cv.absdiff(src,aligned)
        return cv.mean((error>24).astype(np.uint8),mask.astype(np.uint8))[0]
    if erro.mean()>10 and max(residual(x,y,ida,va),residual(y,x,volta,vb))>.32:
        return None,'corte'
    def ampliar(fluxo):
        fluxo*=np.float32([w/size[0],h/size[1]])
        return cv.resize(fluxo,(w,h))
    return (ampliar(ida),ampliar(volta),cv.resize(va,(w,h)),cv.resize(vb,(w,h))),'fluxo'


def tensao_local(fluxo,validos,ativos):
    """Measure directional distortion on changing edges, ignoring rigid motion and uniform zoom."""
    h,w=ativos.shape
    f=cv.resize(fluxo,(w,h),interpolation=cv.INTER_LINEAR)
    f*=np.float32([w/fluxo.shape[1],h/fluxo.shape[0]])
    f=cv.GaussianBlur(f,(7,7),1.4)
    dx=cv.Sobel(f,cv.CV_32F,1,0,ksize=3,scale=.125)
    dy=cv.Sobel(f,cv.CV_32F,0,1,ksize=3,scale=.125)
    # Singular values are (p + q) / 2 and abs(p - q) / 2. Flag folds too.
    p=cv.magnitude(2+dx[:,:,0]+dy[:,:,1],dx[:,:,1]-dy[:,:,0])
    q=cv.magnitude(dx[:,:,0]-dy[:,:,1],dx[:,:,1]+dy[:,:,0])
    valid=cv.resize(validos,(w,h))>=.5
    total=max(1,int(np.count_nonzero(ativos)))
    return (np.count_nonzero(ativos & ((q>.26*p) | (p<1e-5)))/total,
            np.count_nonzero(ativos & ~valid)/total)


def risco_distorcao(a,b,dados):
    h,w=a.shape[:2]
    scale=min(1.,384/max(h,w))
    size=max(2,round(w*scale)),max(2,round(h*scale))
    def reduz(im):
        return cv.cvtColor(cv.resize(im,size,interpolation=cv.INTER_AREA),cv.COLOR_BGR2GRAY)
    x,y=reduz(a),reduz(b)
    def arestas(m):
        return cv.morphologyEx(m,cv.MORPH_GRADIENT,np.ones((3,3),np.uint8))
    ativos=(cv.absdiff(x,y)>14) & (cv.max(arestas(x),arestas(y))>24)
    ativos[:3,:]=ativos[-3:,:]=False
    ativos[:,:3]=ativos[:,-3:]=False
    if np.count_nonzero(ativos)<max(40,ativos.size*.002):return (0.,0.)
    ida,volta,va,vb=dados[-4:]
    r=tensao_local(ida,va,ativos)
    s=tensao_local(volta,vb,ativos)
    return tuple(round((i+j)/2,4) for i,j in zip(r,s))


def proteger_intervalo(a,b,dados,motivo):
    """Ignore ambiguous stretches, but preserve pans and well supported rotations."""
    if dados is None or motivo!='fluxo':return dados,motivo
    distorcao,incerteza=risco_distorcao(a,b,dados)
    # A noisy boundary alone is common at a moving silhouette. Require both signs.
    if distorcao>=.26 and incerteza>=.30:return None,'distorcao'
    return dados,motivo


def fundo_estavel(a,b):
    """Only lock neighborhoods that stay alike in all three channels."""
    diff=cv.absdiff(a,b)
    delta=cv.max(cv.max(diff[:,:,0],diff[:,:,1]),diff[:,:,2])
    raio=max(2,min(10,round(min(a.shape[:2])/100)))
    extent=cv.dilate(delta,cv.getStructuringElement(cv.MORPH_RECT,(2*raio+1,)*2))
    return cv.compare(extent,4,cv.CMP_LE)


def ancorar(frame,origem,mascara):
    # Never mutate an input, even when a backend returns a view.
    if frame is origem or mascara is None:return frame
    return cv.copyTo(origem,mascara,frame.copy())


def sintetizar(a,b,dados,u,desfoque,grade):
    if dados is None or (u==0 and desfoque==0):return a
    ida,volta,ma,mb=dados
    def amostra(t):
        def projetar(origem,mascara,m):
            return (cv.remap(origem,m,None,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE),
                    cv.remap(mascara,m,None,cv.INTER_LINEAR))
        oa,ca=projetar(a,ma,grade-ida*t)
        ob,cb=projetar(b,mb,grade-volta*(1-t))
        ca*=1-t
        cb*=t
        total=ca+cb
        peso=np.divide(cb,total,out=np.zeros_like(total),where=total>.01)
        out=cv.blendLinear(oa,ob,1-peso,peso)
        sem=total<=.01
        out[sem]=(a if t<.5 else b)[sem]
        return out
    base=a if u==0 else amostra(u)
    if desfoque<=0:return base
    janela=.23*desfoque
    p=amostra(max(0,u-janela))
    q=amostra(min(1,u+janela))
    return cv.addWeighted(base,.5,cv.addWeighted(p,.5,q,.5,0),.5,0)


def executar(op,progress,cancel):
    path,info=conferir(op)
    destino=op['fps']
    gravacao=cv.VideoCapture(str(path))
    try:
        fps=gravacao.get(cv.CAP_PROP_FPS)
        n=int(gravacao.get(cv.CAP_PROP_FRAME_COUNT))
        if not 1<=fps<=destino+.01 or not 2<=n<=7201 or n/fps>120.05:
            raise ValueError('Use uma taxa de saída igual ou maior que a entrada e até 120 segundos de vídeo.')
        ok,a=gravacao.read()
        if not ok:raise ValueError('Primeiro quadro inválido.')
        h,w=a.shape[:2]
        if h*w!=info['largura']*info['altura']:raise ValueError('Dimensões divergentes.')
        alvo=round(n*destino/fps)
        rede=None
        treinado=op.get('motor')=='treinado'
        if treinado:
            import entremeios
            cv.setNumThreads(2)
            if destino<=fps+.01:raise ValueError('ENTREMEIO_FPS: a saída deve superar a taxa original.')
            rede=entremeios.Rede(op['modelo'])
        if op.get('motor')=='rife':
            import rife3d
            rede=rife3d.carregar()
            if rede.meio and abs(destino-2*fps)>.001:
                raise ValueError('Este modelo só admite duplicar a cadência.')
        inferencias=ancorados=0
        protecao=set()
        for segundo in op['preservar']:
            i=math.floor(segundo*fps)
            protecao.update((i-1,i))
        grade=np.stack(np.meshgrid(np.arange(w,dtype=np.float32),np.arange(h,dtype=np.float32)),axis=-1)
        counts=dict(pausa=0,corte=0,protegido=0,oclusao=0,fluxo=0,distorcao=0)
        revisoes=[]
        with tempfile.TemporaryDirectory(prefix='crossing-acao-') as tmp:
            arq=Path(tmp)/'final.mp4'
            if min(shutil.disk_usage(tmp).free,shutil.disk_usage(f.HOME).free)<max(96*1024**2,w*h*alvo*.22):
                raise OSError('Espaço insuficiente para o acabamento.')
            cmd=midia.BASE+['-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r',str(destino),'-i','pipe:0',
                *midia.entrada(path),'-map','0:v:0','-map','1:a:0?','-map_metadata','-1','-map_chapters','-1',
                '-c:v','libx264','-preset','fast','-crf','17','-threads','3','-pix_fmt','yuv420p',
                '-c:a','aac','-b:a','192k','-movflags','+faststart','-t',str(alvo/destino),str(arq)]
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                  creationflags=midia.FLAGS)
            try:
                k=0
                t0=gravacao.get(cv.CAP_PROP_POS_MSEC)
                for i in range(n):
                    if cancel():raise InterruptedError()
                    if i<n-1:
                        ok,b=gravacao.read()
                        if not ok or b.shape!=a.shape:raise ValueError('Quadro ausente ou tamanho variável.')
                        ms=gravacao.get(cv.CAP_PROP_POS_MSEC)
                        if ms>0 and abs((ms-t0)*fps/1000-i-1)>.24:
                            raise ValueError('Cadência variável detectada. Converta o clipe para taxa constante antes de interpolar.')
                        dados,motivo=(None,'protegido') if i in protecao else (entremeios.motion(a,b) if treinado else campos(a,b))
                        if destino>fps+.01 or op['desfoque']:
                            dados,motivo=proteger_intervalo(a,b,dados,motivo)
                            if motivo in ('oclusao','distorcao') and len(revisoes)<64:
                                revisoes.append(dict(apos_quadro=i,segundo=round((i+.5)/fps,5),motivo=motivo))
                        counts[motivo]+=1
                    else:b,dados=a,None
                    mascara=None
                    while k<alvo and k*fps/destino<i+1-1e-7:
                        if cancel():raise InterruptedError()
                        u=max(0.,k*fps/destino-i)
                        if rede is not None:
                            frame=a
                            if dados is not None and u>1e-6:
                                frame=rede.quadro(a,b,dados,u) if treinado else rede.quadro(a,b,u)
                                inferencias+=1
                        else:
                            frame=sintetizar(a,b,dados,u,op['desfoque'],grade)
                        if dados is not None and frame is not a and op.get('fixar_fundo',True):
                            if mascara is None:
                                mascara=fundo_estavel(a,b)
                                ancorados+=int(cv.countNonZero(mascara)>0)
                            frame=ancorar(frame,a,mascara)
                        proc.stdin.write(np.ascontiguousarray(frame).data)
                        k+=1
                    a=b
                    if i%4==0:progress(.02+.95*k/alvo,f'Acabamento de {k} de {alvo} quadros')
                proc.stdin.close()
                if proc.wait(timeout=90) or k!=alvo:raise ValueError('Não foi possível concluir o MP4.')
            finally:
                if proc.poll() is None:proc.kill()
                proc.wait()
                if not proc.stdin.closed:proc.stdin.close()
            if treinado and not inferencias:
                raise ValueError('ENTREMEIO_SEM_PARES: faltam pares seguros. Insira poses intermediárias antes de tentar novamente. Nenhuma saída publicada.')
            checar=midia.sondar(arq)
            if abs(checar['duracao']-alvo/destino)>.055 or checar['audio']!=info['audio']:
                raise ValueError('Verifique o tempo da imagem e do áudio no clipe.')
            if cancel():raise InterruptedError()
            fonte=midia.publicar(arq,f.pasta('gerados')/('fluido-'+f.uid()+'.mp4'))
            return dict(fonte=fonte,quadros=alvo,fps=destino,fps_origem=fps,pares=counts,motor=op.get('motor','fluxo'),modelo=op.get('modelo'),inferencias=inferencias,
                        duracao=alvo/destino,com_audio=checar['audio'],pares_com_fundo_fixo=ancorados,
                        revisar_poses=revisoes,
                        aviso='Nos cortes, pausas, oclusões, riscos de distorção e trechos protegidos, mantém o quadro de origem. Revise até 64 intervalos indicados e adicione poses onde faltar movimento. O quadro de origem é contado a partir de zero.'
                            + (' Nenhum quadro foi interpolado.' if not counts['fluxo'] else ''))
    finally:gravacao.release()
