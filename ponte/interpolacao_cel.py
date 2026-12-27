"""Opt-in short exposure bridges on a single cel, before FX and camera.

Keep key drawings untouched. A candidate samples ink from ONE drawing, after
checking motion in both directions. Avoid cross-dissolving two sets of lines.
"""
from copy import copy

import cv2 as cv
import numpy as np

import entremeios as flow


def _cell(layer, key):
    nx,ny=layer.c.grade
    row,col=divmod(key.celula-1,nx)
    h,w=layer.img.shape[:2]
    return layer.img[row*h//ny:(row+1)*h//ny,col*w//nx:(col+1)*w//nx]


def _motion(a,b):
    if a.shape!=b.shape or min(a.shape[:2])<48 or max(a.shape[:2])>1536:
        return None
    pair,_=flow.motion(a,b)
    if pair is None:
        return None
    left,right,grid,ab,ba,qa,qb=pair
    active=cv.absdiff(left,right).max(2)>22
    if active.sum()<48 or active.mean()>.31:
        return None
    for x,y,vec,conf in ((left,right,ab,qa),(right,left,ba,qb)):
        # The constant fill in a transparent cell can hide unmatched limbs.
        # Measure both occlusion and consistency on the changing ink only.
        delta=cv.absdiff(x,flow._warp(y,grid+vec)).max(2)[active]
        if (delta>52).mean()>.16 or (conf[active]>.42).mean()<.66:
            return None
        travel=flow._norm(vec)[active]
        if np.median(travel)<.65 or np.percentile(travel,90)>.052*min(active.shape):
            return None
    return grid,ab,ba,qa,qb


def _sample(a,b,data,u,pivot):
    grid,ab,ba,qa,qb=data
    src,vec,conf,t=(a,ab,qa,u) if u<=.5 else (b,ba,qb,1-u)
    h,w=grid.shape[:2]
    sigma=max(1.4,min(h,w)*.022)
    def smooth(x):
        return cv.GaussianBlur(x,(0,0),sigma)
    weight=np.clip((conf-.24)*2.5,0,1)
    plausible=flow._norm(vec)<=.065*min(h,w)
    weight*=plausible
    field=smooth(vec*weight[...,None])/np.maximum(.13,smooth(weight))[...,None]
    # Preserve the local area of the linework, especially eyes and feet.
    # Limit gradient of the whole field, rather than clipping each component.
    slope=max(np.max(np.abs(np.diff(field,axis=d))) for d in (0,1))
    # Bound displacement once at mid-exposure, then sample the bounded path.
    # Clamping each time step independently could produce identical frames.
    field*=t*min(1.,.42/max(.00001,float(slope)))
    if pivot is not None:
        x,y=np.clip(np.int32(np.array(pivot)*[w,h]),0,[w-1,h-1])
        field-=field[y,x].copy()
    if not np.isfinite(field).all():
        return None
    H,W=src.shape[:2]
    if (h,w)!=(H,W):
        field=cv.resize(field,(W,H))*np.float32([W/w,H/h])
        grid=flow._grid(W,H)
    # Fixed-point inverse for a short, smooth translation. Transparent ink is
    # already premultiplied, so interpolation cannot pull in a white margin.
    uv=grid-flow._warp(field,grid-field)
    out=cv.remap(src,uv,None,cv.INTER_CUBIC,borderMode=(
        cv.BORDER_REPLICATE if pivot is None else cv.BORDER_CONSTANT))
    if pivot is not None:
        np.minimum(out[:,:,:3],out[:,:,3:4],out=out[:,:,:3])
        area=src[:,:,3].sum()
        if not area or abs(out[:,:,3].sum()/float(area)-1)>.055:
            return None
    # Avoid still holds, blur and a large invented excursion.
    d=cv.absdiff(a,b).mean()
    if d<.65 or max(cv.absdiff(a,out).mean(),cv.absdiff(b,out).mean())>=.99*d:
        return None
    def ink(image):
        gray=cv.cvtColor(image,cv.COLOR_RGB2GRAY)
        return cv.morphologyEx(gray,cv.MORPH_GRADIENT,np.ones((3,3),'uint8')).mean()
    return out if ink(out)>.9*ink(src) else None


class _Local:
    """Use the normal renderer and transform without editing shared atlas pixels."""
    def __init__(self,layer,im):
        self.layer=copy(layer)
        self.layer.img=im
        self.c=layer.c

    def aplicar(self,base,state,solo=None):
        local=copy(state)
        local.x=local.y=0
        self.layer.aplicar(base,local,solo)


def intercalar(stage,n,impacto,cancel,rel):
    """Return an optional rendered sample for a frame index, or None for native."""
    layers=[(i,l) for i,l in enumerate(stage.camadas) if l.c.papel in ('ator','plano')]
    nothing=lambda i:None
    if len(layers)!=1 or stage.p.contatos or stage.p.cadeias:
        return nothing
    ix,layer=layers[0]
    c=layer.c
    face=c.papel=='plano'
    if c.pai or c.instancias or any(l.c.pai==c.nome for l in stage.camadas):
        return nothing
    cuts=[k.segundo*24 for k in stage.p.camera if k.corte]
    spans={}
    for a,b in zip(c.poses,c.poses[1:]):
        if (a.celula==b.celula or a.pontos or b.pontos or
                a.inverter_vista!=b.inverter_vista or (not face and a.curva=='segurar')):
            continue
        start=(c.atraso+a.segundo)*24
        end=(c.atraso+b.segundo)*24
        i,j=round(start),round(end)
        if (abs(start-i)>.01 or abs(end-j)>.01 or i<0 or j>=n or
                (c.fim is not None and j>=c.fim*24)):
            continue
        if (impacto is not None and i-3<=impacto<=j+3) or any(i-1<=k<=j+1 for k in cuts):
            continue
        if face:
            # A long close is held until the last three frames before focus.
            # Apply the same occlusion and ink checks as a short expression.
            long_hold=a.acao=='ataque0' and b.acao=='ataque1' and 24<=j-i<=48
            if not a.acao.startswith(('olhar','reacao','ataque','ativacao')) or not (long_hold or 3<=j-i<=8):
                continue
            count=3 if long_hold else 2 if j-i>=4 else 1
        elif j-i==2:
            count=1
        else:
            continue
        for k in range(j-count,j):
            spans[k]=(a,b,(k-j+count+1)/(count+1))
    if not spans:
        return nothing
    last=pair=None
    def frame(i):
        nonlocal last,pair
        if i not in spans:
            return None
        if cancel():
            raise InterruptedError()
        a,b,u=spans[i]
        x,y=_cell(layer,a),_cell(layer,b)
        if last!=(a.celula,b.celula):
            pair=_motion(x,y)
            last=(a.celula,b.celula)
        im=None if pair is None else _sample(x,y,pair,u,None if face else a.pivo)
        if im is None:
            rel['cel_protegida']=rel.get('cel_protegida',0)+1
            return None
        local=copy(stage)
        local.camadas=list(stage.camadas)
        local.camadas[ix]=_Local(layer,im)
        key='expressao' if face else 'cel'
        rel[key]=rel.get(key,0)+1
        return local.quadro(i/24)
    return frame
