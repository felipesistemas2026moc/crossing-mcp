"""Pose and momentum matching for synchronized pairs or a single performer."""
from copy import deepcopy
import math

import numpy as np

import captura3d


_FEATURES=('pelvis','chest','head','wrist_l','wrist_r','knee_l','knee_r',
           'ankle_l','ankle_r','toe_l','toe_r','shoulder_l','shoulder_r')
_BONES=(('pelvis','chest'),('chest','neck'),('neck','head'),('head','nose'))+tuple(
    (a+'_'+s if a not in ('pelvis','chest') else a,b+'_'+s)
    for s in ('l','r') for a,b in (('pelvis','hip'),('hip','knee'),('knee','ankle'),
                                   ('ankle','toe'),('chest','shoulder'),
                                   ('shoulder','elbow'),('elbow','wrist')))


def _features(frames,fps):
    """Horizontal translation is free. Floor-relative height and velocity count."""
    p=np.array([[[q[k] for k in _FEATURES] for q in frame] for frame in frames])
    v=np.gradient(p,axis=0)*fps
    base=p[:,:,0,:].mean(axis=1)
    base[:,1]=0.
    feet=(p[:,:,[7,8],1]<.13)&(np.abs(v[:,:,[7,8],1])<.65)
    # Velocity measured over 75 ms and a contact-state mismatch cost in metres.
    desc=np.concatenate((p-base[:,None,None,:],v*.075),axis=2).reshape(len(frames),-1,3)
    return desc,feet.reshape(len(frames),-1).astype(float),base


def _match(first,second,count,search,fps):
    # Compare the midpoints of every candidate crossfade. Compute one rigid
    # yaw and translation for the entire incoming take, shared across actors.
    n=min(len(first)-count,search)
    m=min(len(second)-count,search)
    middle=count//2
    a,fa,ca=_features(first[-count-n:],fps)
    b,fb,cb=_features(second[:count+m],fps)
    ia=slice(middle,middle+n+1)
    ib=slice(middle,middle+m+1)
    a,b,fa,fb=a[ia],b[ib],fa[ia],fb[ib]
    dot=a[:,:,0]@b[:,:,0].T+a[:,:,2]@b[:,:,2].T
    cross=a[:,:,2]@b[:,:,0].T-a[:,:,0]@b[:,:,2].T
    energy=(np.sum(a*a,axis=(1,2))[:,None]+np.sum(b*b,axis=(1,2))[None,:]
            -2*(np.hypot(dot,cross)+a[:,:,1]@b[:,:,1].T))
    cost=np.maximum(0.,energy)/a.shape[1]
    cost+=.033*np.mean(np.abs(fa[:,None]-fb[None,:]),axis=2)
    # Break ties in favour of the smallest edit. Keep named events and
    # conversations in both takes unless a closer geometric match warrants a trim.
    cost+=((np.arange(n,-1,-1)[:,None]+np.arange(m+1)[None,:])*.018/fps)**2
    i,j=np.unravel_index(int(cost.argmin()),cost.shape)
    angle=math.atan2(cross[i,j],dot[i,j])
    c,s=math.cos(angle),math.sin(angle)
    rot=np.array([[c,0.,-s],[0.,1.,0.],[s,0.,c]])
    shift=ca[middle+i]-rot@cb[middle+j]
    return int(len(first)-count-n+i),int(j),rot,shift,angle,float(cost[i,j])


def _blend(a,b,u):
    """Interpolate directions and lengths separately, without shrinking bones."""
    w=u*u*(3.-2.*u)
    p={k:(1-w)*np.array(v)+w*np.array(b[k]) for k,v in a.items()}
    for root,end in _BONES:
        va=np.subtract(a[end],a[root])
        vb=np.subtract(b[end],b[root])
        direction=va*(1-w)+vb*w
        length=np.linalg.norm(va)*(1-w)+np.linalg.norm(vb)*w
        d=np.linalg.norm(direction)
        if d<1.e-9:
            direction=va if w<.5 else vb
            d=np.linalg.norm(direction)
        p[end]=p[root]+direction*(length/max(d,1.e-9))
    # An ankle or toe planted in both inputs should not sink under the floor.
    delta=max(0.,max(min(a[k][1],b[k][1])-p[k][1] for k in
                    ('ankle_l','ankle_r','toe_l','toe_r')))
    return {k:(v+[0.,delta,0.]).tolist() for k,v in p.items()}


def _join(a,b,count,search):
    fps=a['fps']
    first,second=a['quadros'],b['quadros']
    if fps!=b['fps'] or len(first[0])!=len(second[0]):
        raise ValueError('Combine o mesmo elenco na mesma ordem e frequência de quadros.')
    if min(len(first),len(second))<count:
        raise ValueError('Transição mais longa que o trecho. Reduza transicao.')
    i,j,rot,shift,angle,cost=_match(first,second,count,search,fps)
    if i+len(second)-j>min(3600,120*fps):
        raise ValueError('Divida a montagem em trechos de até 3600 quadros e 120 segundos.')
    def transform(actor):
        points=np.array(list(actor.values()))@rot.T+shift
        return dict(zip(actor,points.tolist()))
    incoming=[[transform(actor) for actor in frame] for frame in second[j:]]
    result=first[:i]
    for n in range(count):
        frame=[]
        for p,q in zip(first[i+n],incoming[n]):
            if p.keys()!=q.keys():
                raise ValueError('Use as mesmas articulações auxiliares durante a transição.')
            frame.append(_blend(p,q,n/(count-1)))
        result.append(frame)
    result.extend(incoming[count:])
    seam=(i+count/2)/fps
    events=[e for e in a['eventos'] if e['segundo']<seam]
    for old in b['eventos']:
        e=deepcopy(old)
        e['segundo']+=(i-j)/fps
        if e['segundo']<seam:
            continue
        e['segundo']=min(e['segundo'],len(result)/fps)
        if type(e.get('apice')) in (float,int):
            e['apice']+=(i-j)/fps
        if 'ponto' in e:
            v=e['ponto']
            if (not isinstance(v,list) or len(v)!=3
                    or any(type(x) not in (int,float) or not -1000<=x<=1000 for x in v)):
                raise ValueError('O ponto de um evento 3D precisa de três coordenadas em metros.')
            e['ponto']=(rot@v+shift).tolist()
        events.append(e)
    report=dict(inicio=i,descartados_final=len(first)-i-count,descartados_inicio=j,
                quadros_fusao=count,giro_graus=round(math.degrees(angle),4),
                deslocamento_m=shift.round(5).tolist(),custo=round(cost,7),
                eventos_descartados=len(a['eventos'])+len(b['eventos'])-len(events))
    return dict(quadros=result,eventos=events,fps=fps),report


def combinar(fontes:list[str],transicao:float=.2,busca:float=.4):
    """Stitch 2–8 takes in the given order. Times are expressed in seconds."""
    if not isinstance(fontes,list) or not 2<=len(fontes)<=8:
        raise ValueError('Informe de duas a oito fontes de poses 3D.')
    if (type(transicao) not in (int,float) or not .05<=transicao<=1.
            or type(busca) not in (int,float) or not 0<=busca<=2.):
        raise ValueError('Use transicao de 0,05 a 1 segundo e busca de 0 a 2 segundos.')
    data=captura3d.importar(fontes[0])
    count=max(2,round(transicao*data['fps']))
    search=round(busca*data['fps'])
    joins=[]
    for path in fontes[1:]:
        take=captura3d.importar(path)
        data,report=_join(data,take,count,search)
        joins.append(report)
    out=captura3d.validar(data)
    out['captura']=dict(emendas=joins,metodo='Proximidade de poses, velocidades e apoios',
                        aviso='Revise eventos cortados e contatos dos pés na transição.')
    return out
