"""Private shot demonstrations for the director, compiled offline by the operator.

Fit a smooth camera path from the edited keyframes. Retain the native cut
clock, impact, art and seed. Only reviewed single-plane inserts are eligible.
No reference video, executable code or model is loaded at inference time.
"""
import json
import re
import numpy as np
import retomada_tomadas as cache
from roteiro2d import Efeito


def _require(ok):
    if not ok:
        raise ValueError('EXEMPLO: confira a arte, as exposições e as chaves de câmera.')


def _key(data, p, d):
    layers=p.get('camadas',[])
    if (len(layers)!=1 or layers[0].get('papel')!='plano' or
            any(c.get('corte') for c in p.get('camera',[])) or p.get('manter_camera')):
        return None
    layer=layers[0]
    if not re.fullmatch('[a-f0-9]{64}',layer.get('sha256') or ''):
        return None
    return cache.chave(dict(elenco=data['elenco'],cenario=data['cenario'],ator=d.get('ator'),
                            acao=d['acao'],arte=layer['sha256'],grade=layer['grade'],
                            poses=[k['celula'] for k in layer['poses']],
                            efeitos=[e['tipo'] for e in p.get('efeitos',[])]))


def _lente(keys,n):
    # Fit a position per frame with an acceleration penalty. Unmodified end
    # points preserve cuts that match the composition of the next drawing.
    a=np.asarray(keys,float)
    _require(3<=n<=168 and a.ndim==2 and a.shape[1]==4 and 2<=len(a)<=n
             and np.isfinite(a).all() and a[0,0]==0 and a[-1,0]==n-1
             and (np.diff(a[:,0])>0).all() and (a[:,0]==np.round(a[:,0])).all())
    idx=a[:,0].astype(int)
    design=np.eye(n)[idx]
    accel=np.diff(np.eye(n),n=2,axis=0)
    curve=np.linalg.solve(design.T@design + 1.8*(accel.T@accel),design.T@(a[:,1:]/100))
    curve[[0,-1]]=a[[0,-1],1:]/100
    curve[:,2]=np.clip(curve[:,2],1,1.65)
    border=.5/curve[:,2:3]
    curve[:,:2]=np.clip(curve[:,:2],border,1-border)
    return curve.round(6).tolist()


def compilar(data,notes,source):
    """Operator input is a list of shot edits, never inferred from a final MP4."""
    _require(re.fullmatch('[a-f0-9]{64}',source))
    doc={}
    for row in notes:
        pairs=[(p,d) for p,d in zip(data['planos'],data['direcao'])
               if (d['acao'],d.get('ator'))==(row['acao'],row['ator'])]
        _require(len(pairs)==1)
        p,d=pairs[0]
        key=_key(data,p,d)
        _require(key and key not in doc)
        n=round(24*p['duracao'])
        ticks=row['exposicoes']
        _require(len(ticks)==len(p['camadas'][0]['poses']) and ticks[0]==0
                 and all(type(k) is int and 0<=k<n for k in ticks)
                 and all(x<y for x,y in zip(ticks,ticks[1:])))
        effects=[]
        for raw in row.get('efeitos',[]):
            e=Efeito.model_validate(raw)
            _require(e.tipo in ('fagulhas','tracos_rapidos','luz_indireta')
                     and 0<=e.inicio<e.fim<=n/24 and not e.seguir)
            effects.append(dict(raw,inicio=e.inicio*24/n,fim=e.fim*24/n))
        _require(len(effects)<=4)
        doc[key]=dict(origem=source,objetivo=row['objetivo'],quadros=n,
                      curva=_lente(row['lente'],n),tempos=ticks,efeitos=effects)
    return doc


def aplicar(data,home):
    path=home/'direcao'/'exemplos-v1.json'
    if not path.exists():
        return
    _require(path.resolve()==path and path.is_file() and path.stat().st_size<=8*1024**2)
    index=json.loads(path.read_bytes())
    _require(index['versao']==1)
    for p,d in zip(data['planos'],data['direcao']):
        key=_key(data,p,d)
        item=index['planos'].get(key)
        if not item or item.get('validado') is not True:
            continue
        n=round(24*p['duracao'])
        length=item['quadros']
        if not .75<=n/length<=1.33:
            continue
        poses=p['camadas'][0]['poses']
        ticks=[round(t*n/length) for t in item['tempos']]
        _require(len(ticks)==len(poses) and ticks[0]==0)
        if len(set(ticks))!=len(ticks) or ticks[-1]>=n:
            continue
        # Never move an impact under an existing sound or camera cut.
        hit=d.get('quadro_impacto')
        old=[round(k['segundo']*24) for k in poses]
        if hit is not None and (hit not in old or ticks[old.index(hit)]!=hit):
            continue
        curve=np.asarray(item['curva'],float)
        _require(curve.shape==(length,3) and np.isfinite(curve).all())
        clock=np.unique(np.linspace(0,n-1,min(80,n)).round().astype(int))
        fit=np.array([np.interp(clock*(length-1)/(n-1),np.arange(length),v) for v in curve.T]).T
        p['camera']=[dict(segundo=int(k)/24,centro=[float(x),float(y)],zoom=float(z),continuidade=True)
                     for k,(x,y,z) in zip(clock,fit)]
        for pose,t in zip(poses,ticks):
            pose['segundo']=t/24
        for e in p.get('efeitos',[]):
            t=round(24*e['inicio'])
            if t in old and abs(t-24*e['inicio'])<1e-5 and ticks[old.index(t)]/24<e['fim']:
                e['inicio']=ticks[old.index(t)]/24
        for e in item['efeitos']:
            p.setdefault('efeitos',[]).append(dict(e,inicio=e['inicio']*p['duracao'],fim=e['fim']*p['duracao']))
        d['exemplo_direcao']=dict(id=key[:16],objetivo=item['objetivo'],referencia_24fps=length)
