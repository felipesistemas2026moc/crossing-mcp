"""Score pose silhouettes for framing, forward motion and support.

Only geometric aggregates enter the small network. This is a ranking aid,
not face recognition, joint reconstruction, or a replacement for cast tags.
The offline trainer accepts private annotations keyed by atlas digest. It
does not install models, change the library or ingest RGB, audio or text.
"""
from __future__ import annotations

import hashlib
import json

import cv2 as cv
import numpy as np

import filme as f

ARQUIVO = 'selecao-pose-v1.json'
SAIDAS = ('corrida', 'close', 'firme')
N, H = 48, 20


def _geometria(alpha):
    """Twelve-level body profile, normalized before training or scoring."""
    if alpha.ndim != 2 or not alpha.size or alpha.size>32_000_000:
        raise ValueError('POSE_ALFA: canal alfa inválido.')
    full_h, full_w = alpha.shape
    contours = cv.findContours(np.uint8(alpha > 100), cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0]
    if not contours:
        raise ValueError('POSE_ALFA: célula vazia.')
    main = max(contours, key=cv.contourArea)
    x, y, w, h = cv.boundingRect(main)
    # Use the primary silhouette. Ignore detached dust, sparks and debris.
    mask = np.zeros((h,w), np.uint8)
    cv.drawContours(mask,[main],-1,1,cv.FILLED,offset=(-x,-y))
    mask &= np.uint8(alpha[y:y+h,x:x+w] > 100)
    valid = np.flatnonzero(mask.any(axis=1))
    if not len(valid):
        raise ValueError('POSE_ALFA: silhueta vazia.')
    bottom = int(valid[-1])
    foot = np.flatnonzero(mask[bottom])
    runs = np.split(foot,np.flatnonzero(np.diff(foot)>1)+1)
    support = float(max(runs,key=len).mean())
    # Estimate the head from a short, continuous upper mass, avoiding thin
    # weapons, single hair tips and belts. Do not use this as a face box.
    row = np.clip(np.rint(np.linspace(.025,.975,60)*(h-1)).astype(int),0,h-1)
    lines = mask[row]
    left = lines.argmax(axis=1)
    right = w-1-lines[:,::-1].argmax(axis=1)
    spans = (right-left+1)/h
    center = (left+right)/2
    widths = lines.sum(axis=1)/h
    upper = mask[int(.055*h):max(int(.055*h)+1, int(.18*h))]
    count = upper.sum(axis=0).astype(np.float32)
    width = min(w,max(1,int(.11*h)))
    strength = np.convolve(count,np.ones(width),mode='same')
    peak = int(strength.argmax())
    candidates = (np.abs(np.arange(w)-peak)<=max(1,.11*h)) & (count>0)
    head = float(np.average(np.flatnonzero(candidates),weights=count[candidates])) if candidates.any() else w*.5
    def uv(u,v):
        return (float((x+u+.5)/full_w),float((y+v+.5)/full_h))
    hip = float(np.median(center[26:35]))
    lean = abs(head-hip)/h
    spread = float(np.median(spans[-5:]))
    features = [min(3.,w/h),float(mask.mean()),lean,abs(head-support)/h,
                abs(hip-support)/h,spread, float(np.std(center)/h),float(np.std(spans)),
                float(np.median(widths[:8])),float(np.median(widths[28:35])),
                len(foot)/h, abs(hip-w/2)/h]
    for series in (spans,widths,np.abs(center-hip)/h):
        features.extend(np.median(series.reshape(12,5),axis=1))
    # Fixed, untrained comparison on the same held-out characters.
    base = [float(np.clip(.3+lean*2.-.3*spread,0,1)),
            float(np.clip(1.-.72*w/h,0,1)),
            float(np.clip(1.7*spread,0,1))]
    return (np.asarray(features,dtype=float),np.asarray(base),
            uv(head,min(h-1,.117*h)),uv(support,bottom))


def _pesos(doc):
    if doc['versao'] != 1 or doc['saidas'] != list(SAIDAS):
        raise ValueError('POSE_MODELO: versão incompatível.')
    keys = dict(media=(N,),escala=(N,),w1=(N,H),b1=(H,),w2=(H,len(SAIDAS)),b2=(len(SAIDAS),))
    model = {}
    for key,shape in keys.items():
        a = np.asarray(doc[key],dtype=float)
        if a.shape!=shape or not np.isfinite(a).all() or np.max(np.abs(a))>100:
            raise ValueError('POSE_MODELO: parâmetros inválidos.')
        model[key]=a
    if np.min(model['escala']) < .001:
        raise ValueError('POSE_MODELO: escala inválida.')
    return model


def carregar():
    """Read approved numeric weights from the current private workspace only."""
    path = f.HOME/'direcao'/ARQUIVO
    try:
        if path.resolve()!=path or not path.is_file() or path.stat().st_size>262144:
            return None
        doc = json.loads(path.read_bytes())
        if doc['validacao']['aprovado'] is not True:
            return None
        return _pesos(doc)
    except (OSError,KeyError,ValueError,TypeError,OverflowError,RecursionError,RuntimeError):
        return None


def _rede(x,m):
    a = np.clip((x-m['media'])/m['escala'],-4.,4.)
    hidden = np.tanh(a@m['w1']+m['b1'])
    out = 1./(1.+np.exp(-np.clip(hidden@m['w2']+m['b2'],-24,24)))
    return a,hidden,out


def analisar(alpha, modelo=None):
    """'corrida' scores a walking/running stride, 'firme' a stable base."""
    x,base,head,foot = _geometria(alpha)
    scores = _rede(x,modelo)[2] if modelo is not None else base
    return dict(cabeca=head,apoio=foot,neural=modelo is not None,
                **dict(zip(SAIDAS,map(float,scores))))


def _ajustar(x,y,seed):
    """Full-batch tanh MLP. Adam, fixed epochs and balanced binary targets."""
    rng = np.random.default_rng(seed)
    m = dict(media=x.mean(axis=0),escala=np.maximum(x.std(axis=0),.01),
             w1=rng.normal(0.,.11,(N,H)),b1=np.zeros(H),
             w2=rng.normal(0.,.11,(H,y.shape[1])),b2=np.zeros(y.shape[1]))
    pos = y.mean(axis=0)
    if np.any((pos<=0)|(pos>=1)):
        raise ValueError('POSE_TREINO: cada rótulo exige exemplos positivos e negativos.')
    balance = np.where(y,.5/pos,.5/(1.-pos))
    v,s = {},{}
    for t in range(1,241):
        a,h,p = _rede(x,m)
        e = (p-y)*balance/len(x)
        r = (e@m['w2'].T)*(1.-h*h)
        for k,g in [('w2',h.T@e),('b2',e.sum(0)),('w1',a.T@r),('b1',r.sum(0))]:
            if k.startswith('w'):
                g = g+.002*m[k]
            v[k] = .9*v.get(k,0)+.1*g
            s[k] = .999*s.get(k,0)+.001*(g*g)
            m[k] -= .009*(v[k]/(1.-.9**t))/(np.sqrt(s[k]/(1.-.999**t))+1e-8)
    return m


def _avaliar(y,p):
    hits = ((p>=.5)==y)
    metrics = {}
    for j,name in enumerate(SAIDAS):
        pos = y[:,j].astype(bool)
        if min(pos.sum(),(~pos).sum())<4:
            raise ValueError('POSE_TESTE: amostra insuficiente por classe.')
        metrics[name]=round(float((hits[pos,j].mean()+hits[~pos,j].mean())/2.),5)
    return metrics


def treinar(elenco, rotulos, reservar, seed=27):
    """Private, offline fitting. Hold out entire actors by canonical cast key.

    rotulos maps each approved sheet SHA256 to one [stride,close,support]
    row per cell in reading order. No inferred labels or missing negatives.
    Returns plain data, never promotes or installs the candidate.
    """
    import atlas
    from PIL import Image
    features,baseline,labels,split = [],[],[],[]
    seen,actors = {},set()
    for actor,sheets in sorted(elenco.items()):
        for item in sheets:
            row = atlas.consultar_atlas(atlas=item['atlas'])
            digest = row['sha256']
            if digest not in rotulos:
                continue
            if digest in seen:
                if seen[digest]!=actor:
                    raise ValueError('POSE_TREINO: há uma prancha com mais de uma identidade.')
                continue
            nx,ny=row['grade']
            ys=np.asarray(rotulos[digest],dtype=float)
            if ys.shape!=(nx*ny,len(SAIDAS)) or not np.isin(ys,[0,1]).all():
                raise ValueError('POSE_TREINO: revise as marcações da grade.')
            path=f.recurso(row['fonte'],('.png',))
            if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
                raise ValueError('POSE_TREINO: imagem modificada após anotação.')
            with Image.open(path) as image:
                if image.width*image.height>32000000 or 'A' not in image.getbands():
                    raise ValueError('POSE_TREINO: canal alfa ausente ou imagem muito grande.')
                alpha=np.asarray(image.getchannel('A'))
            h,w=alpha.shape
            for i,label in enumerate(ys):
                y,x=divmod(i,nx)
                feat,base,*_=_geometria(alpha[y*h//ny:(y+1)*h//ny,x*w//nx:(x+1)*w//nx])
                features.append(feat)
                baseline.append(base)
                labels.append(label)
                split.append(actor in reservar)
            seen[digest]=actor
            actors.add(actor)
    if set(rotulos)!=set(seen) or not set(reservar)<=actors or len(set(reservar))<2 or len(actors-set(reservar))<3:
        raise ValueError('POSE_TREINO: verifique o acervo e os grupos de validação.')
    held=np.asarray(split,dtype=bool)
    x=np.asarray(features)
    y=np.asarray(labels)
    m=_ajustar(x[~held],y[~held],seed)
    scores=_avaliar(y[held],_rede(x[held],m)[2])
    fixed=_avaliar(y[held],np.asarray(baseline)[held])
    approved=all(scores[k]>max(.55,fixed[k]) for k in scores)
    report=dict(aprovado=approved,rede=scores,heuristica=fixed,
                treino=int((~held).sum()),teste=int(held.sum()),personagens=len(actors),
                pranchas=len(seen),reservados=len(set(reservar)),metrica='acurácia balanceada por rótulo')
    return dict(versao=1,saidas=list(SAIDAS),validacao=report,semente=seed,
                marcacoes=rotulos,teste_por_prancha=sorted(k for k,a in seen.items() if a in reservar),
                **{k:v.tolist() for k,v in m.items()})
