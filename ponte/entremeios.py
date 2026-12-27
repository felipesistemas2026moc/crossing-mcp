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


def _contrast(gray):
    # Local zero-mean contrast reduces flow errors when a flash changes exposure.
    x=gray.astype('f')
    d=x-cv.GaussianBlur(x,(19,19),6)
    return np.uint8(np.clip(128+35*d/np.sqrt(cv.blur(d*d,(19,19))+100),0,255))


def _consistency(v,r,grid):
    delta=_norm(v+_warp(r,grid+v))
    return 1/(1+delta/(.7+.06*_norm(v)))


def _support(src,dst,v,confidence,grid):
    # Require bidirectional agreement *and* matching local structure. Endpoint
    # consistency alone accepts unrelated flat fills or two different skies.
    uv=grid+v
    h,w=src.shape
    valid=(uv[...,0]>=0)&(uv[...,0]<w-1)&(uv[...,1]>=0)&(uv[...,1]<h-1)
    a=src.astype('f')-128
    b=_warp(dst,uv).astype('f')-128
    def local(x):return cv.blur(x,(11,11))
    nx=local(a*b)/np.sqrt((local(a*a)+64)*(local(b*b)+64))
    accepted=(nx>.25)&(confidence>.30)&valid
    return float(accepted.mean()),float((nx*valid).mean())


def motion(a,b,report=None):
    """Gather flow evidence without using the middle reference frame."""
    _assert(a.shape==b.shape,'IMAGEM: desenhos com tamanhos diferentes.')
    a,b=_small(a,512),_small(b,512)
    ga,gb=(cv.cvtColor(im,cv.COLOR_BGR2GRAY) for im in (a,b))
    err=cv.absdiff(ga,gb)
    delta=float(err.mean())
    if report is not None:
        report.update(diferenca=round(delta,3),luz=round(float(gb.mean()-ga.mean()),2))
    if delta<.48:
        return None,'pausa' if cv.absdiff(a,b).mean()<2 else 'corte'
    if min(ga.std(),gb.std())<4:return None,'corte'
    major=delta>46 or (err>54).mean()>.36
    flow=cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_FAST)
    flow.setFinestScale(1)
    grid=_grid(ga.shape[1],ga.shape[0])
    def estimate(x,y):
        ab,ba=flow.calc(x,y,None),flow.calc(y,x,None)
        qa,qb=_consistency(ab,ba,grid),_consistency(ba,ab,grid)
        return ab,ba,qa,qb,float(min(qa.mean(),qb.mean()))
    if not major:
        ab,ba,qa,qb,q=estimate(ga,gb)
        if report is not None:report['confianca']=round(q,4)
        if q>=.39:
            return (a,b,grid,ab,ba,qa,qb),'fluxo'
    # Disambiguate an illumination change from a new shot. Refuse untextured
    # saturations, inversion and unsupported motion instead of blending a cut.
    na,nb=_contrast(ga),_contrast(gb)
    ab,ba,qa,qb,q=estimate(na,nb)
    sa,ca=_support(na,nb,ab,qa,grid)
    sb,cb=_support(nb,na,ba,qb,grid)
    coverage,agreement=min(sa,sb),min(ca,cb)
    if report is not None:
        report.update(contraste_local=True,cobertura=round(coverage,4),
                      correlacao=round(agreement,4),confianca=round(q,4))
    if major:
        if coverage<.32 or agreement<.31 or q<.30:return None,'corte'
    elif coverage<.26 or agreement<.26 or q<.265:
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


def _fit(train,epochs,progress,cancel,selection=None):
    rng=np.random.default_rng(37)
    weights=[(rng.normal(size=s)*math.sqrt(1.5/s[0])).astype('f') if len(s)==2
             else np.zeros(s,'f') for s in SHAPES]
    weights[-2].fill(0)
    first=[np.zeros_like(w) for w in weights]
    second=[np.zeros_like(w) for w in weights]
    step=0
    best=None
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
        # Selection is distinct from the final test. Keep a copy before
        # updating weights so a poor last epoch cannot replace a better one.
        if selection is not None:
            error=evaluate(weights,selection)['mae_rede']
            if best is None or error<best[0]:
                best=(error,epoch+1,[w.copy() for w in weights])
        progress(.77+.17*(epoch+1)/epochs,f'Ajuste {epoch+1}/{epochs}')
    return (best[2],best[1]) if best else (weights,epochs)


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
    return dict(pixels=len(val),mae_rede=mae(pred),mae_dissolucao=mae(pa*(1-t)+pb*t),mae_fluxo=mae((1-t)*a+t*b),mae_repetir=mae(pa))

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
                       fps:Literal[12,15,24,25,30,48,50,60]=24,epocas:int=12,comparar_com:f.Id|None=None)->dict:
    """Treine visibilidade e detalhe com MP4/MOV autorizados da conexão. Use a cadência real do material.
    Reserve o quinto final de cada clipe para teste. comparar_com mede outra rede no mesmo teste. Cada treino cria um novo modelo privado, sem substituir o anterior."""
    _assert(autorizado is True,'DIREITOS: confirme autorização para treinar com as referências.')
    _assert(1<=epocas<=80 and 1<=len(nome.strip())<=80,'CONFIG: use 1–80 épocas e nome curto.')
    list(_sources(videos))
    if comparar_com:_read(comparar_com)
    return tarefas.iniciar('treino2d',dict(videos=videos,nome=nome.strip(),fps=fps,
                                          epocas=epocas,comparar_com=comparar_com))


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


def _training_boundaries(n):
    # Short clips may lack room for model selection. The last 20% remains
    # reserved even in that case and never determines the checkpoint.
    end=int(.8*n)
    return (int(.7*n) if n>=40 else end),end


def _independent(train_hashes,selection,test,metrics):
    """Exclude exact decoded overlap across splits, including re-used takes."""
    used=set(train_hashes)
    result=[]
    for name,entries in (('selecao',selection),('teste',test)):
        current=set()
        independent=[]
        for j,ids,block,check in entries:
            if not used.isdisjoint(ids):
                metrics[j]['sobrepostos']+=1
                continue
            current.update(ids)
            metrics[j][name]+=1
            independent.append((j,block,check))
        used.update(current)
        result.append(independent)
    return result


def executar(op,progress,cancel):
    cv.setNumThreads(2)
    previous=Rede(op['comparar_com']) if op.get('comparar_com') else None
    if 'pranchas' in op:return _train_sheets(op,previous,progress,cancel)
    fps=op['fps']
    rngs=[np.random.default_rng(i) for i in (134,135,136)]
    pool=np.random.default_rng(137)
    train,selection,test=[],[],[]
    train_hashes=set()
    materiais=[]
    fontes=list(_sources(op['videos']))
    for j,(path,info) in enumerate(fontes):
        n=int(info['duracao']*fps)
        cut,split=_training_boundaries(n)
        frames=captura._video(path,fps,0.,info['duracao'],n,cancel)
        buf=[]
        metrics=dict(treino=0,selecao=0,teste=0,descartados=0,sobrepostos=0,
                     inicio_teste=split,inicio_selecao=cut if cut<split else None)
        stride=max(1,round(n*len(fontes)/900))
        checks=[]
        eligible=0
        try:
            for i,rgb in enumerate(frames):
                if cancel():raise InterruptedError()
                a=cv.cvtColor(_small(rgb,288),cv.COLOR_RGB2BGR)
                if i in (cut,split):buf.clear()
                if buf:_assert(buf[-1][0].shape==a.shape,'VIDEO: dimensões variáveis.')
                buf.append((a,hashlib.sha256(a.data).digest()))
                if len(buf)>4:buf.pop(0)
                if i%4==0:progress(.76*(j+(i+1)/n)/len(fontes),f'Clipe {j+1}, quadro {i+1}/{n}')
                if len(buf)<3 or i%stride:continue
                width=3 if len(buf)==4 and (i//stride)%3==0 else 2
                seq,ids=zip(*buf[-width-1:])
                role=0 if i<cut else (1 if i<split else 2)
                rng=rngs[role]
                if role==0 and rng.random()<.5:seq=seq[::-1]
                data,reason=motion(seq[0],seq[-1])
                if data is None:
                    metrics['descartados']+=1
                    continue
                k=int(rng.integers(1,width))
                block=_sample(data,seq[k],k/width,rng,role!=0)
                if role==0:
                    train.append(block)
                    train_hashes.update(ids)
                    metrics['treino']+=1
                elif role==1:
                    selection.append((j,ids,block,None))
                else:
                    # Bounded reservoir for an end-to-end check on complete
                    # frames including occlusion handling, after model fitting.
                    eligible+=1
                    slot=len(checks) if len(checks)<4 else int(pool.integers(eligible))
                    probe=None
                    if slot<4:
                        if slot<len(checks):
                            prev=checks[slot]
                            test[prev]=(*test[prev][:3],None)
                            checks[slot]=len(test)
                        else:checks.append(len(test))
                        probe=(seq[0],seq[-1],seq[k],k/width)
                    test.append((j,ids,block,probe))
        finally:
            frames.close()
        materiais.append(metrics)
    selection,test=_independent(train_hashes,selection,test,materiais)
    for j,m in enumerate(materiais):
        _assert(m['treino'] and m['teste'],
                f'AMOSTRAS: clipe {j+1} sem movimento independente em ambas as partes. Recorte ação contínua sem repetição.')
    return _save_candidate(op,train,selection,test,materiais,previous,progress,cancel)


def _sheet_digest(name):
    h=hashlib.sha256()
    with f.recurso(name,f.FOTOS).open('rb') as fp:
        for block in iter(lambda:fp.read(1048576),b''):h.update(block)
    return h.hexdigest()


def treinar_pranchas(imagens:list[f.Arquivo],grade:tuple[int,int],sequenciais:bool=False,
                     autorizado:bool=False,proteger:list[list[int]]|None=None,margem:int=0,
                     nome:str='Pranchas',epocas:int=12,comparar_com:f.Id|None=None,
                     validar_apenas:bool=True)->dict:
    """Treino supervisionado opcional com 2–12 pranchas opacas de ação contínua, a intervalos iguais.
    Declare sequenciais e autorizado. Última prancha para teste, penúltima para seleção se houver três
    ou mais. proteger contém uma lista de pares por prancha. [4] isola o corte 4→5. Valida só as
    fontes e a grade por padrão. Para avaliar os pares antes de treinar, use diagnosticar_entremeios."""
    _assert(autorizado is True,'DIREITOS: confirme autorização para treino com todas as pranchas.')
    _assert(sequenciais is True,'ORDEM: use desenhos consecutivos com tempos iguais, sem poses avulsas.')
    _assert(2<=len(imagens)<=12 and len(set(imagens))==len(imagens),
            'GRUPO: envie de 2 a 12 pranchas distintas.')
    _assert(1<=epocas<=80 and 1<=len(nome.strip())<=80,'CONFIG: use 1–80 épocas e nome curto.')
    if comparar_com:_read(comparar_com)
    count=grade[0]*grade[1]
    skips=proteger if proteger is not None else [[] for _ in imagens]
    _assert(len(skips)==len(imagens) and all(len(row)<=63 and all(1<=k<count for k in row) for row in skips),
            'PROTECAO: use uma lista de pares por prancha, começando pelo número 1.')
    checks=[]
    roles=['treino']*(len(imagens)-1)+['teste']
    if len(roles)>2:roles[-2]='selecao'
    available=[]
    for name,row in zip(imagens,skips):
        digest=_sheet_digest(name)
        _assert(digest not in checks,'GRUPO: conteúdo duplicado. Separe tomadas diferentes.')
        checks.append(digest)
        next(_drawing_sequence([name],grade,margem))
        available.append(sum(i not in row and i+1 not in row for i in range(1,count-1)))
    _assert(min(available)>0 and available[-1]>=2 and sum(
        n for n,role in zip(available,roles) if role=='treino')>=8,
        'AMOSTRAS: reserve pelo menos 8 trios para treino e 2 para teste.')
    if validar_apenas:
        return dict(validar_apenas=True,papeis=roles,trios_possiveis=available,
                    aviso='Grade validada. Verifique movimento e oclusões em diagnosticar_entremeios.')
    return tarefas.iniciar('treino2d',dict(pranchas=imagens,grade=grade,margem=margem,
            sequenciais=True,autorizado=True,proteger=skips,fingerprints=checks,papeis=roles,
            nome=nome.strip(),epocas=epocas,comparar_com=comparar_com))


def _train_sheets(op,previous,progress,cancel):
    _assert(op.get('autorizado') is True and op.get('sequenciais') is True,
            'DIREITOS: confirme autorização e sequência das imagens.')
    train,selection,test=[],[],[]
    used=set()
    metrics=[]
    rngs={name:np.random.default_rng(seed) for name,seed in
          [('treino',134),('selecao',135),('teste',136)]}
    count=op['grade'][0]*op['grade'][1]
    for j,name in enumerate(op['pranchas']):
        _assert(_sheet_digest(name)==op['fingerprints'][j],'ALTERADO: revalide a prancha antes do treino.')
        role=op['papeis'][j]
        rng=rngs[role]
        manual=set(op['proteger'][j])
        m=dict(papel=role,treino=0,selecao=0,teste=0,descartados=0,sobrepostos=0,protegidos=0)
        metrics.append(m)
        buf=[]
        for i,a in enumerate(_drawing_sequence([name],op['grade'],op['margem'])):
            if cancel():raise InterruptedError()
            progress(.76*(j+(i+1)/count)/len(op['pranchas']),f'Prancha {j+1}, desenho {i+1}/{count}')
            a=np.ascontiguousarray(_small(a,288))
            buf=(buf+[(a,hashlib.sha256(a.data).digest())])[-3:]
            if len(buf)<3:continue
            if i in manual or i-1 in manual:
                m['protegidos']+=1
                continue
            (a,truth,b),ids=zip(*buf)
            if len(set(ids))!=3:
                m['descartados']+=1
                continue
            if role=='treino' and rng.random()<.5:a,b=b,a
            data,_=motion(a,b)
            if data is None:
                m['descartados']+=1
                continue
            block=_sample(data,truth,.5,rng,role!='treino')
            if role=='treino':
                used.update(ids)
                train.append(block)
                m['treino']+=1
            elif role=='selecao':
                selection.append((j,ids,block,None))
            else:
                test.append((j,ids,block,(a,b,truth,.5)))
    selection,test=_independent(used,selection,test,metrics)
    for j,m in enumerate(metrics):
        _assert(m[m['papel']]>0,
                f'AMOSTRAS: prancha {j+1} sem trios independentes e interpoláveis. Revise ordem, ângulos e cortes.')
    return _save_candidate(op,train,selection,test,metrics,previous,progress,cancel)


def _save_candidate(op,train,selection,test,materiais,previous,progress,cancel):
    _assert(len(train)>=8 and len(test)>=2,'AMOSTRAS: forneça mais quadros distintos.')
    val=np.concatenate([row[1] for row in test])
    choose=np.concatenate([row[1] for row in selection]) if selection else None
    progress(.77,'Ajustando a rede')
    ws,best_epoch=_fit(np.concatenate(train),op['epocas'],progress,cancel,choose)
    score=evaluate(ws,val)
    ident=f.uid()
    meta=dict(modelo=ident,nome=op['nome'],versao=VERSION,epocas=op['epocas'],fps=op.get('fps'),
              origem='pranchas' if 'pranchas' in op else 'videos',
              parametros=sum(w.size for w in ws),amostras=len(train)*512,clipes=materiais,
              epoca_escolhida=best_epoch,selecao_independente=choose is not None,
              validacao=score,limites=LIMITS)
    meta['metrica']='Erro absoluto por canal em pixels reservados antes do filtro de oclusões, de 0 a 255. Menor é melhor.'
    if previous:
        meta['comparacao']=dict(modelo=op['comparar_com'],validacao=evaluate(previous.ws,val))
    candidate=Rede.from_weights(ws)
    tests=[]
    for j,_,probe in test:
        if probe is None:continue
        if cancel():raise InterruptedError()
        a,b,c,t=probe
        data,_=motion(a,b)
        if data is not None:tests.append(_measure(candidate,a,b,c,t,data,previous))
    meta['quadros_ocultos']=_statistics(tests)
    baseline=min(score[k] for k in ('mae_fluxo','mae_dissolucao','mae_repetir'))
    if previous:baseline=min(baseline,meta['comparacao']['validacao']['mae_rede'])
    ok=(score['mae_rede']<baseline and len(tests)>=2 and
        meta['quadros_ocultos']['mae_rede']<meta['quadros_ocultos']['mae_repetir'] and
        (not previous or meta['quadros_ocultos']['mae_rede']<meta['quadros_ocultos']['mae_anterior']))
    meta['recomendacao']='revisar_previa' if ok else ('manter_anterior' if previous else 'experimental')
    if not ok:
        meta['aviso']='Ganho não confirmado contra todas as referências. Confira contornos, pausas e oclusões.'
    if cancel():raise InterruptedError()
    doc=dict(**meta,pesos=[w.tolist() for w in ws])
    _weights(doc)
    tarefas.gravar(f.registro(ident,'entremeios'),doc)
    return meta


class Rede:
    def __init__(self,modelo):
        self.ws=_weights(_read(modelo))

    @classmethod
    def from_weights(cls,weights):
        net=cls.__new__(cls)
        net.ws=weights
        return net

    def quadro(self,a,b,data,t,perfil='classico'):
        if t<=0:return a
        if t>=1:return b
        _assert(perfil in ('classico','traco'),'PERFIL: escolha classico ou traco.')
        if perfil=='classico':
            return self._pass(a,b,data,t,False)
        # Reverse the very same displacement fields. A tie between two
        # visibility estimates must not always choose the later drawing.
        A,B,g,ab,ba,qa,qb=data
        forward=self._pass(a,b,data,t,True)
        backward=self._pass(b,a,(B,A,g,ba,ab,qb,qa),1-t,True)
        both=cv.addWeighted(forward,.5,backward,.5,0)
        # Bound any local ink correction, particularly where the two
        # predictions disagree. Never sharpen the source endpoints.
        lap=cv.subtract(both,cv.GaussianBlur(both,(3,3),.82),dtype=cv.CV_32F)
        contrast=cv.absdiff(both,cv.blur(both,(3,3))).max(axis=2).astype('f')
        uncertainty=cv.absdiff(forward,backward).max(axis=2).astype('f')
        gain=.86*4*t*(1-t)*np.clip(contrast/10,0,1)*(1-np.clip((uncertainty-8)/48,0,.9))
        out=both+np.clip(lap*gain[...,None],-18,18)
        return np.clip(np.rint(out),0,255).astype('uint8')

    def _pass(self,a,b,data,t,symmetric):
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
        # Smooth changes in illumination should interpolate through a flash.
        # At an occlusion, trust the endpoint that can be tracked backwards.
        risk=cv.blur(cv.absdiff(aa,bb).max(axis=2).astype('f'),(7,7))
        qa=_warp(data[5],data[2]+left)
        qb=_warp(data[6],data[2]+right)
        if abs(float(data[0].mean()-data[1].mean()))>8:
            la,lb=(_contrast(cv.cvtColor(v,cv.COLOR_BGR2GRAY)) for v in (aa,bb))
            mismatch=cv.blur(cv.absdiff(la,lb).astype('f'),(7,7))
            support=cv.resize(np.minimum(qa,qb),(w,h))
            risk*=1-np.clip((support-.22)*2,0,1)*np.clip((24-mismatch)/18,0,1)
        risk=np.clip((risk-13)/32,0,1)[...,None]
        vote=cv.GaussianBlur(qa-qb,(7,7),1.6)
        # Hysteresis around equal scores avoids unstable speckles at half-time.
        vote=np.sign(vote)*np.maximum(0,np.abs(vote)-.12)
        preference=cv.resize(vote,(w,h))-(2*t-1)
        if symmetric:
            risk*=np.clip(3*np.abs(preference),0,1)[...,None]
        use_a=preference>0
        preferred=np.where(use_a[...,None],aa,bb)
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


def _measure(net,a,b,truth,t,data,other=None,*,perfil='classico',ink=None):
    def mae(im):return round(float(cv.absdiff(im,truth).mean()),4)
    pred=net.quadro(a,b,data,t,perfil)
    if ink is not None:
        import qualidade_entremeios as quality
        ink.update(quality.avaliar(*(cv.cvtColor(x,cv.COLOR_BGR2RGB) for x in (pred,truth,a,b)),t=t))
    metrics=dict(mae_rede=mae(pred),mae_repetir=mae(a),
                 mae_dissolucao=mae(cv.addWeighted(a,1-t,b,t,0)))
    if other:metrics['mae_anterior']=mae(other.quadro(a,b,data,t))
    return metrics


def _statistics(samples):
    if not samples:return dict(quantidade=0,melhores_que_repetir=0)
    summary={key:round(sum(row[key] for row in samples)/len(samples),4) for key in samples[0]}
    return dict(quantidade=len(samples),melhores_que_repetir=sum(
        x['mae_rede']<x['mae_repetir'] for x in samples),**summary)


def _drawing_sequence(imagens,grade,margem):
    cols,rows=grade
    _assert(1<=cols<=16 and 1<=rows<=16 and 0<=margem<=64 and
            (len(imagens)==1 or cols*rows==1) and 2<=cols*rows*len(imagens)<=64,
            'GRADE: 2 a 64 desenhos individuais ou uma prancha com até 64 células, margem de 0 a 64 px.')
    size=None
    for name in imagens:
        # A mosaic can span several UHD frames. Decode with the atlas limits and
        # convert individual cells only. Keep the stricter single-frame path.
        atlas_mode=cols*rows>1
        if atlas_mode:
            import atlas
            sheet=atlas._source(f.recurso(name,f.FOTOS))
            _assert(sheet[:,:,3].min()==255,'ALFA: componha a prancha sobre um fundo opaco.')
        else:
            sheet=_art(name)
        h,w=sheet.shape[:2]
        ch,cw=h//rows-2*margem,w//cols-2*margem
        _assert(min(cw,ch)>=48,'GRADE: célula útil menor que 48 px.')
        _assert(size is None or size==(cw,ch),'IMAGEM: desenhos com tamanhos diferentes.')
        size=cw,ch
        for i in range(rows*cols):
            y,x=divmod(i,cols)
            y=round(y*h/rows)+margem
            x=round(x*w/cols)+margem
            tile=_small(sheet[y:y+ch,x:x+cw],512)
            yield cv.cvtColor(tile,cv.COLOR_RGBA2BGR) if atlas_mode else np.ascontiguousarray(tile)


def diagnosticar_entremeios(imagens:list[f.Arquivo],modelo:f.Id|None=None,grade:tuple[int,int]=(1,1),
                            margem:int=0,proteger:list[int]|None=None,
                            perfil:Literal['classico','traco']='classico')->dict:
    """Analise 2–64 desenhos opacos ou uma prancha [colunas, linhas], na ordem de leitura.
    proteger=[4] exclui o par 4→5 e os trios que o cruzam. Com um modelo, oculta o desenho
    central de cada trio e compara a previsão com repetição e dissolução. traco usa inferência
    nos dois sentidos. F1 de contornos maior é melhor. Confira alertas antes de interpolar.
    Sem treino ou gravação."""
    count=len(imagens)*grade[0]*grade[1]
    _assert(len(proteger or [])<=63 and all(1<=i<count for i in proteger or []),
            'PROTECAO: numere os pares de 1 até a quantidade de desenhos menos 1.')
    protected=set(proteger or [])
    net=Rede(modelo) if modelo else None
    previous=[]
    pairs=[]
    scores=[]
    references=[]
    reasons=dict(pausa=0,protegido=0,corte=0,oclusao=0,fluxo=0)
    for i,img in enumerate(_drawing_sequence(imagens,grade,margem)):
        if previous:
            brief=dict(par=i)
            if i in protected:reason='protegido'
            else:_,reason=motion(previous[-1],img,brief)
            reasons[reason]+=1
            pairs.append(dict(**brief,estado=reason))
        if net and len(previous)==2:
            # The withheld drawing is excluded from flow decisions, including
            # the choice to skip a pair. Only explicit boundaries can veto it.
            a,truth=previous
            test=dict(desenho=i)
            if i-1 in protected or i in protected:
                state='protegido'
            else:
                data,state=motion(a,img)
                if data is not None:
                    ink={}
                    score=_measure(net,a,img,truth,.5,data,perfil=perfil,ink=ink)
                    test['traco']=ink
                    scores.append(score)
                    test.update(score)
            references.append(dict(**test,estado=state))
        previous=(previous+[img])[-2:]
    lines=[row['traco'] for row in references if 'traco' in row]
    summary={}
    if lines:
        for who in ('rede','repetir','dissolucao'):
            summary[who]={k:round(sum(row[who][k] for row in lines)/len(lines),5)
                          for k in ('f1_contornos','linhas_fantasmas','contornos_ausentes','erro_nitidez')}
    return dict(desenhos=count,modelo=modelo,perfil=perfil,pares=pairs,contagem=reasons,
                qualidade_traco=summary,
                avaliacao=_statistics(scores),trios=references,
                escala='Lado maior de até 512 px, erro absoluto por canal de 0 a 255. Menor é melhor.',
                uso='Proteja cortes e impactos. Para oclusão envie outra pose. Fluxo indica suporte para teste. '
                    'Para medir generalização, avalie em pranchas ausentes do treino e confira a prévia.')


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
