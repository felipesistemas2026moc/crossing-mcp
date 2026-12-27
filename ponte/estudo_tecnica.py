"""Learn phase-local light and movement from reviewed, private video intervals.

The network has no image decoder. Archive actual source keyframes separately,
never splice them into the generated shot or distribute the training corpus.
"""
import hashlib
import json
from pathlib import Path
import cv2 as cv
import numpy as np

FASES=('olhar','selo','abertura','reacao','fluxo','imersao')
ARQUIVO='expansao-v1.json'


def entradas(i, n):
    t=np.linspace(-1,1,n)[:,None]
    one=np.eye(len(FASES))[np.full(n,i)]
    return np.column_stack([one,one*t,one*np.cos(np.pi*t),one*np.sin(np.pi*t)])


def prever(x, w):
    a,b,c,d=w
    return np.tanh(x@a+b)@c+d


def ajustar(alvos):
    """Fit a small MLP. Reserve two contiguous windows per phase plus a gap."""
    x=np.vstack([entradas(i,len(y)) for i,y in enumerate(alvos)])
    y=np.vstack(alvos)
    t=np.hstack([np.linspace(0,1,len(a)) for a in alvos])
    dist=np.minimum(abs(t-.29),abs(t-.73))
    treino=dist>.093
    teste=dist<.055
    u,v=x[treino],y[treino]
    rng=np.random.default_rng(503)
    w=[rng.normal(0,.24,(x.shape[1],24)),np.zeros(24),
       rng.normal(0,.13,(24,2)),np.zeros(2)]
    m=[np.zeros_like(a) for a in w]
    s=[np.zeros_like(a) for a in w]
    for step in range(1,451):
        a,b,c,d=w
        h=np.tanh(u@a+b)
        err=(h@c+d-v)/len(u)
        grad=(err@c.T)*(1-h*h)
        for j,g in enumerate([u.T@grad,grad.sum(0),h.T@err,err.sum(0)]):
            m[j]=.9*m[j]+.1*g
            s[j]=.999*s[j]+.001*g*g
            w[j]-=.008*(m[j]/(1-.9**step))/(np.sqrt(s[j]/(1-.999**step))+1e-8)
    # A constant mean for each phase is a stronger baseline than a global mean.
    k=len(FASES)
    base=x[teste,:k]@((u[:,:k].T@v)/u[:,:k].sum(0)[:,None])
    def mse(pred):
        return np.mean((y[teste]-pred)**2,axis=0).tolist()
    antes=mse(base)
    depois=mse(prever(x[teste],w))
    ok=[b<a*.98 for a,b in zip(antes,depois)]
    return dict(versao=1,fases=list(FASES),pesos=[a.tolist() for a in w],
                medias=(np.eye(k)@((u[:,:k].T@v)/u[:,:k].sum(0)[:,None])).tolist(),
                avaliacao=dict(treino=int(treino.sum()),teste=int(teste.sum()),
                               intervalo=int((~(treino|teste)).sum()),erro_base=antes,
                               erro_modelo=depois,usar=ok))


def curvas(modelo,nome,n=32):
    i=FASES.index(nome)
    if modelo['versao']!=1 or modelo['fases']!=list(FASES):
        raise ValueError('Versão de estudo incompatível.')
    w=[np.asarray(a,dtype=float) for a in modelo['pesos']]
    if [a.shape for a in w]!=[(24,24),(24,),(24,2),(2,)]:
        raise ValueError('Dimensão inválida.')
    y=prever(entradas(i,n),w)
    ok=modelo['avaliacao']['usar']
    if len(ok)!=2 or not all(type(a) is bool for a in ok) or not any(ok):
        raise ValueError('Sem curva validada.')
    y=np.where(ok,y,modelo['medias'][i])
    if y.shape!=(n,2) or not np.isfinite(y).all():
        raise ValueError('Curva inválida.')
    return y.clip(0,1).round(5).tolist()


def extrair(video, destino, intervalos):
    """Local CLI only. Frame ranges are zero-based and end-exclusive."""
    if set(intervalos)!=set(FASES):
        raise ValueError('Indique as seis fases.')
    spans=[intervalos[k] for k in FASES]
    if any(not (0<=a<b and 24<=b-a<=480) for a,b in spans) or any(
            b>c for (_,b),(c,_) in zip(spans,spans[1:])):
        raise ValueError('Use intervalos ordenados e disjuntos de 24 a 480 quadros.')
    destino.mkdir(mode=0o700,parents=True,exist_ok=False)
    with video.open('rb') as stream:
        sha=hashlib.file_digest(stream,'sha256').hexdigest()
    cap=cv.VideoCapture(str(video))
    fps=cap.get(cv.CAP_PROP_FPS)
    if not cap.isOpened() or not 1<=fps<=240:
        cap.release()
        raise ValueError('Vídeo inválido.')
    arquivos=[]
    alvos=[]
    vistos=set()
    try:
        for nome,(a,b) in zip(FASES,spans):
            if not cap.set(cv.CAP_PROP_POS_FRAMES,a):
                raise ValueError('Busca indisponível.')
            rows=[]
            old=None
            samples={}
            for j in range(a,b):
                ok,frame=cap.read()
                if not ok or abs(cap.get(cv.CAP_PROP_POS_FRAMES)-j-1)>.5:
                    raise ValueError('Quadro ausente ou fora de ordem.')
                gray=cv.cvtColor(cv.resize(frame,(192,108),interpolation=cv.INTER_AREA),cv.COLOR_BGR2GRAY)
                delta=0 if old is None else cv.absdiff(gray,old).mean()/70
                rows.append([gray.mean()/255,min(1,delta)])
                old=gray
                if j in np.linspace(a,b-1,7).round().astype(int):
                    samples[j]=frame
            for j,frame in samples.items():
                dig=hashlib.sha256(frame.tobytes()).hexdigest()
                if dig in vistos:
                    continue
                vistos.add(dig)
                arq=nome+'-'+str(j)+'.png'
                if not cv.imwrite(str(destino/arq),frame):
                    raise IOError('Não foi possível arquivar o quadro.')
                arquivos.append(dict(arquivo=arq,quadro=j,segundo=round(j/fps,5),fase=nome,
                                     sha256=hashlib.sha256((destino/arq).read_bytes()).hexdigest()))
            alvos.append(rows)
    finally:
        cap.release()
    r=ajustar(alvos)
    r.update(fonte_sha256=sha,fps=fps,intervalos=intervalos,quadros=arquivos,
             canais=['luminancia','variacao_temporal'])
    (destino/ARQUIVO).write_text(json.dumps(r,allow_nan=False),encoding='utf8')
    return r


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('video',type=Path)
    cli.add_argument('destino',type=Path)
    cli.add_argument('intervalos',help='JSON with frame pairs per phase')
    args=cli.parse_args()
    cv.setNumThreads(2)
    r=extrair(args.video,args.destino,json.loads(args.intervalos))
    print(r['fonte_sha256'],len(r['quadros']),r['avaliacao'])
