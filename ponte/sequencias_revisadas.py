"""Operator-reviewed private animation sheets, resolved against a native plan.

A sheet can replace the art and shot breakdown. Only the library operator
can install a recipe. No prompt can supply a path, a sheet or a review flag.
"""
from collections import Counter
import json
import re
import unicodedata

import atlas
from exemplo_direcao import _lente
from retomada_tomadas import chave

FPS = 24
LIMIT = 4 * 1024**2


def _check(ok):
    if not ok:
        raise ValueError('SEQUENCIA: confira os desenhos, as fontes e o tempo da revisão privada.')


def _key(data, text, seconds, ratio, profile):
    script = ' '.join(unicodedata.normalize('NFC', text).casefold().split())
    return chave(dict(texto=script, quadros=round(seconds*FPS), formato=ratio,
                      perfil=profile, elenco=data['elenco'], cenario=data['cenario']))


def _sheet(identifier):
    _check(re.fullmatch('[0-9a-f]{16}', identifier))
    record = atlas.consultar_atlas(atlas=identifier)
    _check(record['categoria']=='plano' and record['atlas']==identifier)
    return record


def _fingerprint(record):
    return chave({key:record[key] for key in ('atlas','sha256','grade','original_sha256','celulas')})


def compilar(report):
    """Compile locally. Preview and review separately before installing."""
    opts, data = report['opcoes'], report['decupagem']
    source = report['resultado']['sha256']
    _check(re.fullmatch('[a-f0-9]{64}', source) and data['evento_fps']==FPS)
    key = _key(data, opts['prompt'], opts['segundos'], opts['formato'], opts.get('coreografia','livre'))
    shots = []
    total = 0
    for p,d,row in zip(data['planos'],data['direcao'],report['plano'],strict=True):
        n = row['quadros']
        cells = row['celulas']
        _check(3<=n<=168 and abs(p['duracao']*FPS-n)<.001 and len(cells)==len(row['marcas'])==n
               and d['acao']==row['acao'] and d['ator'] in data['elenco'] and len(p['camadas'])==1)
        art, original = _sheet(row['atlas']), _sheet(row['origem'])
        layer = p['camadas'][0]
        _check(layer['papel']=='plano' and art['sha256']==row['sha256']==layer['sha256']
               and layer['grade']==art['grade'] and layer['imagem']==art['fonte']
               and [v['celula'] for v in layer['poses']]==cells)
        methods = []
        base = anchor = None
        indices = []
        for k,(cell,mark) in enumerate(zip(cells,row['marcas'])):
            method = mark['metodo']
            _check(k==mark['quadro'] and type(cell) is int and 1<=cell<=art['celulas']
                   and 1<=mark['base']<=original['celulas'])
            if method=='desenho':
                base,anchor = mark['base'],cell
                indices.append(base)
            else:
                _check(base==mark['base'] and method in ('rife','exposicao','protegido'))
                if method=='protegido':
                    _check(cell==anchor)
                if method=='rife':
                    _check(0<mark['fracao']<1 and 1<=mark['destino']<=original['celulas'])
            methods.append(method)
        _check(indices==row['ids'] and indices)
        _lente(row['lente'], n)
        take = {k:d[k] for k in ('ator','acao','fase','close','enquadramento','quadro_impacto')}
        if d.get('efeito'):
            take['efeito']=d['efeito']
        hit = take['quadro_impacto']
        _check(hit is None or 0<=hit<n)
        shots.append(dict(direcao=take,objetivo=row['objetivo'],lente=row['lente'],efeitos=p['efeitos'],
                          atlas=row['atlas'],arte=_fingerprint(art),original=row['origem'],
                          fonte=_fingerprint(original),celulas=cells,desenhos=indices,metodos=methods))
        total += n
    _check(shots and total==opts['segundos']*FPS and all(0<=e['segundo']*FPS<total for e in data['eventos']))
    body = dict(chave=key,edicao=source,planos=shots,eventos=data['eventos'])
    return dict(versao=1,validado=False,dados=body,sha256=chave(body))


def _camera(keys,n,hit):
    curve = _lente(keys,n)
    # Smooth travelling shots, but keep the exact composition of the hit.
    if hit is not None:
        for t,x,y,z in keys:
            if t==hit:
                curve[t]=[x/100,y/100,z/100]
    ticks = set(round(i*(n-1)/min(n-1,79)) for i in range(min(80,n)))
    if hit is not None:
        ticks.add(hit)
    return [dict(segundo=k/FPS,centro=curve[k][:2],zoom=curve[k][2],continuidade=hit is None)
            for k in sorted(ticks)]


def aplicar(data,home,texto,segundos,formato,perfil,semente):
    folder = home/'direcao'/'sequencias-v1'
    if not folder.exists():
        return data
    key = _key(data,texto,segundos,formato,perfil)
    path = folder/(key+'.json')
    _check(path.resolve()==path)
    if not path.exists():
        return data
    _check(path.is_file() and path.stat().st_size<=LIMIT)
    doc = json.loads(path.read_bytes())
    if doc.get('validado') is not True:
        return data
    body = doc['dados']
    _check(doc['versao']==1 and body['chave']==key and doc['sha256']==chave(body))
    plans, directions, clock = [], [], 0
    for i,row in enumerate(body['planos']):
        rec = _sheet(row['atlas'])
        _check(_fingerprint(rec)==row['arte'] and _fingerprint(_sheet(row['original']))==row['fonte'])
        cells = row['celulas']
        n = len(cells)
        take = row['direcao']
        poses = [dict(segundo=k/FPS,celula=cell,altura=1,curva='segurar') for k,cell in enumerate(cells)]
        layer = dict(nome=take['ator'],imagem=rec['fonte'],sha256=rec['sha256'],grade=rec['grade'],
                     papel='plano',poses=poses)
        plans.append(dict(tipo='anime',duracao=n/FPS,camadas=[layer],efeitos=row['efeitos'],
                          camera=_camera(row['lente'],n,take['quadro_impacto']),semente=(semente+i)%2147483648))
        info = dict(atlas=row['atlas'],origem=body['edicao'],prancha_original=row['original'],
                    acao=take['acao'],objetivo=row['objetivo'],celulas=cells,
                    desenhos=row['desenhos'],contagem=dict(Counter(row['metodos'])))
        lesson = dict(exemplo=take['acao'],referencia_24fps=n,objetivo=row['objetivo'])
        directions.append(dict(take,inicio=clock/FPS,licao=lesson,correcao=info))
        clock += n
    _check(clock==segundos*FPS)
    return dict(data,planos=plans,direcao=directions,eventos=body['eventos'],evento_fps=FPS,
                resumo='Sequência de desenhos revisada. Câmera recalculada por tomada.',
                avisos=['Reutilização de arte privada sob revisão. Confira a fluidez antes da aprovação.'])
