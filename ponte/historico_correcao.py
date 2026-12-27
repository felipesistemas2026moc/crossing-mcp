"""Operator-only private index of rendered corrections on the source frame clock.

Run with the same TRAVESSIA_MCP_HOME as the selected Crossing library.
The original MP4s and original sheets stay intact. No duplicate frame dumps.
"""
import json
import hashlib
from pathlib import Path
import sys
import re
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here/'.deps'),str(here),str(here.parent)]
import atlas
import curadoria
import filme as f
import tarefas


def require(ok):
    if not ok:
        raise ValueError('CORRECAO: confira os originais, as revisões e a linha do tempo.')


def tarefa(key):
    require(re.fullmatch('[0-9a-f]{16}',key))
    j=tarefas.consultar(key)
    require(j['estado']=='concluida' and j['tipo']=='autonomo')
    r=j['resultado']
    require(r['motor']=='anime' and r['quadros']>0 and r['fps']==24)
    with f.recurso(r['fonte'],f.VIDEOS).open('rb') as stream:
        require(hashlib.file_digest(stream,'sha256').hexdigest()==r['sha256'])
    return r


def linha(r):
    timeline=[]
    for p in r['planos']:
        require(abs(p['inicio']*24-len(timeline))<.001)
        actors=p['desenhos']
        frames=[{} for _ in range(p['quadros'])]
        for who,seq in actors.items():
            for e in seq['exposicoes']:
                a=e['inicio']
                b=a+e['quadros']
                require(0<=a<b<=len(frames))
                for i in range(a,b):
                    require(who not in frames[i])
                    frames[i][who]=e['celula']
        for fr in frames:
            timeline.append(dict(plano=p['plano'],acao=p['acao'],poses=fr,
                                 atlas=p.get('correcao',{}).get('atlas')))
    require(len(timeline)==r['quadros'])
    return timeline


def vincular(antes,depois):
    old,new=map(tarefa,[antes,depois])
    require(old['quadros']==new['quadros'] and old['elenco']==new['elenco'] and
            old['sha256']!=new['sha256'] and old['cenario']==new['cenario'])
    rows=[]
    uses={}
    for i,(a,b) in enumerate(zip(linha(old),linha(new))):
        rows.append(dict(quadro=i,antes=a,depois=b))
        if b['atlas']:
            uses.setdefault(b['atlas'],set()).update(b['poses'].values())
    require(uses)
    reviews=[]
    for key,selected in uses.items():
        require(re.fullmatch('[0-9a-f]{16}',key))
        rec=atlas.consultar_atlas(atlas=key)
        doc=curadoria.read(f.HOME/'direcao'/'correcoes'/(key+'.json'))
        require(doc['antes']==antes and doc['atlas']==key and doc['sha256']==rec['sha256']
                and doc['original']==rec['original_sha256'] and len(doc['celulas'])==rec['celulas'])
        require(selected<=set(range(1,rec['celulas']+1)))
        review={k:rec[k] for k in ['imagem','grade','fundo','margem','nome','categoria','etiquetas','origem','licenca']}
        review.update(sha256=doc['original'],atlas=key,autor=doc['autor'],estado='referencia',
                      parecer=doc['problema']+' '+doc['objetivo'],antes=antes,depois=depois,
                      anotacoes=[dict(celula=j,acao=s,usada=j in selected) for j,s in enumerate(doc['celulas'],1)],
                      aprovacao_usuario=doc.get('aprovacao_usuario','pendente'))
        reviews.append(review)
    out=f.pasta('direcao')/'comparacoes'
    out.mkdir(mode=0o700,exist_ok=True)
    require(out.resolve()==out)
    data=dict(versao=1,fps=24,antes=antes,depois=depois,sha_antes=old['sha256'],sha_depois=new['sha256'],
              revisoes=list(uses),quadros=rows)
    tarefas.gravar(out/(depois+'.json'),data)
    catalog=curadoria.index()
    # Do not overwrite a later human decision by replaying the command.
    curadoria.publicar([x for x in reviews if x['imagem'] not in catalog])
    return dict(quadros=len(rows),pranchas=len(reviews),celulas_usadas=sum(map(len,uses.values())))


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('antes')
    cli.add_argument('depois')
    args=cli.parse_args()
    print(json.dumps(vincular(args.antes,args.depois)))
