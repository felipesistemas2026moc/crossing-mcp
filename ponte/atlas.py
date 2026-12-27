"""Private action and FX sheets. No executable graphs or weights supplied by clients."""
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Literal

import cv2 as cv
import numpy as np
from PIL import Image,ImageOps

import filme as f
import tarefas


def check(ok,reason):
    if not ok:raise ValueError('ATLAS_'+reason)


def model():
    base=Path(os.environ.get('TRAVESSIA_MODELS') or Path(__file__).resolve().parents[1]/'modelos')
    path=base/'animevideov3.onnx'
    pin=path.with_suffix('.sha256')
    check(base.is_absolute() and base.resolve()==base and not base.is_relative_to(f.HOME.resolve())
          and all(p.resolve()==p and p.is_file() for p in (path,pin)) and
          0<path.stat().st_size<8*1024**2 and pin.stat().st_size<=68,
          'PESO: instale AnimeVideo-v3 e seu SHA-256 na pasta de modelos do operador.')
    blob=path.read_bytes()
    check(hashlib.sha256(blob).hexdigest()==pin.read_text('ascii').strip(),'PESO: integridade do modelo inválida.')
    return blob


def session():
    import onnxruntime as ort
    cfg=ort.SessionOptions()
    cfg.intra_op_num_threads=max(1,min(4,os.cpu_count() or 1))
    cfg.inter_op_num_threads=1
    supported=ort.get_available_providers()
    return ort.InferenceSession(model(),sess_options=cfg,providers=[
        p for p in ('CUDAExecutionProvider','ROCMExecutionProvider','CPUExecutionProvider') if p in supported])


def enhance(net,img,factor,cancel):
    # SRVGG has 18 convolutions. Each tile carries full receptive-field context.
    h,w=img.shape[:2]
    result=np.empty((h*factor,w*factor,3),np.uint8)
    for y in range(0,h,192):
        for x in range(0,w,192):
            if cancel():raise InterruptedError()
            y0,x0=max(0,y-18),max(0,x-18)
            endy,endx=min(h,y+192),min(w,x+192)
            raw=img[y0:endy+18,x0:endx+18,:3]
            tensor=np.ascontiguousarray(raw.transpose(2,0,1)[None],dtype='f')/255
            scaled=net.run(['sr'],{'rgb':tensor})[0]
            check(scaled.shape==(1,3,4*raw.shape[0],4*raw.shape[1]) and np.isfinite(scaled).all(),
                  'PESO: saída neural incompatível.')
            patch=scaled[0,:,4*(y-y0):4*(endy-y0),4*(x-x0):4*(endx-x0)].transpose(1,2,0)
            if factor!=4:patch=cv.resize(patch,((endx-x)*factor,(endy-y)*factor),interpolation=cv.INTER_AREA)
            result[y*factor:endy*factor,x*factor:endx*factor]=np.clip(np.rint(patch*255),0,255).astype('uint8')
    return result


def matte(img,mode):
    if mode=='alfa':return img
    rgb=img[:,:,:3]
    if mode=='inteiro':
        check(np.min(img[:,:,3])==255,'FUNDO: use inteiro só para desenhos opacos.')
        return img
    if mode=='escuro':
        # Low percentile from the frame, robust to sparks touching one edge.
        edge=np.vstack((rgb[0],rgb[-1],rgb[:,0],rgb[:,-1]))
        floor=np.percentile(edge,12,axis=0).astype('f')
        check(floor.max()<90,'FUNDO: fundo de efeito muito claro.')
        rgb=np.clip((rgb.astype('f')-floor)*(255/(255-floor)),0,255).astype('uint8')
    if mode in ('preto','escuro'):
        # Preserve additive energy against dark backgrounds using straight RGB + alpha.
        v=rgb.max(axis=2).astype('f')
        alpha=np.clip((v-6)*255/249,0,255).astype('uint8')
        col=np.minimum(255,rgb.astype('f')*(255/np.maximum(v,1))[...,None]).astype('uint8')
        return np.dstack((col,alpha))
    # Only remove pale neutral paper connected to a border. Preserve enclosed highlights.
    mx=rgb.max(axis=2)
    mn=rgb.min(axis=2)
    # Estimate background per scanline. A closed dark outline protects hair,
    # eyes and wraps even when their value is close to the surrounding paper.
    h,w=mn.shape
    gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    neutral=((mx-mn)<34)&(mn>151)
    smooth=cv.GaussianBlur(gray,(3,3),.65)
    edges=cv.Canny(smooth,40,87)>0
    edges[:h//2]=cv.Canny(smooth,25,52)[:h//2]>0
    barrier=np.uint8(~neutral|edges)
    k=max(3,round(min(w,h)*.016)|1)
    kernel=cv.getStructuringElement(cv.MORPH_ELLIPSE,(k,k))
    mask=cv.morphologyEx(barrier,cv.MORPH_CLOSE,kernel)
    mask[h//2:]=cv.morphologyEx(barrier,cv.MORPH_CLOSE,cv.getStructuringElement(
        cv.MORPH_ELLIPSE,(3,3)))[h//2:]
    count,labels,stats,_=cv.connectedComponentsWithStats(1-mask,connectivity=4)
    check(count<30000,'RUIDO: fundo irregular. Envie um PNG transparente.')
    outside=np.unique(np.r_[labels[0],labels[-1],labels[:,0],labels[:,-1]])
    remove=np.zeros(count,bool)
    remove[outside]=True
    remove[0]=False
    # Neutral voids between legs and arms may be disconnected from the outer paper.
    bg=remove[labels]
    row=np.percentile(np.where(bg,gray,0),94,axis=1)
    row=np.maximum(row,165)
    diff=np.abs(gray.astype('f')-row[:,None])
    same=np.bincount(labels.ravel(),weights=(diff<9).ravel(),minlength=count)
    yy=stats[:,1]
    area=stats[:,4]
    void=(area>h*w*.003)&(same>area*.58)&(yy>h*.32)
    remove[1:]|=void[1:]
    a=np.uint8(~remove[labels])*255
    # Erode the pale fringe rather than erasing fills enclosed by thin ink.
    fringe=(cv.erode(a,np.ones((3,3),'uint8'))==0)&neutral
    a[fringe]=0
    # Remove fine guide lines and page dust, retain small large-contrast feathers.
    count,lab,stats,_=cv.connectedComponentsWithStats(a,8)
    check(count<30000,'RUIDO: fundo irregular. Envie um PNG transparente.')
    ok=stats[:,4]>=max(6,img.shape[0]*img.shape[1]//28000)
    ok&=~((stats[:,2]<=2)&(stats[:,3]>h*.65))
    ok[0]=False
    a=np.uint8(ok[lab])*255
    a=cv.GaussianBlur(a,(3,3),.52)
    return np.dstack((rgb,np.minimum(a,img[:,:,3])))


def _dim(w,h,grade,border,scale):
    nx,ny=grade
    check(1<=nx<=16 and 1<=ny<=16 and 0<=border<=64,'GRADE: use até 16x16 e margem de 0 a 64 px.')
    cw,ch=w//nx-2*border,h//ny-2*border
    check(min(cw,ch)>=28,'GRADE: as células úteis devem ter pelo menos 28 px.')
    check(max(w,h)<=8192 and w*h<=20000000 and max(cw*nx,ch*ny)*scale<=8192
          and cw*ch*nx*ny*scale*scale<=20000000,'TAMANHO: divida o mosaico ou diminua a escala. Limite de 20 MP e lado de 8192 px.')
    return cw,ch


def _source(path):
    obj=Image.open(path,formats=('JPEG','PNG','WEBP'))
    if max(obj.size)>8192 or obj.width*obj.height>20000000 or getattr(obj,'n_frames',1)!=1:
        obj.close()
        raise ValueError('ATLAS_TAMANHO: envie uma grade estática de até 20 MP.')
    with obj:return np.asarray(ImageOps.exif_transpose(obj).convert('RGBA'))


def _selection(grade, selecionar, cw, ch, escala):
    nx,ny=grade
    if selecionar is None:
        return range(1,nx*ny+1),nx,ny
    check(isinstance(selecionar,list) and 0<len(selecionar)<=nx*ny and
          all(type(i) is int and 1<=i<=nx*ny for i in selecionar) and
          len(set(selecionar))==len(selecionar),
          'SELECAO: indique células únicas a partir de 1, em ordem de uso.')
    n=len(selecionar)
    sizes=[(x,n//x) for x in range(1,17) if n%x==0 and n//x<=16 and
           max(x*cw,n//x*ch)*escala<=8192]
    check(sizes,'SELECAO: divida em lotes que formem retângulos de até 16 x 16.')
    ox,oy=min(sizes,key=lambda pair:(abs(pair[0]*cw-pair[1]*ch),-pair[0]))
    return selecionar,ox,oy


def registrar_atlas(imagem:f.Arquivo,nome:str,grade:tuple[int,int],
                    fundo:Literal['alfa','claro','preto','escuro','inteiro']='alfa',margem:int=0,
                    escala:Literal[1,2,3,4]=1,categoria:Literal['ator','efeito','ambiente','plano']='ator',
                    etiquetas:list[str]|None=None,origem:str='',licenca:str='',validar_apenas:bool=True,
                    selecionar:list[int]|None=None)->dict:
    """Registre poses ou VFX de um mosaico autorizado PNG/WebP/JPEG. Grade [colunas,linhas].
    Selecione e reordene células com selecionar=[1,3,2] (a partir de 1 em ordem de leitura) para separar ações ou variantes.
    Margem interna por borda em pixels. Claro remove papel, preto extrai luz, escuro estima o fundo cinza, inteiro mantém cenas com fundo.
    Escala 2–4 exige Real-ESRGAN local. Após validar, repita com validar_apenas=false e acompanhe tarefa."""
    check(len(nome.strip()) in range(1,101) and len(origem)<=240 and len(licenca)<=120 and
          len(etiquetas or [])<=36 and all(0<len(t.strip())<=60 for t in etiquetas or []),'NOME: confira nome, origem e etiquetas.')
    check((fundo=='inteiro')==(categoria=='plano'),'FUNDO: use inteiro com categoria plano e vice-versa.')
    path=f.recurso(imagem,f.FOTOS)
    im=_source(path)
    h,w=im.shape[:2]
    cw,ch=_dim(w,h,grade,margem,escala)
    ids,ox,oy=_selection(grade,selecionar,cw,ch,escala)
    if escala>1:model()
    cfg=dict(nome=nome.strip(),imagem=imagem,grade=grade,margem=margem,fundo=fundo,escala=escala,
             categoria=categoria,etiquetas=etiquetas or [],origem=origem,licenca=licenca,
             original_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if selecionar is not None:cfg['selecionar']=selecionar
    if validar_apenas:
        return dict(validar_apenas=True,celulas=len(ids),grade_saida=[ox,oy],tamanho_celula=[cw*escala,ch*escala],
                    motor='Real-ESRGAN AnimeVideo-v3' if escala>1 else 'original',**cfg)
    return tarefas.iniciar('atlas',cfg)

def executar(op,progress,cancel):
    source=f.recurso(op['imagem'],f.FOTOS)
    check(hashlib.sha256(source.read_bytes()).hexdigest()==op['original_sha256'],'ALTERADO: valide a prancha novamente.')
    src=_source(source)
    h,w=src.shape[:2]
    nx,ny=op['grade']
    s=op['escala']
    m=op['margem']
    cw,ch=_dim(w,h,(nx,ny),m,s)
    ids,ox,oy=_selection((nx,ny),op.get('selecionar'),cw,ch,s)
    cv.setNumThreads(2)
    net=session() if s>1 else None
    canvas=np.zeros((ch*s*oy,cw*s*ox,4),np.uint8)
    hashes=set()
    bounds=[]
    for i,idx in enumerate(ids):
        if cancel():raise InterruptedError()
        row,col=divmod(idx-1,nx)
        x=round(col*w/nx)+m
        y=round(row*h/ny)+m
        raw=src[y:y+ch,x:x+cw]
        cell=matte(raw,op['fundo'])
        if net is not None:
            rgb=enhance(net,cell,s,cancel)
            cell=np.dstack((rgb,cv.resize(cell[:,:,3],(cw*s,ch*s),interpolation=cv.INTER_LINEAR)))
        a=cell[:,:,3]
        check((a>40).sum()>=12 and (op['fundo']=='inteiro' or (a<20).mean()>=.012),
              f'ALFA: célula {idx} vazia ou sem transparência. Confira margem, fundo e grade.')
        cell=cell.copy()
        cell[a==0,:3]=0
        x0,y0,dx,dy=cv.boundingRect(np.uint8(a>45))
        bounds.append([round(j,5) for j in (x0/(cw*s),y0/(ch*s),dx/(cw*s),dy/(ch*s))])
        row,col=divmod(i,ox)
        canvas[row*ch*s:(row+1)*ch*s,col*cw*s:(col+1)*cw*s]=cell
        hashes.add(hashlib.sha256(cell.tobytes()).digest())
        progress(.93*(i+1)/(len(ids)),f'Célula {i+1}/{len(ids)}')
    if cancel():raise InterruptedError()
    ident=f.uid()
    png=f.pasta('gerados')/('atlas-'+ident+'.png')
    output=png.relative_to(f.HOME).as_posix()
    try:
        with png.open('xb') as fp:Image.fromarray(canvas).save(fp,format='PNG',compress_level=2)
        check(png.stat().st_size<=64*1024**2,'TAMANHO: PNG acima de 64 MiB.')
        if cancel():raise InterruptedError()
        item=dict(**op,atlas=ident,fonte=output,sha256=hashlib.sha256(png.read_bytes()).hexdigest(),
                  celulas=len(ids),distintas=len(hashes),limites_uv=bounds,
                  motor='Real-ESRGAN AnimeVideo-v3' if net is not None else 'original')
        if op.get('selecionar'):item.update(grade_origem=op['grade'],grade=[ox,oy])
        tarefas.gravar(f.registro(ident,'atlas'),item)
    except BaseException:
        png.unlink(missing_ok=True)
        raise
    return item


def consultar_atlas(busca:str='',atlas:f.Id|None=None,inicio:int=0)->dict:
    """Consulte a biblioteca privada. Use fonte como imagem e grade em criar_sequencia. Células numeradas desde 1."""
    if atlas:
        meta=f.registro(atlas,'atlas')
        check(meta.is_file() and meta.stat().st_size<256*1024,'ID: registro ausente nesta conexão.')
        item=json.loads(meta.read_bytes())
        check(item['atlas']==atlas and hashlib.sha256(f.recurso(item['fonte'],('.png',)).read_bytes()).hexdigest()==item['sha256'],
              'ALTERADO: confira o arquivo da biblioteca.')
        return item
    check(inicio>=0,'INICIO: use um índice não negativo.')
    found=[]
    skip=inicio
    for p in sorted(f.pasta('atlas').glob('*.json'),key=lambda k:(k.stat().st_mtime_ns,k.name),reverse=True):
        if p.resolve()!=p or not re.fullmatch('[a-f0-9]{16}',p.stem) or p.stat().st_size>256*1024:continue
        item=json.loads(p.read_bytes())
        if busca.casefold() in ' '.join([item['nome'],item['categoria'],*item['etiquetas']]).casefold():
            if skip:
                skip-=1
                continue
            found.append({k:item[k] for k in ('atlas','nome','categoria','etiquetas','grade','fonte','distintas','motor')})
        if len(found)>100:break
    try:
        import importlib.util
        ready=bool(importlib.util.find_spec('onnxruntime') and model())
    except (ValueError,OSError):ready=False
    return dict(itens=found[:100],proximo=inicio+100 if len(found)>100 else None,animevideo_v3_configurado=ready,
        uso='Em criar_sequencia use imagem=fonte, mesma grade e papel da categoria. Um plano completo vem primeiro. Cada conexão tem biblioteca própria.')
