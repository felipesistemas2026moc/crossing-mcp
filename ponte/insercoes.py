"""Reviewed, opaque expression strips. Private ingestion is explicit and lossless."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from PIL import Image

import atlas
import filme as f
import tarefas
from roteiro2d import Plano


def registrar(ator, tipo, imagens, origem, licenca):
    """Operator only. Ordered faces: neutral, focus, anger, pain, surprise, outcry.
    Eyes: neutral, technique, surprise, narrowed, profile. No auto-approval by filename.
    """
    n = {'expressao':6,'olho':5}.get(tipo)
    if not n or len(imagens)!=n or not ator.strip() or len(ator)>50 or not origem or not licenca:
        raise ValueError('INSERTO: confira as vistas revisadas e a procedência.')
    paths = [f.recurso(key, f.FOTOS) for key in imagens]
    digests = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    if len(set(digests))!=n:
        raise ValueError('INSERTO: faltam desenhos distintos.')
    key=hashlib.sha256(json.dumps([ator,tipo,digests]).encode()).hexdigest()[:16]
    meta=f.registro(key,'atlas')
    if meta.exists():
        item=atlas.consultar_atlas(atlas=key)
        if item.get('fontes_sha256')!=digests:
            raise ValueError('INSERTO: conflito de atlas.')
        return item
    strip=None
    for i,path in enumerate(paths):
        with Image.open(path) as im:
            w,h=im.size
            if not 128<=w<=1600 or w!=h or (strip and h!=strip.height):
                raise ValueError('INSERTO: tamanhos diferentes ou não quadrados.')
            if strip is None:
                strip=Image.new('RGB',(w*n,h))
            if im.convert('RGBA').getchannel('A').getextrema()!=(255,255):
                raise ValueError('INSERTO: a vista precisa ser opaca.')
            strip.paste(im.convert('RGB'),(i*w,0))
    dest=f.pasta('gerados')/('atlas-'+key+'.png')
    with dest.open('xb') as out:
        strip.save(out,format='PNG')
    try:
        item=dict(atlas=key, nome=ator+' • ' + tipo, categoria='plano', grade=[n,1],
                  fundo='inteiro', margem=0, escala=1, motor='original', origem=origem, licenca=licenca,
                  etiquetas=['ator:'+ator,'inserto:'+tipo], distintas=n,celulas=n,
                  imagem=imagens[0],original_sha256=digests[0],fontes=imagens,fontes_sha256=digests,
                  fonte=dest.relative_to(f.HOME).as_posix(),sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
        tarefas.gravar(meta,item)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return item


def buscar(itens, nome, tipo):
    n=6 if tipo=='expressao' else 5
    for row in itens:
        tags={t.casefold() for t in row['etiquetas']}
        if (row['categoria']=='plano' and {'ator:'+nome.casefold(),'inserto:'+tipo}<=tags
                and list(row['grade'])==[n,1] and row['distintas']==n):
            return row


def plano(row, nome, fase, lado, start, frames, aspect, ganho, seed, leitura=''):
    # Use the reviewed keys. Only the renderer can insert a guarded short bridge.
    src=atlas.consultar_atlas(atlas=row['atlas'])
    olhos=src['grade'][0]==5
    ids=([4,1,3] if fase=='reacao' else [1,4,2] if fase=='ativacao' else [3,1,4]) if olhos else (
         [5,2,3] if fase=='reacao' else [1,2,3,6] if fase=='ataque' else [1,2,3])
    times=[0,.28,.61,.84] if len(ids)==4 else [0,.34,.67]
    marks=[round((frames-1)*t) for t in times]
    if not olhos and frames<20:
        # Even on short schedules, avoid packing an entire strip into a glance.
        ids=[5,2] if fase=='reacao' else [1,2]
        marks=[0,frames//2]
    sign=1-2*lado
    lens=1.10+ganho*.18 if aspect>=1 else 1.05
    # Full-frame palette, high-angle crop compensation for the native top-biased fit.
    vert=min(.50+(.15 if olhos else .047)*max(0,aspect-1),1-.506/lens)
    cam=[dict(segundo=i/24,centro=(.5+sign*du,vert),zoom=lens,giro=sign*roll,continuidade=True)
         for i,du,roll in [(0,-.017,-.6),(frames,.019,.4)]]
    acting=None
    if not olhos and leitura in ('decisao','resposta'):
        # Do not move the face while the drawing changes. A short ease to rest
        # and a resumed drift share one screen direction and one focal length.
        lens=1.072+ganho*.044
        vert=min(.5+.048*max(0,aspect-1),1-.506/lens)
        if leitura=='decisao':
            swap=frames-24
            ids,marks=[1,2],[0,swap]
            path=[(0,-.027),(swap-4,.003),(swap+4,.003),(frames-1,.026)]
            acting=dict(mudanca=swap,pausa_camera=[swap-4,swap+4],
                        exposicoes=[swap,frames-swap],intencao='neutro → foco')
        else:
            ids,marks=[5],[0]
            path=[(0,-.02),(frames-1,.018)]
            acting=dict(exposicoes=[frames],intencao='surpresa durante a carga')
        cam=[dict(segundo=i/24,centro=(.5+sign*x,vert),zoom=lens,giro=0.,
                  continuidade=False) for i,x in path]
    poses=[dict(segundo=q/24,altura=1.,celula=k,curva='segurar',
                acao=fase+str(j)) for j,(k,q) in enumerate(zip(ids,marks))]
    if acting and len(poses)==1:
        poses[0]['acao']='reacao_sustentada'
    a=dict(tipo='anime',duracao=frames/24,camadas=[dict(nome=nome,papel='plano',poses=poses,
           imagem=src['fonte'],grade=src['grade'],sha256=src['sha256'])],camera=cam,
           ambiente_anime=dict(fase=start/24,luz=.28),semente=seed,exigencias=['plano'])
    info=dict(acao=fase,ator=nome,resposta='',close=True,inserto=True,efeito='',inicio=start/24,
              enquadramento='detalhe dos olhos' if olhos else 'expressão',quadro_impacto=None)
    if acting:
        info['interpretacao']=acting
    return Plano.model_validate(a).model_dump(mode='json',exclude_unset=True),info,[]
