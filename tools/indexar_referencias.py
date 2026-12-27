"""Join a private list of sources, local chapter manifests and per-frame analysis.

Usage: python indexar_referencias.py FILMES CACHE OUTPUT
CACHE contains fontes.json (local source list), optional extra.json (reviewed
studies) and HASH.json from medir_referencias.py. OUTPUT must be a fresh folder.
The index is independent of absolute paths and contains neither images nor audio.
"""
import json
import os
import re
import sys
import hashlib
from pathlib import Path
import numpy as np

def read(p):
    if not p.is_file() or p.resolve()!=p or p.stat().st_size>32*1024**2:
        raise ValueError(p.name)
    return json.loads(p.read_bytes())

def write(p,data):
    with p.open('x',encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False,allow_nan=False,separators=(',',':'))

def segmento(t,arr,hz,sha):
    a,b=t['inicio'],t['fim']
    if not 0<=a<b<=len(arr):raise ValueError('Capítulo fora da mídia')
    delta,light,cut,dx,dy,flow,points=arr[a:b].T.copy()
    # A transition at the start belongs to the previous shot boundary.
    delta[0]=light[0]=cut[0]=dx[0]=dy[0]=flow[0]=points[0]=0
    usable=(cut==0)&(points>=7)
    score=np.where(usable,np.minimum(flow,20),0)
    tam=max(7,round(hz*.8))
    min_len=max(5,round(hz*.38))
    janela=None
    melhor=.35
    limites=[0]+list(map(int,np.flatnonzero(cut)))+[b-a]
    for i,j in zip(limites,limites[1:]):
        largura=min(tam,j-i)
        if largura<min_len:continue
        for ini in range(i,j-largura+1):
            # Drop first transition for every candidate. Penalize frozen spans.
            s=score[ini+1:ini+largura]
            ativos=int((s>=.55).sum())
            if ativos<max(3,len(s)//5):continue
            nota=float(s.mean())*min(1,largura/tam)**.5
            if nota>melhor:
                melhor=nota
                janela=[a+ini,a+ini+largura]
    chaves=[]
    if janela:
        u,v=janela
        for k in np.argsort(-score[u-a:v-a],kind='stable'):
            q=u+int(k)
            if q>u and all(abs(q-r)>=max(2,round(.10*hz)) for r in chaves):
                chaves.append(q)
            if len(chaves)==3:break
        chaves=sorted(set(chaves+[u,v-1]))
    return dict(codigo=sha[:12]+'-'+str(a),quadros=[a,b],
        segundos=[round(a/hz,3),round(b/hz,3)],fase=t['fase'],descricao=t['descricao'],
        atividade=round(float(score.mean()),3),
        mudancas_provaveis=int(cut.sum()),mudancas_fortes_de_luz=int((abs(light)>40).sum()),
        translacao_px=round(float(np.mean(np.hypot(dx[usable],dy[usable]))),3) if usable.any() else None,
        janela=janela,chaves=chaves,estudos=[])

def build(home,cache,out):
    os.umask(0o077)
    out.mkdir(exist_ok=False)
    rows=read(cache/'fontes.json')
    sources={v['id']:v for v in rows}
    if len(rows)!=len(sources) or any(not re.fullmatch('[a-zA-Z0-9_-]{11}',n) for n in sources):
        raise ValueError('IDs ausentes ou duplicados')
    extra=read(cache/'extra.json') if (cache/'extra.json').exists() else []
    extras={}
    for obj in extra:
        key=obj['estudo']
        if not re.fullmatch('[a-f0-9]{16}',key):raise ValueError('Identificador inválido')
        study=read(home/'estudos'/(key+'.json'))
        extras.setdefault(study['video'],[]).append(obj)
    aliases={}
    totals=[]
    for p in sorted((home/'midia').glob('lote-??-anime.json')):
        lote=read(p)
        for v in lote['videos']:
            sha=v['sha256']
            if not re.fullmatch('[a-f0-9]{64}',sha):raise ValueError('Hash inválido')
            f=sources[v['id_origem']]
            if 'video' in f:raise ValueError('Fonte duplicada')
            file=home/v['video']
            if file.resolve()!=file or file.parent!=home/'midia' or file.suffix!='.mp4':
                raise ValueError('Mídia fora da pasta')
            with file.open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest()!=sha:raise ValueError('Mídia alterada')
            data=read(cache/(sha+'.json'))
            arr=np.asarray(data['dados'],float)
            if data['sha']!=sha or arr.shape!=(v['quadros'],7) or not np.isfinite(arr).all():raise ValueError('Medição inválida')
            data['versao']=1
            write(out/('ritmo-'+sha+'.json'),data)
            hz=v['fps']
            caps=[segmento(t,arr,hz,sha) for t in v['capitulos'] if t['usar']]
            f.update(video=v['video'],sha256=sha,bytes=file.stat().st_size,fps=hz,lote=lote['lote'],
                     alternativo=v['titulo'],trechos=caps)
            for e in v['estudos']+extras.pop(v['video'],[]):
                sid=e['estudo']
                if not re.fullmatch('[a-f0-9]{16}',sid) or sid in aliases:raise ValueError('Estudo duplicado ou inválido')
                meta=read(home/'estudos'/(sid+'.json'))
                if meta['video']!=v['video'] or meta['estudo']!=sid:raise ValueError('Associação incorreta')
                if abs(meta['inicio']*hz-e['inicio'])>1:raise ValueError('Tempo incorreto')
                aliases[sid]=' '.join([f['anime'],f['titulo'],f['alternativo'],f['id'],e['codigo'],*f.get('temas',[])])
                intersect=[t for t in caps if t['quadros'][0]<e['fim'] and t['quadros'][1]>e['inicio']]
                if not intersect:raise ValueError('Estudo fora das cenas')
                for t in intersect:
                    t['estudos'].append({'acao':meta['acao'],**{k:e[k] for k in ('codigo','estudo','registro','alerta','inicio','fim') if k in e}})
            totals.append([len(caps),len(arr),sum(bool(t['janela']) for t in caps)])
    if extras:raise ValueError('Estudos sem vídeo correspondente')
    if len(set(t['codigo'] for v in rows for t in v.get('trechos',[])))!=sum(x[0] for x in totals):
        raise ValueError('ID de trecho ambíguo')
    write(out/'fontes-v1.json',dict(versao=1,fontes=rows,apelidos=aliases))
    print('Fontes, vídeos, estudos, [trechos, quadros, janelas]',len(rows),len(totals),len(aliases),np.sum(totals,axis=0))

if __name__=='__main__':
    build(*(Path(s).resolve() for s in sys.argv[1:]))
