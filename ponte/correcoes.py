"""Retrieve reviewed corrective drawings by action, cast and location.

A correction is private supervision. Its atlas contains ALL original drawings.
The portable shot specification only lists the keys used in this edit.
"""
import json
import re
import math
import hashlib
import filme as f
import atlas
import gestos_anime as ga
from montagem_anime import acompanhar_corrida

FPS=24


def buscar(extra,acao,ator,oponente='',cenario=''):
    required={'correcao:'+acao,'ator:'+ator}
    out=[]
    for row in extra:
        if not required<=set(row['etiquetas']):
            continue
        key=row['atlas']
        if not re.fullmatch('[0-9a-f]{16}',key):
            continue
        path=f.HOME/'direcao'/'correcoes'/(key+'.json')
        if not path.is_file():
            continue
        if path.resolve()!=path or path.stat().st_size>131072:
            raise ValueError('CORRECAO: ficha inválida.')
        doc=json.loads(path.read_bytes())
        if doc.get('validado') is not True:
            continue
        if (doc.get('ator')!=ator or doc.get('acao')!=acao or
            doc.get('oponente','') not in ('',oponente) or doc.get('cenario','') not in ('',cenario)):
            continue
        rec=atlas.consultar_atlas(atlas=key)
        if (rec['sha256']!=doc['sha256'] or key!=doc['atlas'] or
            doc['original']!=rec['original_sha256'] or
            hashlib.sha256(f.recurso(rec['imagem'],f.FOTOS).read_bytes()).hexdigest()!=doc['original'] or
            len(doc['celulas'])!=math.prod(rec['grade'])):
            raise ValueError('CORRECAO: a prancha diverge da revisão.')
        out.append((doc,rec))
    if len(out)>1:
        raise ValueError('CORRECAO: selecione uma única revisão ativa por ação e elenco.')
    return out[0] if out else None


def registro(item,acao):
    doc,rec=item
    return dict(atlas=rec['atlas'],acao=acao,celulas=doc['trechos'][acao]['ids'],
                origem=doc['antes'],objetivo=doc['objetivo'])


def _tempo(item,acao,n):
    doc,rec=item
    part=doc['trechos'][acao]
    ids,w=part['ids'],part['pesos']
    if (len(ids)!=len(w) or len(ids)<2 or
        not all(type(i) is int and 1<=i<=rec['celulas'] for i in ids)
        or not all(type(i) is int and 0<i<=100 for i in w)):
        raise ValueError('CORRECAO: confira sequência e exposições.')
    return list(ga.exposicao([(acao,ids,w)],n))


def plano(item,acao,n,seed,nome):
    """One cut per take. Do not interpolate through a cut."""
    _,rec=item
    if rec['categoria']!='plano':
        raise ValueError('CORRECAO: esperado um desenho opaco.')
    poses=[dict(segundo=k/FPS,altura=1,celula=i,curva='segurar') for k,i in _tempo(item,acao,n)]
    layer=dict(nome=nome,imagem=rec['fonte'],sha256=rec['sha256'],grade=rec['grade'],papel='plano',poses=poses)
    sign=-1 if acao in ('esquiva','defesa') else 1
    camera=[dict(segundo=k/FPS,centro=[.5+sign*dx,.5],zoom=z,continuidade=True)
            for k,dx,z in [(0,-.019,1.06),(n-1,.028,1.09)]]
    fx=[]
    if acao in ('avanco','esquiva','lancamento'):
        fx.append(dict(tipo='tracos_rapidos',inicio=.22*n/FPS,fim=n/FPS,intensidade=.49))
    if acao=='contato':
        hit=round(poses[1]['segundo']*FPS)
        fx.append(dict(tipo='fagulhas',inicio=hit/FPS,fim=n/FPS,origem=[.51,.45],
                       destino=[.77,.22],intensidade=.75,quantidade=52))
    if acao=='passo':
        fx.append(dict(tipo='passo_agua',inicio=poses[1]['segundo'],fim=n/FPS,origem=[.52,.77],raio=.29))
    if acao=='clone':
        fx.append(dict(tipo='luz_indireta',inicio=0,fim=n/FPS,origem=[.53,.58],cor='#40CEFF',intensidade=.55))
        fx.append(dict(tipo='fagulhas',inicio=poses[1]['segundo'],fim=n/FPS,origem=[.52,.57],
                       destino=[.41,.19],cor='#9AE5FF',intensidade=.38,quantidade=38))
    if acao=='defesa':
        fx.append(dict(tipo='luz_indireta',inicio=poses[1]['segundo'],fim=n/FPS,
                       origem=[.88,.4],cor='#A0E6FF',intensidade=.97))
    return dict(tipo='anime',duracao=n/FPS,camera=camera,camadas=[layer],efeitos=fx,semente=seed)


def corrida(item,n,seed,nome,row,tags,start):
    from sequencia_anime import _cam,_pose,_stage,_fx
    _,rec=item
    if rec['categoria']!='ator':
        raise ValueError('CORRECAO: esperado um corredor transparente.')
    poses=[]
    cam=[]
    keys=_tempo(item,'arrancada',n)
    for k,i in keys:
        u=k/(n-1)
        y=.53+.013*math.sin(4*math.pi*u)
        poses.append(_pose(k,i,(.54,.43),(.5,y),1.01,curva='linear'))
        cam.append(_cam(k,.5,.50,1.33))
    if keys[-1][0]<n-1:
        poses.append(dict(poses[-1],segundo=(n-1)/FPS))
        cam.append(_cam(n-1,.5,.50,1.33))
    acompanhar_corrida(poses,cam,1)
    layer=dict(nome=nome,papel='ator',imagem=rec['fonte'],sha256=rec['sha256'],grade=rec['grade'],poses=poses)
    return _stage(row,tags,n,start,seed,[layer],cam,[_fx('tracos_rapidos',0,n,.1,intensidade=.65)])


def confronto(data,item,hero,other,lead,seed):
    if lead>7:
        return
    spans=[round(lead*FPS*p) for p in (0,.23,.43,.67,1)]
    cuts=['avanco','esquiva','contato','venda']
    data.update(planos=[],direcao=[],eventos=[],avisos=[],resumo=' → '.join(cuts))
    for j,acao in enumerate(cuts):
        who=other if j==1 else hero
        a=spans[j]
        n=spans[j+1]-a
        pl=plano(item,acao,n,(seed+a)%(2**31),who)
        hit=round(pl['camadas'][0]['poses'][1]['segundo']*FPS) if j==2 else None
        data['planos'].append(pl)
        data['direcao'].append(dict(acao=acao,ator=who,close=j!=2,inicio=a/FPS,
            fase=acao,enquadramento=['perfil','contraplano','contato','detalhe dos olhos'][j],
            quadro_impacto=hit,correcao=registro(item,acao)))
        data['eventos'].append(dict(tipo='impacto' if j==2 else 'ar',segundo=(a+(hit or 0))/FPS,x=.5))
