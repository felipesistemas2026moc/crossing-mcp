"""Conservative offline inbetweening of reviewed cel sequences at 24 fps.

The operator marks cuts and contact frames. Nothing in this module reads
private files, installs a model or alters original sheets.
"""
import cv2 as cv
import numpy as np


def _gray(im):
    return cv.cvtColor(im, cv.COLOR_BGR2GRAY)


def _tracks(a,b,mask=None):
    points=cv.goodFeaturesToTrack(a,180,.012,5,mask=mask)
    if points is None:
        return np.empty((0,2)),np.empty((0,2))
    nxt,ok,cost=cv.calcOpticalFlowPyrLK(a,b,points,None,winSize=(17,17),maxLevel=2)
    back,valid,_=cv.calcOpticalFlowPyrLK(b,a,nxt,None,winSize=(17,17),maxLevel=2)
    good=((ok!=0)&(valid!=0)&(cost<18)).ravel()
    good &= np.linalg.norm((back-points).reshape(-1,2),axis=1)<1.15
    return points.reshape(-1,2)[good],nxt.reshape(-1,2)[good]


def registrar(frames,areas):
    """Remove small plate offsets by translation alone in operator-marked windows.

    Skip moving backgrounds and weak correspondences. Keep source dimensions
    fixed and leave room in the final camera crop for the shifted borders.
    """
    if len(frames)<2 or any(im.ndim!=3 or im.shape[2]!=3 or im.dtype!=np.uint8
                            or im.shape!=frames[0].shape for im in frames):
        raise ValueError('Use ao menos dois desenhos BGR de tamanho uniforme.')
    h,w=frames[0].shape[:2]
    mask=np.zeros((h,w),np.uint8)
    for a,b,c,d in areas:
        if not (0<=a<c<=1 and 0<=b<d<=1):
            raise ValueError('Janela de fundo inválida.')
        mask[round(h*b):round(h*d),round(w*a):round(w*c)]=255
    ref=_gray(frames[0])
    offsets=[(0.,0.)]
    aligned=[frames[0]]
    for im in frames[1:]:
        x,y=_tracks(ref,_gray(im),mask)
        diff=x-y
        delta=np.zeros(2)
        if len(diff)>=12:
            keep=np.linalg.norm(diff-np.median(diff,axis=0),axis=1)<1.6
            if keep.sum()>=max(10,.55*len(diff)) and np.ptp(x[keep],axis=0).max()>.23*min(h,w):
                candidate=np.median(diff[keep],axis=0)
                if .55<=np.linalg.norm(candidate)<=min(h,w)*.027:
                    delta=candidate
        dx,dy=map(float,np.round(delta,3))
        offsets.append((dx,dy))
        if dx or dy:
            im=cv.warpAffine(im,np.float32([[1,0,dx],[0,1,dy]]),(w,h),
                             flags=cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT_101)
        aligned.append(im)
    return aligned,offsets


def _detail(y):
    return float(cv.morphologyEx(y,cv.MORPH_GRADIENT,np.ones((3,3),np.uint8)).mean())


def conferir(a,b,v,t):
    """Reject softness and off-path local deformation relative to tracked ink.

    These are image-space checks, not a test of anatomy or character identity.
    """
    x,y,z=map(_gray,(a,b,v))
    if _detail(z)<.89*min(_detail(x),_detail(y)):
        return 'nitidez'
    ab=float(cv.absdiff(a,b).mean())
    if max(cv.absdiff(u,v).mean() for u in (a,b))>ab*1.04:
        return 'desvio'
    if ab<.5:
        return 'sem_movimento'
    start,end=_tracks(x,y)
    if len(start)<10:
        return 'poucas_ancoras'
    mid,ok,cost=cv.calcOpticalFlowPyrLK(x,z,start.reshape(-1,1,2),None,winSize=(17,17),maxLevel=2)
    k=((ok!=0)&(cost<16)).ravel()
    if k.sum()<max(8,len(start)*.45):
        return 'oclusao'
    pred=start[k]*(1-t)+end[k]*t
    actual=mid.reshape(-1,2)[k]
    residual=actual-pred
    if np.quantile(np.linalg.norm(residual,axis=1),.85)>max(1.9,.009*x.shape[0]):
        return 'trajetoria'
    # Use the projected span of nearby landmarks, not the bounding box of
    # the moving cast. A rotating or opening arm can change that box rapidly.
    def spans(p):
        return np.linalg.norm(p[None,:,:]-p[:,None,:],axis=2)
    ideal=spans(pred)
    valid=(ideal>=x.shape[0]*.07)&(ideal<=x.shape[0]*.30)
    if valid.sum()>=24:
        ratio=spans(actual)[valid]/ideal[valid]
        if np.quantile(abs(ratio-1.),.90)>.065:
            return 'proporcao'
    return None


def intercalar(model,art,ids,ticks,n,proteger=()):
    """Keep every attempted frame for review, return the playback indices separately."""
    if not (len(art)==len(ids)==len(ticks)>=2 and type(n) is int and n<=168
            and ticks[0]==0 and all(type(t) is int and t>=0 for t in ticks)
            and all(k<v for k,v in zip(ticks,ticks[1:]+[n]))
            and all(type(i) is int and i>0 for i in ids)
            and all(type(i) is int and 0<=i<len(ids)-1 for i in proteger)):
        raise ValueError('Sequência ou tempos inválidos.')
    frames,selected,marks=[],[],[]
    for i,(a,b) in enumerate(zip(ticks,ticks[1:]+[n])):
        x=art[i]
        y=art[min(i+1,len(art)-1)]
        diff=cv.absdiff(x,y)
        gate=(i not in proteger and .65<diff.mean()<38 and (diff.max(axis=2)>50).mean()<.48)
        for k in range(a,b):
            v=x
            row=dict(quadro=k,base=ids[i],metodo='desenho' if k==a else 'exposicao')
            if k>a and gate:
                t=(k-a)/(b-a)
                v=model.quadro(x,y,t)
                reason=conferir(x,y,v,t)
                row.update(destino=ids[i+1],fracao=round(t,5),metodo='rife')
                if reason:
                    row.update(metodo='protegido',motivo=reason)
            marks.append(row)
            frames.append(v)
            selected.append(k+1 if row['metodo'] not in ('protegido','exposicao') else a+1)
        # Do not go back to the first drawing after playing a valid
        # intermediate. Keep only the consecutive accepted suffix.
        blocked=False
        for k in range(b-1,a,-1):
            if marks[k]['metodo']=='protegido':
                blocked=True
            if blocked and marks[k]['metodo']=='rife':
                marks[k].update(metodo='protegido',motivo='evitar_recuo')
                selected[k]=a+1
    return frames,selected,marks
