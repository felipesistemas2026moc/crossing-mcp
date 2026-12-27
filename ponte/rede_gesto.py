"""Temporal CPU network for COCO18. Deterministic training, no executable checkpoints."""
from hashlib import sha256
import json
import os
from pathlib import Path
from typing import Annotated
import numpy as np
from pydantic import Field, TypeAdapter, StrictBool
import coreografia
import filme as f

Modelo=Annotated[str,Field(pattern='^(base|[0-9a-f]{16})$')]
LARGURA=48
VERSAO=1
ARQUIVO=Path(__file__).with_name('trajetoria_base.json')
LIMITE='Só estima posições intermediárias. Não redesenha imagens, não infere identidade ou partes permanentemente ocultas.'


def _atributos(p):
    # Express each axis in its own frame of motion. Translation and uniform scale cancel.
    a,b,c,d=p.transpose(1,0,2)
    v=(c-b)*.5
    antes=b-a
    depois=d-c
    mag=np.sqrt(np.sum(antes**2+v**2+depois**2,axis=1)/3).clip(1e-5)
    raw=np.stack([antes,v,depois],axis=2)/mag[:,None,None]
    x=np.concatenate([raw,abs(raw[:,::-1,:])],axis=2).reshape(-1,6)
    return x,mag,(b+c)/2


def _camada(x,w,b):
    return np.column_stack([np.tanh(x@w+b),x[:,:3]])


def _lote(seq,w,h,cortes=()):
    # Block windows at cuts, empty tracks and gross jumps. Each output is a single 2D landmark.
    if len(seq)<7:return np.empty((0,5,2))
    z=seq[:,:,:14].astype(float).copy()
    z[...,:2]*=[w/h,1.]
    ids=np.arange(len(z)-6)[:,None]+np.array([0,2,3,4,6])
    cuts=np.zeros(len(z),int)
    cuts[list(cortes)]=1
    ids=ids[np.diff(np.cumsum(cuts)[ids[:,[0,4]]],axis=1)[:,0]==0]
    z=z[ids].transpose(0,2,3,1,4).reshape(-1,5,3)
    delta=np.linalg.norm(np.diff(z[:,:,:2],axis=1),axis=2).max(axis=1)
    return z[(z[:,:,2].min(axis=1)>.18)&(delta>.0006)&(delta<.23),:,:2]


def _pred(model,p):
    x,mag,base=_atributos(p)
    v=_camada(x,*model[:2])@model[2]
    return base+v.reshape(-1,2).clip(-.48,.48)*mag[:,None]


def _ajustar(samples):
    # Extreme learning machine. Learn the regularized output on fixed nonlinear random features.
    rng=np.random.default_rng(192734)
    w=rng.normal(0,.65,(6,LARGURA))
    b=rng.uniform(-1.,1.,LARGURA)
    x,mag,base=_atributos(samples[:,[0,1,3,4]])
    y=((samples[:,2]-base)/mag[:,None]).clip(-.65,.65).reshape(-1,1)
    x=np.vstack((x,x*[-1,-1,-1,1,1,1]))
    y=np.vstack((y,-y))
    h=_camada(x,w,b)
    gram=h.T@h
    v=np.linalg.solve(gram+np.eye(len(gram))*len(h)*.00042,h.T@y)
    return w,b,v


def _medir(net,teste):
    a,b,truth,c,d=teste.transpose(1,0,2)
    def erro(z):
        return round(float(np.linalg.norm(z-truth,axis=1).mean()*1000),6)
    # Samples at -3,-1,+1,+3. Cubic Lagrange is an additional, independent baseline.
    return dict(amostras=len(teste),unidade='milésimos da altura da imagem, distância média da junta',
                rede=erro(_pred(net,teste[:,[0,1,3,4]])),linear=erro((b+c)/2),
                cubica=erro((9*(b+c)-(a+d))/16),repetir=erro(b))


def construir(treino,teste,origem):
    if min(len(treino),len(teste))<40:
        raise ValueError('REDE_AMOSTRAS: pelo menos 40 janelas de juntas em movimento por conjunto (7 quadros consecutivos).')
    rng=np.random.default_rng(361)
    if len(treino)>35000:treino=treino[rng.choice(len(treino),35000,replace=False)]
    net=_ajustar(treino)
    m=_medir(net,teste)
    meta=dict(versao=VERSAO,nome='Trajetória 2D',arquitetura='ELM 6-48-1 + atalho linear em 3 entradas',
              parametros=sum(x.size for x in net),ajustados=net[-1].size,amostras=len(treino),validacao=m,
              supera_linear=m['rede']<m['linear'],origem=origem,limites=LIMITE)
    return dict(meta=meta,pesos=[x.tolist() for x in net])


def _raw(d):
    return json.dumps(d,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')


def _gravar(d):
    raw=_raw(d)
    key=sha256(raw).hexdigest()[:16]
    pasta=f.pasta('trajetorias')
    alvo=pasta/(key+'.json')
    if alvo.resolve()!=alvo:raise ValueError('REDE_CAMINHO')
    if not alvo.exists():
        tmp=pasta/(f.uid()+'.part')
        try:
            with tmp.open('xb') as fp:fp.write(raw)
            os.replace(tmp,alvo)
        finally:tmp.unlink(missing_ok=True)
    if alvo.stat().st_size!=len(raw) or alvo.read_bytes()!=raw:raise ValueError('REDE_INTEGRIDADE')
    return dict(modelo=key,**d['meta'])


def ler(modelo):
    key=TypeAdapter(Modelo).validate_python(modelo)
    path=ARQUIVO if key=='base' else f.pasta('trajetorias')/(key+'.json')
    if path.resolve()!=path or not path.is_file() or path.stat().st_size>65536:
        raise ValueError('REDE_AUSENTE: modelo de trajetória indisponível nesta conexão.')
    data=path.read_bytes()
    if key!='base' and sha256(data).hexdigest()[:16]!=key:raise ValueError('REDE_INTEGRIDADE')
    obj=json.loads(data)
    net=tuple(np.asarray(m,float) for m in obj['pesos'])
    if (obj['meta']['versao']!=VERSAO or [a.shape for a in net]!=[(6,48),(48,),(51,1)]
            or not all(np.isfinite(a).all() for a in net)):
        raise ValueError('REDE_FORMATO')
    return net,obj['meta']


class Fonte(f.Dados):
    guia:f.Arquivo
    cortes:list[Annotated[int,Field(gt=0,strict=True)]]=Field(default_factory=list,max_length=128,
        description='Inícios de tomadas em quadros a partir de zero, omita o zero inicial.')


def treinar_trajetoria(treino:Annotated[list[Fonte],Field(min_length=1,max_length=12)],
                       teste:Annotated[list[Fonte],Field(min_length=1,max_length=6)],
                       autorizado:StrictBool=False)->dict:
    """Ajuste um modelo CPU privado só com guias COCO18 autorizadas. Separe por vídeo de origem e declare os cortes.
    Retorna erros de junta em janelas reservadas. O modelo nunca é adotado automaticamente."""
    if autorizado is not True:raise ValueError('REDE_AUTORIZACAO: confirme o direito de treino e avaliação.')
    vistos=set()
    total=0
    def lote(grupo):
        nonlocal total
        out=[]
        for item in grupo:
            g=Fonte.model_validate(item)
            w,h,fps,seq=coreografia.ler(g.guia)
            total+=len(seq)
            if total>7200:raise ValueError('REDE_DURACAO: divida o treino em lotes de até 7200 quadros.')
            if sorted(set(g.cortes))!=g.cortes or any(i>=len(seq) for i in g.cortes):raise ValueError('REDE_CORTES')
            sample=_lote(seq,w,h,g.cortes)
            if len(sample)<1:raise ValueError('REDE_AMOSTRAS: guia sem janelas úteis.')
            key=sha256(seq.tobytes()).digest()
            if key in vistos:raise ValueError('REDE_REPETIDA: separe vídeos de origem e use cada guia uma vez.')
            vistos.add(key)
            out.append(sample)
        return np.concatenate(out)
    a,b=lote(treino),lote(teste)
    hashes={x.tobytes() for x in a}
    clean=np.array([x for x in b if x.tobytes() not in hashes])
    d=construir(a,clean,dict(guias_treino=len(treino),guias_teste=len(teste),duplicatas_excluidas=len(b)-len(clean)))
    d['meta']['base_mesmo_teste']=_medir(ler('base')[0],clean)['rede']
    return _gravar(d)


def ampliar(seq,w,h,net):
    """Insert one pose between each pair, leaving all measured keys and the final exposure intact."""
    if len(seq)<4:raise ValueError('REDE_CURTA: forneça pelo menos quatro poses por plano.')
    out=np.repeat(seq,2,axis=0)
    out[1:-1:2]=coreografia.interpolar(seq[:-1],seq[1:],.5)
    context=np.stack([seq[i:i+len(seq)-3] for i in range(4)],axis=3)
    active=context[...,2].min(axis=-1)>.14
    q=context[active][...,:2]*[w/h,1.]
    if not len(q):raise ValueError('REDE_COBERTURA: sem juntas observadas em quatro poses seguidas.')
    pred=_pred(net,q)/[w/h,1.]
    out[3:-3:2,...,:2][active]=np.clip(pred,0,1)
    return out,int(len(q))
