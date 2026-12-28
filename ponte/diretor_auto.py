"""Compile a short action brief into editable, library-scoped 2D shots.

The script owns the blocking, never the cast. A production uses the current
library exclusively. Optional numerical priors never read another library.
"""
from __future__ import annotations

import math
import random
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass

import cv2 as cv
import numpy as np
from PIL import Image

import atlas
import curadoria
import filme as f
import repertorio
import selecao_neural as sn
import insercoes
import rede_plano
import montagem_anime as montagem
from roteiro2d import Plano

FPS = 24
_RATIOS = {'16:9': 16/9, '9:16': 9/16, '1:1': 1., 'horizontal': 16/9,
           'vertical': 9/16, 'quadrado': 1.}
_GENERIC = r'\b(?:dois|duas|2|two) (?:personagens|lutador\w*|guerreir\w*|ninjas|combatentes|characters|fighters|warriors)\b'
_FIGHT = r'\b(?:luta\w*|batalha\w*|combat\w*|briga\w*|duel\w*|confront\w*|fight\w*|battle\w*|enfrent\w*|sparring)\b'
_VERSUS = r'\b(?:vs|contra|versus|against|enfrenta|fights|x)\b'


def _norm(text):
    text = unicodedata.normalize('NFKD', text.casefold())
    return ' '.join(re.findall(r'[^\W_]+', ''.join(c for c in text if not unicodedata.combining(c))))


def candidato(texto: str) -> bool:
    """Routing hint only. Full resolution is deferred to the active collection."""
    if any(c in texto for c in ('→', '->', '|')):
        return False
    p = _norm(texto)
    if re.search(r'\b(?:hana|vesper)\b', p):
        return False
    import expansao
    if expansao.pedido(p):
        return True
    import gestos_anime
    if gestos_anime.pedido(p) and re.search(r'\b(?:anime|tecnica|jutsu|poder|chakra|rasengan|chidori|amaterasu|katon|rinnegan|susanoo)\b',p):
        return True
    if re.search(_GENERIC, p):
        return bool(re.search(_FIGHT, p) or re.search(r'\b(?:anime|dupla|poderes|powers)\b', p))
    if re.search(_VERSUS, p) and not re.search(r'\d\s*x\s*\d', p):
        return True
    return bool(re.search(_FIGHT, p) and re.search(r'\b(?:e|and)\b', p))


def _has(text, key):
    return bool(key) and ' ' + key + ' ' in ' ' + text + ' '


def _actor_name(item):
    # Prefer explicit tags. Legacy sheets use "Actor • move" or "Actor — move".
    for tag in item['etiquetas']:
        if tag.casefold().startswith(('ator:', 'actor:', 'personagem:')):
            return tag.split(':', 1)[1].strip()
    return re.split(r'\s*(?:[•|—–:]|\s-\s)\s*', item['nome'], maxsplit=1)[0].strip()


def _catalog(extras=None):
    cast = defaultdict(list)
    names = {}
    page = atlas.consultar_atlas()
    all_items = {i['atlas']:i for i in page['itens']}
    while page.get('proximo') is not None:
        page = atlas.consultar_atlas(inicio=page['proximo'])
        all_items.update((i['atlas'],i) for i in page['itens'])
    for item in sorted(all_items.values(), key=lambda j: j['atlas']):
        if {'nao revisado', 'unreviewed', 'refazer', 'duplicado'} & {_norm(t) for t in item['etiquetas']}:
            continue
        if item['categoria']=='ator' and any(t.casefold().startswith('multiangulo:') for t in item['etiquetas']):
            # A waist-up view has no ground contact. Never mistake it for a
            # full-body action sheet, even if it carries the same attack tag.
            if extras is not None:extras.append(item)
            continue
        if item['categoria'] in ('efeito','plano') and extras is not None:
            extras.append(item)
        if item['categoria'] != 'ator':
            continue
        name = _actor_name(item)
        if not name or len(name) > 60:
            continue
        key = _norm(name)
        names[key] = name
        cast[key].append(item)
    return names, cast


def _repertoire(tipo):
    i = 0
    while True:
        page = repertorio.consultar_repertorio(tipo=tipo, inicio=i, quantidade=30)
        yield from page['itens']
        i = page.get('proximo')
        if i is None:
            return


def _study(plan, info, tracks, used):
    """Borrow timing and weight, not the source face, clothes or joint lengths.

    Only use verified solo studies for an isolated gesture. Keep multi-actor
    collision shots in the paired contact solver. A stale guide is a hard
    error because transferring a different study would be misleading.
    """
    if not info['close'] or info.get('inserto') or info['acao']=='avanco':
        return
    action = info['acao']
    verbs = set(_ACTIONS[action].split())
    verbs.update({'guarda':{'antecipacao','apoio'},'queda':{'reacao','flexao'},
                  'defesa':{'reacao','apoio'},'tecnica':{'bracos','elevacao'}}.get(action,()))
    chosen = []
    for track in tracks:
        if track['atores']!=1 or track['registro'] in used:
            continue
        labels = _norm(' '.join([track['nome'],track['acao'],*track['etiquetas']])).split()
        confidence = len(set(labels)&verbs)
        if confidence and track['quadros']>=5:
            chosen.append((confidence,track['registro'],track))
    if not chosen:
        return
    _, key, track = max(chosen)
    record = repertorio.consultar_repertorio(tipo='movimento',registro=key)
    metadata, seq, audit = repertorio._trecho(record['estudo'],record['trecho'])
    if metadata['sha256'] != record['sha256'] or metadata['atores'] != 1:
        raise ValueError('DIRECAO_GUIA: o estudo de movimento foi alterado. Revalide o registro.')
    if not audit[0]['intervalos_articulados']:
        return
    src = seq[:,0]
    # Time by visible limbs only. Ignore changes of detection confidence.
    visible = (src[1:,:14,2]>.1)&(src[:-1,:14,2]>.1)
    speed = np.linalg.norm(np.diff(src[:,:14,:2],axis=0),axis=2)*visible
    energy = np.r_[0,np.cumsum(speed.sum(axis=1))]
    if not energy[-1]:
        return
    axis = np.linspace(0.,1.,len(src))
    distance = .3*axis+.7*energy/energy[-1]
    center = src[:,[1,8,11],:2].mean(axis=1)
    local = center-(center[0]+axis[:,None]*(center[-1]-center[0]))
    poses = plan['camadas'][0]['poses']
    end = poses[-1]['segundo']
    for pose in poses[1:-1]:
        phase = pose['segundo']/end
        t = float(np.interp(phase,distance,axis))
        pose['segundo'] = end*(.45*phase+.55*t)
        pose['centro'] = [float(c+.034*np.tanh(12*np.interp(t,axis,v)))
                          for c,v in zip(pose['centro'],local.T)]
        if pose.get('chao') is not None:
            pose['centro'][1]=min(pose['chao'],pose['centro'][1])
    info.update(movimento=key,transferencia='cadência dos membros e deslocamento do tronco')
    used.add(key)


def _choose(p, names, cast):
    # Longer matches own their span. "Lee" must not be a third actor in "Rock Lee".
    seen = []
    for key in sorted(names, key=len, reverse=True):
        pos = (' ' + p + ' ').find(' ' + key + ' ')
        if pos >= 0 and not any(i <= pos < i + len(k) for i, k in seen):
            seen.append((pos, key))
    seen.sort()
    if len(seen) == 2:
        return [names[k] for _, k in seen], False
    if seen or not re.search(_GENERIC, p) or re.search(_VERSUS, p):
        raise ValueError('DIRECAO_ELENCO: identifique dois atores com atlas ou vistas articuladas '
                         'na biblioteca. Confira os nomes e cadastre o material ausente. Sem substituição.')
    def score(k):
        return sum(min(12, a['distintas']) for a in cast[k])
    ranked = sorted((k for k in cast if score(k) >= 2), key=lambda k: (-score(k), k))
    if len(ranked) < 2:
        raise ValueError('DIRECAO_ELENCO: não há duas sequências de poses disponíveis.')
    return [names[k] for k in ranked[:2]], True


# Meaning, not file names. Score only backgrounds that satisfy every requested
# feature, with a preference for title over generic tags.
_TERMS = {
    'bambu': 'bambu bambus bamboo bambuzal',
    'caverna': 'cavern caverna cave gruta grotto',
    'cristal': 'cristal cristais crystal crystals crystalline cristalina',
    'floresta': 'forest woods woodland bosque floresta mata selva jungle',
    'neve': 'neve neveado nevado snow snowy inverno winter',
    'rio': 'rio river riverside',
    'chuva': 'chuva tempestade tempestade storm rain chuvosa rainy stormy',
    'lago': 'lago lake',
    'ponte': 'ponte bridge',
    'treino': 'treino treinamento training',
    'aldeia': 'aldeia vila village',
    'cidade': 'cidade urbana urbano city downtown',
    'arena': 'arena estadio stadium ring',
    'noite': 'noite nocturna noturna noturno night luar moonlight',
    'dia': 'dia day daylight diurno diurna',
    'sol': 'sol sun',
    'vale': 'vale valley',
    'cachoeira': 'cachoeira waterfall cascata',
    'deserto': 'deserto desert dunas dunes',
    'montanha': 'montanha montanhas mountain mountains',
    'mar': 'mar sea oceano ocean',
    'nevoeiro': 'nevoeiro neblina fog foggy mist',
    'ruina': 'ruina ruinas ruins',
    'canion': 'canion canyon',
    'rocha': 'rocha pedra rocky stone',
    'azul': 'azul blue',
}
_LEX = {t: k for k, terms in _TERMS.items() for t in terms.split()}
_LOC = r'\b(?:no|na|num|numa|nas|nos|em|in|inside|at|on) (?:the |um |uma |a |an )?([\w]+)'


def _scene(p):
    rows = []
    i = 0
    while True:
        page = curadoria.buscar_acervo(categoria='cenario', estado='aprovado', inicio=i, quantidade=60)
        rows.extend(page['itens'])
        i = page.get('proximo')
        if i is None:
            break
    rows = [r for r in rows if not {'espaco', 'space'} & {_norm(t) for t in r['etiquetas']}]
    def keys(t):
        return {_LEX.get(k, k) for k in t.split()}
    # Avoid treating "blue lightning" or a training fight as a location.
    required = {_LEX[w] for w in p.split() if w in _LEX and _LEX[w] not in {'azul','treino','sol','rocha','dia'}}
    explicit = [r for r in rows if _has(p, _norm(r['nome']))]
    known = set().union(*(keys(_norm(r['nome'] + ' ' + ' '.join(r['etiquetas']))) for r in rows))
    scene_text=re.sub(r'\b(?:no|em um|em|num) mesmo (?:angulo|eixo|enquadramento|plano)\b',' ',p)
    for w in re.findall(_LOC, scene_text):
        if w in {'fim','final','inicio','chao','ar','meio','rosto','primeiro','ultimo','plano','formato',
                 'angulos','angulo','contato','contatos','contracampo','perfil','detalhe','detalhes','olhos',
                 'maos','mao','pes','passos','coxas','cintura','close','closes','enquadramento','tomadas','planos','expressao','expressoes',
                 'guarda','pose','dois','tres','frente','selo','selos','olhar','hands','hand','stance','front','two','three','wide',
                 'corrida','reacao','marcha','choque','carga','lancamento','preparo','golpe','golpes',
                 'semblante','foco','defesa','gesto','pausa','contraplano','movimento','destaque',
                 'angles','angle','action','contact','impact','reaction','detail','movement','profile','shots',
                 'combate','animacao','anime','estilo','camera','sequencia','hd','segundos','seconds','air',
                 'style','end','beginning','face','ground','slow','duelo','acao','velocidade','impacto','silencio',
                 'magic','powers','dialogue','anime','ritmo','virada','vencedor','cortes'} or w.isdigit():
            continue
        key = _LEX.get(w, w)
        if key not in known:
            raise ValueError(f'DIRECAO_CENARIO: falta a localização solicitada ({w}) no acervo aprovado.')
        required.add(key)
    if explicit:
        rows = explicit
    elif not required:
        required = {'floresta'}
    matches = []
    for r in rows:
        title = keys(_norm(r['nome']))
        tags = keys(_norm(' '.join(r['etiquetas'])))
        if required <= title | tags:
            rank = (len(title & required), len((title | tags) & keys(p)), -len(tags-required))
            matches.append((rank, r['nome'], r))
    if not matches:
        raise ValueError('DIRECAO_CENARIO: sem cenário aprovado compatível com ' + ', '.join(sorted(required)) + '.')
    _, _, row = max(matches, key=lambda v: v[:2])
    return row, keys(_norm(row['nome'] + ' ' + ' '.join(row['etiquetas'])))


@dataclass
class _Cell:
    index: int
    ratio: float
    box: tuple
    lead: tuple
    guard: tuple
    foot: tuple
    edge: list


def _cell(alpha, index, flip, luma=None):
    """Use actual ink for support and strike points. Ignore scattered debris."""
    h,w = alpha.shape
    silhouettes = cv.findContours(np.uint8(alpha>100), cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[0]
    if not silhouettes:
        raise ValueError('DIRECAO_ALFA: célula vazia.')
    mask = cv.convexHull(max(silhouettes, key=cv.contourArea))
    x,y,dx,dy = cv.boundingRect(mask)
    if dx*dy < 24:
        raise ValueError('DIRECAO_ALFA: silhueta insuficiente.')
    mask = alpha[y:y+dy, x:x+dx] > 120
    if luma is not None:  # Contact goes on the character, not a white speed line.
        body = mask & (luma[y:y+dy,x:x+dx] < 207)
        if body.sum() >= .25*mask.sum():
            mask = body
    ink = np.argwhere(mask)
    if not len(ink):
        raise ValueError('DIRECAO_ALFA: silhueta sem corpo opaco.')
    def edge(start, end, knee=0):
        area = ink[(ink[:,0]>=start*dy) & (ink[:,0]<=end*dy)]
        if not len(area):
            area = ink
        scores = (-area[:,1] if flip else area[:,1]) - knee*np.abs(area[:,0]-dy*.38)
        j,i = area[scores.argmax()]
        return float((x+i+.5)/w), float((y+j+.5)/h)
    foot = ink[np.argmax(ink[:,0])]
    rows = np.flatnonzero(mask.any(axis=1))
    ends = mask.argmax(axis=1) if flip else dx-1-mask[:,::-1].argmax(axis=1)
    contour = [((x+int(ends[j])+.5)/w,(y+int(j)+.5)/h) for j in rows]
    return _Cell(index, w/h, (x/w,y/h,dx/w,dy/h), edge(.05,.86),edge(.24,.54,.35),
                 (float((x+foot[1]+.5)/w), float((y+foot[0]+.5)/h)),contour)


class _Sheet:
    def __init__(self, item):
        rec = atlas.consultar_atlas(atlas=item['atlas'])
        self.src = rec['fonte']
        self.sha = rec['sha256']
        self.grade = nx,ny = rec['grade']
        self.tags = _norm(rec['nome']+' '+' '.join(rec['etiquetas']))
        tokens = set(self.tags.split())
        self.left = bool(tokens & {'left','esquerda'} or not tokens & {'right','direita'} and
                         ({'saque','aereo'} <= tokens or 'ajoelhado' in tokens))
        self.cells = []
        self.sinais = {}
        model=sn.carregar()
        with Image.open(f.recurso(self.src, ('.png',))) as im:
            if im.width*im.height>32_000_000 or 'A' not in im.getbands():
                raise ValueError('DIRECAO_ALFA: confirme o tamanho e o canal alfa do elenco.')
            from solo_anime import limpar_sombras
            from planos2d import limpar_divisorias
            raw=np.asarray(im.convert('RGBA')).copy()
            if self.src.startswith('gerados/atlas-'):
                limpar_divisorias(raw,self.grade)
                limpar_sombras(raw,self.grade)
            alpha = raw[:,:,3]
            luma = cv.cvtColor(raw,cv.COLOR_RGBA2GRAY)
            w,h = im.size
            for i in range(nx*ny):
                row,col=divmod(i,nx)
                bounds = np.s_[row*h//ny:(row+1)*h//ny,col*w//nx:(col+1)*w//nx]
                c=_cell(alpha[bounds], i+1, self.left,luma[bounds])
                sig=sn.analisar(alpha[bounds],modelo=model)
                self.sinais[i+1]=sig
                c.foot=sig['apoio']
                self.cells.append(c)
        self.apex = None
        self.hand = {}
        for tag in rec['etiquetas']:
            fields = tag.casefold().split(':')
            if fields[0] not in {'pico', 'mao'}:
                continue
            try:
                number = int(fields[1])
                if not 1 <= number <= len(self.cells):
                    raise ValueError()
                if fields[0] == 'pico' and len(fields)==2:
                    self.apex = number-1
                elif fields[0] == 'mao' and len(fields)==4:
                    point = tuple(map(float,fields[2:]))
                    if not all(0 <= v <= 1 for v in point):
                        raise ValueError()
                    self.hand[number] = point
                else:
                    raise ValueError()
            except (ValueError,IndexError):
                raise ValueError('DIRECAO_MAO: confira as etiquetas pico:N e mao:N:u:v do atlas.') from None
        self.base = max(c.box[3] for c in self.cells)
        self.width = max(c.box[2]*c.ratio for c in self.cells)


_ACTIONS = {
    'avanco': 'passada corrida arranque caminhada sprint stride walk running',
    'guarda': 'postura guarda defesa combate cintura guard stance idle',
    'golpe': 'soco combo combinacao golpe combate ataque punch strike attack',
    'giro': 'chute giro salto rotacao kick spin jump',
    'lamina':'espada aereo saque katana lamina corte kunai sword slash blade',
    'defesa':'bloqueio defesa guarda desvio guard block',
    'esquiva':'esquiva rolamento salto desvio dodge evade roll',
    'queda':'impacto recuo queda recuperacao pouso ajoelhado landing fall recovery',
    'tecnica':'selos chidori energia sharingan ilusao seal power energy',
    'raio':'chidori eletricidade raio lightning',
    'ilusao':'sharingan ilusao illusion genjutsu',
    'corvos':'substituicao corvos crow crows',
}


class _Actor:
    def __init__(self, name, items):
        self.name = name
        self.items = items
        self.loaded = {}
        self.used = Counter()
        self.tags = [_norm(i['nome']+' '+' '.join(i['etiquetas'])) for i in items]

    def score(self, action, words=None):
        wanted = _ACTIONS[action].split()
        return max((sum(w in t.split() for w in wanted) for t in (self.tags if words is None else [words])), default=0)

    def sheet(self, item):
        k=item['atlas']
        if k not in self.loaded:
            self.loaded[k]=_Sheet(item)
        return self.loaded[k]

    def choose(self, action, solo=False):
        if not self.items:
            raise ValueError('DIRECAO_ATLAS: envie poses de ' + self.name + '.')
        def rank(j):
            item = self.items[j]
            k = item['atlas']
            # Walk cycles have no impact pose. Never score them as generic attacks.
            step = bool(self.score('avanco',self.tags[j]))
            return (int(step == (action == 'avanco')), self.score(action,self.tags[j])*6 + min(4,item['distintas']) -
                    min(5,self.used[k]), -self.used[k], k)
        ordered=sorted(range(len(self.items)),key=rank,reverse=True)
        pool=[i for i in ordered[:4] if rank(i)[0]==rank(ordered[0])[0] and
              self.score(action,self.tags[i])==self.score(action,self.tags[ordered[0]])]
        look='corrida' if action=='avanco' else 'close' if solo else 'firme'
        def score(i):
            signals=self.sheet(self.items[i]).sinais.values()
            return rank(i)[1]+2*max(s[look] if s['neural'] else 0. for s in signals)
        best=self.items[max(pool,key=score)]
        k = best['atlas']
        self.used[k] += 1
        return self.sheet(best)


@dataclass(frozen=True)
class _Beat:
    action: str
    role: int
    response: str
    effect: str = ''
    weight: float = 1.
    fase: str = ''
    eco: str = ''
    leitura: str = ''

    @property
    def close(self):
        return not self.response


def _explicit_caster(p,actors,pattern):
    """Resolve a direct subject, verb and technique before scoring the art."""
    verb=r'(?:usa|usar|utiliza|ativar?|lanca|invoca|executa|dispara|prepara|uses?|casts?|activates?|unleashes?)'
    owners=set()
    for i,actor in enumerate(actors):
        name=re.escape(_norm(actor.name))
        if name and re.search(r'\b'+name+r' '+verb+r' (?:(?:o|a|um|uma|seu|sua|the|his|her) ){0,2}(?:'+pattern+r')\b',p):
            owners.add(i)
    if len(owners)>1:
        raise ValueError('DIRECAO_TECNICA: separe as duas ativações da mesma técnica em pedidos distintos.')
    return next(iter(owners),None)


def _powers(p, actors, extras):
    """Match a named effect only to a registered cast member. Never borrow an opponent's power."""
    out = {}
    order = {}
    missing = set()
    for item in extras:
        if item['categoria']!='efeito':
            continue
        def values(field):
            return [_norm(tag.partition(':')[2]) for tag in item['etiquetas']
                    if tag.lower().startswith(field+':') and tag.partition(':')[2].strip()]
        names = values('tecnica')
        if not names or not any(_has(p, n) for n in names):
            continue
        selected = [i for i, actor in enumerate(actors) if _norm(actor.name) in values('ator')]
        named=_explicit_caster(p,actors,'|'.join(map(re.escape,names)))
        if named is not None:
            selected=[i for i in selected if i==named]
        key = 'vfx '+names[0]
        if not selected or item['distintas'] < 2:
            missing.add(key)
            continue
        out[key] = (selected[0], item, 'foco' if 'foco' in values('ancora') else 'contato')
        order[key]=min((' '+p+' ').find(' '+n+' ') for n in names if _has(p,n))
    if missing - out.keys():
        raise ValueError('DIRECAO_TECNICA: falta uma sequência compatível com este elenco.')
    return dict(sorted(out.items(),key=lambda kv:order[kv[0]]))


def _effect_layer(power, hero, frames, hit, phase=''):
    _, item, anchor = power
    rec = atlas.consultar_atlas(atlas=item['atlas'])
    n = math.prod(rec['grade'])
    length = frames if phase in ('carga','lancamento','choque') else min(frames, max(8,n))
    start = min(frames-length, max(0,hit-length//2))
    track = [dict(segundo=0,altura=.1,opacidade=0)] if start else []
    for i in range(length):
        t = i/(length-1)
        phase_t = .43*t if phase=='carga' else t
        opacity = min(1,1 if phase=='lancamento' else 5*phase_t,5*(1-phase_t))
        scale=.18+.37*t if phase=='carga' else .55+.45*min(1,t*2) if phase=='lancamento' else .68+.32*opacity
        track.append(dict(segundo=(start+i)/FPS,altura=(.98 if anchor=='foco' else .33)*scale,
                          opacidade=opacity,celula=1+round(phase_t*(n-1)),curva='linear'))
    return dict(nome='VFX '+item['atlas'],papel='efeito',pai=hero,encaixe=anchor,
                imagem=rec['fonte'],sha256=rec['sha256'],grade=rec['grade'],poses=track)


def _reflexo(plan,previous,role,frames):
    """Carry the actual charge colour across the reverse cut."""
    src=next((c for c in previous['camadas'] if c['papel']=='efeito'),None)
    if not src:
        if any(e['tipo']=='condensacao' for e in previous.get('efeitos',[])):
            plan.setdefault('efeitos',[]).append(dict(tipo='luz_indireta',cor='#48CFFF',inicio=0.,fim=frames/FPS,
                                                   origem=(.12 if role else .88,.6),intensidade=.18))
        return
    with Image.open(f.recurso(src['imagem'],f.FOTOS)) as img:
        cols,rows=src['grade']
        y,x=divmod(src['poses'][-1]['celula']-1,cols)
        w,h=img.size
        sample=np.asarray(img.crop((x*w//cols,y*h//rows,(x+1)*w//cols,(y+1)*h//rows)).convert(
            'RGBA').resize((64,64)),dtype='f')
    rgb=sample[:,:,:3]
    weights=sample[:,:,3]*np.ptp(rgb,axis=2)
    if weights.sum()<1:
        return
    color=np.average(rgb.reshape(-1,3),axis=0,weights=weights.ravel())
    color=np.clip(color-.7*min(color),0,255)
    tint='#'+bytes(np.uint8(255*color/max(1,max(color)))).hex()
    plan['efeitos']=[dict(tipo='luz_indireta',cor=tint,inicio=0.,fim=frames/FPS,
                          origem=(.12 if role else .88,.6),intensidade=.18)]


def _cobertura(script, frames, p, powers, actors):
    """A reaction can follow the event in a reverse shot instead of sharing the frame."""
    if frames < 2*FPS or _has(p,'plano conjunto continuo') or _has(p,'continuous two shot'):
        return script
    out=[]
    # Reserve enough exposures to animate each compulsory gesture, including hit-stop.
    spare=max(0,min(frames//13,round(frames/(.82*FPS)))-len(script))
    explicit=bool(re.search(r'\b(close|angulos|expressao|expressoes|rosto|angles|face|expressions|contato)\b',p))
    named=[b for b in script if b.effect in powers]
    first=named[0] if named else None
    has_charge=any(b.effect=='brilho' for b in script)
    reverse=bool(first and len(named)>1 and first.role!=named[-1].role and
                 powers[first.effect][2]=='contato' and powers[named[-1].effect][2]=='foco')
    reserve=int(bool(first and has_charge))+int(reverse)
    contacts=0
    for j,b in enumerate(script):
        a,r=b.action,b.role
        if a=='avanco':
            out.append(_Beat(a,r,'',weight=.89,fase='avanco'))
            if spare>reserve and actors[1-r].score(a):
                out.append(_Beat(a,1-r,'',weight=.74,fase='avanco'))
                spare-=1
        elif b.effect=='brilho':
            owner=first.role if first else r
            if spare>int(reverse):
                out.append(_Beat('guarda',owner,'',weight=.62,fase='ataque'))
                spare-=1
            out.append(_Beat('tecnica',owner,'',first.effect if first else 'brilho',1.07,'carga'))
        elif b.effect in powers:
            if b==named[-1] and reverse:
                if spare:
                    out.append(_Beat('guarda',r,'',weight=.65,fase='reacao'))
                    spare-=1
                out.append(_Beat('defesa',r,'golpe',b.effect,1.24,'choque',first.effect))
            else:
                phase='lancamento' if b==first and has_charge else 'tecnica'
                out.append(_Beat(a,r,'',b.effect,1.04,phase))
        elif a=='tecnica' or a=='virada':
            # Directed beams still require a target layer for their destination.
            out.append(b)
        elif a in ('golpe','giro','lamina') and b.response and (not contacts or
                (not named and not explicit and j%2==0)):
            out.append(b)
            contacts+=1
        elif b.response and contacts and named:
            if not any(c.fase=='olhar' for c in out):
                # With an explicit reaction request, establish the observer's
                # gaze and leave room to read it before the first approach.
                observer=1-out[0].role if explicit else 1-r
                out.append(_Beat('guarda',observer,'',weight=.88 if explicit else .56,fase='olhar'))
            elif a in ('golpe','giro','lamina') and all(c.close for c in out[-2:]):
                out.append(b)
                contacts+=1
            else:
                # Don't replace an entire long exchange with the same stare.
                action,who=(b.response,1-r) if b.response in ('esquiva','queda') else (a,r)
                out.append(_Beat(action,who,'',weight=.86,fase=action))
        elif not b.response and a=='guarda' and not explicit:
            out.append(b)
        else:
            phase='reacao' if a in ('queda','defesa','guarda') or b.response=='esquiva' else a
            out.append(_Beat(b.response or a,1-r if b.response else r,'',weight=.85,fase=phase))
    if explicit and spare<=0 and frames >= (len(out)+1)*13:
        spare=1
    if spare>0 and not any(c.fase=='olhar' for c in out) and (explicit or not any(b.close for b in out)):
        out.insert(0,_Beat('guarda',1-out[0].role,'',weight=.66,fase='olhar'))
    return out


def _score(p, actors, frames, rng, perfil, powers=None, extras=(), ritmo=None):
    powers = powers or {}
    """A phrase is a sequence of roles. Rebind its roles to new drawings per shot."""
    modes = {'livre':'livre', 'auto':'livre', 'free':'livre', 'aereo':'aereo', 'aerial':'aereo',
             'corporal':'corporal', 'melee':'corporal', 'espada':'lamina', 'lamina':'lamina',
             'blade':'lamina', 'sword':'lamina', 'poderes':'poderes', 'powers':'poderes'}
    mode = modes.get(_norm(perfil))
    if not mode:
        raise ValueError('DIRECAO_PERFIL: use livre, corporal, aéreo, espada ou poderes.')
    def want(pattern):
        return bool(re.search(r'\b(?:' + pattern + r')\b', p))
    def specialist(action):
        return int(actors[1].score(action) > actors[0].score(action))

    magic = {
        'chama_negra':r'amaterasu|black flames|chamas? negras?',
        'cone_fogo':r'katon|fogo|fire|fireball',
        'raio':r'raio\w*|relampago\w*|eletric\w*|chidori|lightning|thunder',
        'agua':r'agua|water|suiton',
        'vortice':r'vort\w*|kamui',
        'corvos':r'corvo\w*|crow\w*|raven\w*',
        'ilusao':r'genjutsu|ilusao|illusi\w*|sharingan',
    }
    effects = [k for k,v in magic.items() if want(v)]
    effects.extend(powers)
    no_power = mode == 'corporal' or want('sem poderes|sem magia|no magic|no powers|without powers|apenas corpo a corpo|melee only')
    if no_power:
        effects = []
    elif not effects and (mode == 'poderes' or want('magia|powers?|poderes|poder|energia|energy|tecnicas? especiais')):
        effects = ['raio']
    if want('expansao de dominio|domain expansion|kamehameha') or any(
        want(name) and 'vfx '+name not in powers for name in ('rasengan','susanoo','hollow purple','black flash')):
        raise ValueError('DIRECAO_TECNICA: falta um efeito dirigido específico para a técnica solicitada.')
    facial_surprise=want('expressao de surpresa|olhar de surpresa|reacao de surpresa|rosto de surpresa|surprise reaction')
    twist = want('reviravolta|virada|twist|inversao|reversal') or (want('surpresa|surprise') and not facial_surprise)
    spin = specialist('giro')
    slash = specialist('lamina')
    blade = mode == 'lamina' or want('kunai|katana|espadas?|swords?|blades?|laminas?')
    if blade and not actors[slash].score('lamina'):
        raise ValueError('DIRECAO_ATLAS: falta sequência de lâmina para o elenco.')
    if len(effects) + int(twist) + 1 > frames//11:
        raise ValueError('DIRECAO_TEMPO: aumente a duração para separar os efeitos e o desfecho.')
    opening = _Beat('lamina', slash, 'defesa') if blade else _Beat('giro',spin,'defesa') if (
        mode == 'aereo' or want('chute|kick|salto|jump|aerial|giro|aereo') or actors[spin].score('giro') >= 2
    ) else _Beat('golpe',0,'defesa')
    def caster(effect):
        if effect in powers:
            return powers[effect][0]
        named=_explicit_caster(p,actors,magic[effect])
        if named is not None:
            return named
        import gestos_anime as ga
        specific={'raio':'chidori','cone_fogo':'katon','chama_negra':'amaterasu'}.get(effect)
        if specific and want(specific):
            ids=[j for j,a in enumerate(actors) if ga.candidatos(extras,a.name,specific)]
            if len(ids)==1:return ids[0]
        if effect in _ACTIONS and actors[specialist(effect)].score(effect):
            return specialist(effect)
        return specialist('tecnica')
    special = [_Beat('tecnica', caster(e), 'esquiva', e, 1.2) for e in effects]
    # Explicit finale: the defender who seemed defeated attacks from behind.
    turn = [_Beat('virada', 1-(special or [opening])[-1].role,'queda',
                  'corvos' if effects and any(a.score('corvos') for a in actors) else '',1.15)] if twist else []
    count = min(96,max(1+len(turn)+len(special), round(frames/(1.23*FPS))))
    optional = count-1-len(special)-len(turn)
    script = [opening]
    approach = all(a.score('avanco') for a in actors)
    if want('passada|avanco|avancam|corrida|correndo|sprint|rush|running') and (not approach or not optional):
        raise ValueError('DIRECAO_PASSADA: reserve mais tempo e cadastre passadas dos dois atores.')
    if optional and approach:
        script.insert(0,_Beat('avanco',0,'avanco',weight=.76))
        optional -= 1
    elif optional and count >= 5:
        script.insert(0, _Beat('guarda',1-opening.role,'',weight=.74))
        optional -= 1
    candidates = [
        _Beat('golpe',1-opening.role,'esquiva',weight=.94),
        _Beat('queda',opening.role,'',weight=.77),
        _Beat('esquiva',1-spin,'giro',weight=1.12),
        _Beat('giro',spin,'queda',weight=1.05),
        _Beat('golpe',opening.role,'defesa',weight=.9),
        _Beat('defesa',spin,'',weight=.74),
    ]
    if actors[slash].score('lamina') and not no_power:
        candidates.insert(2,_Beat('lamina',slash,'defesa',weight=.88))
    if special and optional >= 1:
        optional -= 1
        special.insert(0,_Beat('tecnica',special[0].role,'','brilho',.83))
    if optional:
        candidates[3:] = rng.sample(candidates[3:],len(candidates)-3)
        previous = list(script)
        candidates.extend(_Beat(act,who,response) for act,response in (
            ('golpe','queda'),('giro','esquiva'),('esquiva','golpe'),('golpe','defesa'),('giro','defesa')
        ) for who in (0,1))
        candidates = list({(b.action,b.role,b.response):b for b in candidates
                           if not any((b.action,b.role,b.response)==(a.action,a.role,a.response) for a in script)}.values())
        for i in range(optional):
            if i < len(candidates):
                beat = candidates[i]
            else:
                pool = [b for b in candidates if b not in previous[-3:] and b.action != previous[-1].action]
                beat = rng.choice(pool)
            if beat == script[-1]:
                beat = _Beat('esquiva',1-beat.role,'golpe')
            previous.append(beat)
            script.append(beat)
    script.extend(special)
    script.extend(turn)
    script=_cobertura(script,frames,p,powers,actors)
    if not any(_has(p,s) for s in (*montagem.ABERTOS,'plano conjunto continuo','continuous two shot')):
        script=montagem.encadear(script,frames,actors,extras,_Beat,p)
    phases=[b.fase or b.action for b in script]
    hints=[rede_plano.sugerir(f.HOME,k,phases[j-1] if j else '',
                             phases[j+1] if j+1<len(phases) else '') for j,k in enumerate(phases)]
    weights=[b.weight*rng.uniform(.94,1.06)*(1-.82*(h['movimento']-.55) if h else 1)
             for b,h in zip(script,hints)]
    cuts,learned=montagem.tempos(script,frames,weights,actors,extras,f.HOME)
    if ritmo is not None:ritmo.extend(learned)
    return [(b,a,z-a) for b,a,z in zip(script,cuts,cuts[1:])]


def _vary(plan, signatures):
    """A rematch needs a different approach, not another copy of the shot.

    Re-block before the attack or after the break. Only use adjacent cels
    for a held accent so a feint never introduces a copied action cycle.
    The two impact exposures and their registered contact remain untouched.
    """
    def key():
        return tuple((layer['nome'],layer['sha256'],tuple(
            (pose.get('celula',1),pose.get('acao','')) for pose in layer['poses'])) for layer in plan['camadas'])
    signature = key()
    if signature in signatures:
        # Horiz./vert. deltas follow the performer's original side of the axis.
        options = [
            (0,'finta curta',.048,.016), (1,'apoio baixo',-.018,.042),
            (2,'arranque alto',.027,-.065), (6,'recuo lateral',-.052,-.023),
            (7,'freada',.025,.016),
        ]
        # A few new keys give different weight to a reusable strike without
        # dragging keyframes, extending contact, or speeding up the shot.
        from itertools import combinations
        for amount in (1,2,3):
            for combo in combinations(options,amount):
                inserted = []
                for i,action,dx,dy in reversed(combo):
                    poses = next(layer['poses'] for layer in reversed(plan['camadas']) if layer['papel']=='ator')
                    if i+1>=len(poses):
                        continue
                    a,b = poses[i:i+2]
                    if b['segundo']-a['segundo'] < 1.95/FPS:
                        continue
                    sign = 1 if a['centro'][0]<.5 else -1
                    x,y = a['centro']
                    poses.insert(i+1, dict(a,segundo=(a['segundo']+b['segundo'])/2,acao=action,
                                             centro=[x+sign*dx,min(.915,y+dy)],giro=a['giro']-45*dx*sign))
                    inserted.append(i+1)
                signature = key()
                if signature not in signatures:
                    signatures.add(signature)
                    return
                for idx in reversed(inserted):
                    del poses[idx]
        raise ValueError('DIRECAO_VARIACAO: faltam desenhos de ação para essa duração sem repetições.')
    signatures.add(signature)


def _sequence(sheet, action, strike, variation):
    """Local exposure sheet. Respect reading order except for the held apex."""
    cells = sheet.cells
    n = len(cells)
    words = set(sheet.tags.split())
    if n == 1:
        return [cells[0]]*9
    if action == 'avanco':
        # Place a single extra exposure at takeoff or landing, never at
        # peak speed halfway through the step.
        return [cells[min(n-1,j*n//8)] for j in range(9)] if n<=8 else [cells[round(j*(n-1)/8)] for j in range(9)]
    if action == 'corvos' and 'substituicao' in words and n == 6:
        return [cells[i-1] for i in (6,5,1,2,3,3,4,5,6)]
    if {'giro','chute'} <= words and n == 8:
        # Different sections of the same spin can serve as a low parry,
        # a high attack or the recovery after a landing. Never loop it.
        phases = {'giro':(1,2,3,3,4,4,5,6,8), 'queda':(5,6,7,8,1,1,2,1,1),
                  'esquiva':(1,2,3,5,6,6,7,8,1), 'defesa':(8,8,1,1,2,2,1,8,8),
                  'guarda':(8,1,1,1,2,2,2,2,1)}
        seq = phases.get(action,(8,2,2,2,3,3,4,5,6))
        return [cells[j-1] for j in seq]
    if {'desvio','guarda'} <= words and n == 6 and action in {'defesa','guarda'}:
        return [cells[j-1] for j in (1,1,2,3,6,6,6,2,1)]
    if 'combate' in words and n == 9 and action in {'defesa','guarda'}:
        return [cells[j-1] for j in (1,1,1,2,2,2,3,4,5)]
    if 'bloqueio' in words and 'lamina' in words and n==6 and strike:
        return [cells[j-1] for j in (1,1,3,1,2,2,3,5,6)]
    if 'selos' in words and n==8 and action=='tecnica':
        return [cells[j-1] for j in (1,2,3,4,5,5,6,7,8)]
    if 'combate' in words and n == 9:
        apex = 6
    elif 'combinacao' in words and n == 12:
        apex = 6 if action == 'giro' else 2
    elif action == 'tecnica':
        if sheet.apex is not None:
            apex = sheet.apex
            lead = [round(apex*t) for t in (0,.18,.42,.76)]
            return [cells[k] for k in lead+[apex]*5]
        apex = max(1,n-2)
    elif strike:
        # Prefer extension, rather than an arbitrary middle cell.
        apex = max(range(max(1,n//4),max(2,n-1)),key=lambda j:cells[j].box[2])
    else:
        apex = n//2
    start = min(max(0,apex-5)+variation%2,max(0,apex-1))
    end = min(n-1,apex+3)
    indexes = np.r_[np.linspace(start,apex,5),apex,np.linspace(apex,end,4)[1:]]
    return [cells[round(v)] for v in indexes]


def _pivot(cell):
    x,y,w,h = cell.box
    return (x+w/2,cell.foot[1])


def _bend(cell, tilt):
    # A single registered drawing can only support modest shifts. Keep the
    # feet and boundary fixed and never interpolate unrelated silhouettes.
    x,y,w,h = cell.box
    return [(x+w*(u+tilt*(1-v)), y+h*v) for u,v in (
        (.48,.10),(.24,.30),(.78,.30),(.50,.48),(.27,.65),(.76,.65),(.30,.94),(.69,.94))]


def _track(sheet, cells, front, role, aspect, close):
    flip = sheet.left != bool(role)
    height = min((.86 if close else .70)/sheet.base,
                 (.87 if close else .49)*aspect/sheet.width, 1.5)
    peak = cells[4]
    u,v = peak.lead if front else peak.guard
    x,y = _pivot(peak)
    dx = (u-x)*peak.ratio*height*(-1 if flip else 1)/aspect
    dy = (v-y)*height
    return dict(flip=flip,height=height,dx=dx,dy=dy,grip=(u,v))


def _align(parts, aspect):
    """Meet the leading limb at the defender's outline with both supports planted."""
    cells = [part[2][4] for part in parts]
    tracks = [part[3] for part in parts]
    peak = min(-tracks[0]['dy'],*(c.box[3]*t['height']*.92 for c,t in zip(cells,tracks)))
    for c,t in zip(cells,tracks):
        if 'ancora_mao' in t:
            # The hand determines shield height. Never lift the defender's
            # entire body to put the ribs of the shield at a fist.
            peak=(c.foot[1]-t['ancora_mao'][1])*t['height']
            if peak<=.01:
                raise ValueError('DIRECAO_MAO: a mão precisa estar acima da base.')
            peak=min(peak,min(cell.box[3]*tr['height']*.92 for cell,tr in zip(cells,tracks)))
            t['height']=peak/(c.foot[1]-t['ancora_mao'][1])
    for c,t in zip(cells,tracks):
        u,v = _pivot(c)
        desired = v-peak/t['height']
        # A shield is hit at the outer silhouette of the effect, not the face
        # of the person behind it. Preserve screen space between both torsos.
        edge = t.get('ancora_mao') or min(c.edge,key=lambda pair:abs(pair[1]-desired))
        if t.get('escudo'):
            side=1 if t['flip']==t['lado'] else -1
            edge=(float(np.clip(u+side*.32/(t['height']*c.ratio),.02,.98)),desired)
        edge=(edge[0],float(np.clip(desired,0.,1.)))
        t['grip'] = edge
        t['dx'] = (edge[0]-u)*c.ratio*t['height']*(-1 if t['flip'] else 1)/aspect
        t['dy'] = -peak
    return .903-peak


def _layer(actor,sheet,cells,track,action,role,front,contact,frames,hit,target,close,variation):
    """World-space keys. Separate source UV, pivot, trajectory and screen plane."""
    sign = 1 if role == 0 else -1
    floor = .903
    tx,ty = target
    center = tx-track['dx'] if contact else .5 if close else .5-sign*.20
    base = ty-track['dy'] if contact else floor
    start = .5-sign*(.04 if close else .245)
    times = [0,round(hit*.30),round(hit*.56),hit-2,hit,hit+1,
             hit+1+(frames-hit-1)*.33,hit+1+(frames-hit-1)*.66,frames-1]
    if not all(a<b for a,b in zip(times,times[1:])):
        raise ValueError('DIRECAO_TEMPO: a tomada precisa de mais quadros para completar o movimento.')
    if action == 'avanco':
        times = [round((frames-1)*j/8) for j in range(9)]
        xs = [0]*9
        ys = [0,0,-.012,-.004,0,0,-.013,-.005,0]
    elif close:
        xs = [-.04,-.07,-.05,-.02,0,0,.021,.017,.011]
        ys = [0,.02,.028,.004,-.015,-.017,-.009,.005,0]
    elif front:
        xs = [0,-.025,.015,.72,1,1,.97,.74,.46]
        arc = .12 if action in {'giro','esquiva','lamina'} else .035
        if action == 'virada':
            # A break through the cloud: enter from the reverse angle.
            start -= sign*.12
            arc = .17
        ys = [0,.015,-arc*.41,-arc,0,0,-arc*.55,-arc*.25,0]
    else:
        xs = [0,.08,.32,.91,1,1,.60,.05,-.10]
        arc = .17 if action == 'esquiva' else .075 if action == 'queda' else .04
        ys = [0,.006,.012,-arc*.32,0,0,-arc,-arc*.5,0]
    tilts = (0,.022,.034,.013,0,0,-.035,-.012,.006)
    phases = ('base','carga','arranque','extensão','ápice','suspensão','reação','apoio','recuperação')
    poses = []
    for j,(cell,t) in enumerate(zip(cells,times)):
        x,y,w,h = cell.box
        u,v = _pivot(cell)
        if action == 'avanco':
            cx = .5+sign*(-.215+.37*(j/8)**1.2) if close else .5-sign*(.36-.19*j/8)
        elif close:
            cx = .5+sign*xs[j]
        else:
            cx = start+(center-start)*xs[j]
            if front and j in (1,2):
                cx += sign*xs[j]
        cy = min(floor,floor+(base-floor)*(0,.07,.38,.87,1,1,.65,.28,0)[j]+ys[j])
        grip = track['grip'] if j in (4,5) else cell.lead if front else cell.guard
        if (action=='tecnica' and front) or 'ancora_mao' in track:
            grip = sheet.hand.get(cell.index,grip)
        pose = dict(segundo=t/FPS,centro=(cx,cy),pivo=(u,v),altura=track['height'],
                    giro=sign*(1.8,-2.,-4.,-2.,0.,0.,3.7,1.7,0.)[j],
                    curva=('suave','antecipar','linear','frear','segurar','linear','frear','suave','suave')[j],
                    sombra=.57 if cy>floor-.04 else .23,chao=floor,celula=cell.index,
                    acao=action+' '+phases[j],
                    ancoras={'contato':grip,'foco':(u,y+.36*h),'apoio':cell.foot,
                             'cabeca':sheet.sinais[cell.index]['cabeca']})
        if action == 'avanco':
            pose.update(giro=0,curva='linear',acao='passada '+str(j+1))
        if cy>=floor-.002:
            pose['giro']=0
        if len({c.index for c in cells})==1:
            pose['pontos'] = _bend(cell,sign*tilts[j]*(1+(variation%5)*.07))
        poses.append(pose)
    return dict(nome=actor.name,papel='ator',imagem=sheet.src,grade=sheet.grade,sha256=sheet.sha,
                poses=poses,espelhar=track['flip'],vento=.055)


def _sprint(actor):
    # A high stride probability on its own also selects walking cycles. Require
    # forward lean, a trailing support and an intact head inside the cell.
    best=None
    for item in actor.items:
        if item['distintas']<2 or item['distintas']>24:
            continue
        sheet=actor.sheet(item)
        for c in sheet.cells:
            s=sheet.sinais[c.index]
            head=s['cabeca'][0]
            lean=(head-_pivot(c)[0])*c.ratio/c.box[3]
            reach=(head-c.foot[0])*c.ratio/c.box[3]
            if not (.14<head<.86 and abs(lean)>.17 and reach*lean>.08 and s['corrida']>.51):
                continue
            score=s['corrida']+.25*abs(lean)+.12*abs(reach)-.24*s['firme']
            if best is None or score>best[0]:
                best=(score,sheet,c,lean<0)
    return best


def _lente(beat,parts,frames,hit,aspect,sign,cam,physical,dash,framing):
    """Frame the upper body or the supports. Track action on one side of the axis."""
    amp=.72+cam*.72
    if framing=='inteiro':
        return [dict(segundo=k/FPS,centro=(.5+dx*sign,.5),zoom=1.028)
                for k,dx in [(0,-.008),(frames,.008)]],'corpo inteiro'
    if physical:
        zoom=1.08+.12*cam
        scale=.02*sign*amp
        points=[(0,-scale,.535,0),(hit,0,.54,0),(hit+1,.009*sign,.547,.65*sign),
                (hit+3,-.004*sign,.534,-.23*sign),(frames,scale,.539,0)]
        kind='contato'
    elif not beat.close:
        zoom=1.06
        points=[(0,-.021*sign,.52,0),(frames,.021*sign,.519,0)]
        kind='conjunto'
    elif beat.action=='avanco':
        # Legs for the takeoff, then upper-body tracking for a sprint silhouette.
        zoom=(1.32 if dash else 1.94) if aspect>1.1 else (1.2 if dash else 1.38)
        y=.59 if dash else .707 if aspect>1.1 else .6
        dx=min(.5-.517/zoom, (.14 if dash else .20)*amp)
        points=[(0,-dx*sign,y,-1.6*sign),(frames*.44,-dx*.22*sign,y-.015,-.7*sign),
                (frames,dx*sign,y-.012,.6*sign)]
        kind='acompanhamento lateral' if dash else 'detalhe da passada'
    else:
        zoom=1.20+cam*.22 if beat.fase in ('lancamento','tecnica') else 1.55+cam*.35
        if aspect<1:zoom=min(zoom,1.24)
        side=-sign*.044
        if beat.fase=='carga':side=sign*.04
        y=.314 if zoom>1.5 else .412
        dx=.058*amp*sign
        points=[(0,side-dx,y+.034,1.2*sign),(frames,side+dx,y-.032,-.8*sign)]
        kind='meio corpo' if beat.fase!='carga' else 'preparo'
    # Reframe from ink, not the fixed transparent bounds of the entire
    # sheet. Keep the camera height stable across a sequence of strides.
    if kind!='detalhe da passada' or framing=='sem_pes':
        heights=[max(c.box[3] for c in part[2])*part[3]['height'] for part in parts]
        top=max(.015,.903-max(heights)-(.105 if dash else .067))
        lower=.903-min(heights)*(.32 if dash else .235)
        if beat.fase=='carga':
            lower-=.063
        zmax=(1.52 if aspect>=1.2 else 1.42) if not beat.close else 2.15
        zoom=min(zmax,max(1.40,1/max(.4,lower-top)))
        if dash:
            zoom=min(2.12,zoom*1.06)
        cy=lower-.5/zoom
        points=[(k,x,cy+(y-points[0][2])*.43,r) for k,x,y,r in points]
        if kind=='detalhe da passada':kind='acompanhamento lateral'
        if physical:kind='plano americano de contato'
    pad=.513/zoom
    def clip(a):return max(pad,min(1-pad,a))
    return [dict(segundo=k/FPS,centro=(clip(.5+x),clip(y)),zoom=zoom,giro=r,continuidade=beat.close)
            for k,x,y,r in points],kind


def _investida(actor,effect,extras):
    """Full-body wind-up, extension and lunge for a specific named technique."""
    if not effect.startswith('vfx '):return None
    required={'multiangulo:investida','ator:'+_norm(actor.name),'tecnica:'+effect[4:]}
    for item in extras:
        if item['categoria']!='ator' or item['distintas']!=3 or list(item['grade'])!=[3,1]:
            continue
        tags={k+':'+_norm(v) for k,_,v in (tag.casefold().partition(':') for tag in item['etiquetas'])}
        if not required<=tags:continue
        sheet=actor.sheet(item)
        if sheet.apex!=2 or set(sheet.hand)!={1,2,3}:
            raise ValueError('DIRECAO_MAO: a investida requer pico:3 e uma mão marcada em cada desenho.')
        return sheet


def _shot(beat, start, frames, actors, row, tags, aspect, rng, index, powers=None, extras=(), hint=None,framing='americano',selo=False):
    cam=hint['camera'] if hint else .38
    motion=hint['movimento'] if hint else .54
    if beat.fase=='guarda_multi' or selo:
        actor=actors[beat.role]
        entry=montagem.encontrar(extras,actor.name,beat.fase)
        pl,info,som=montagem.vistas(actor.sheet(entry),entry,actor.name,beat,start,frames,aspect,
                                   row,tags,cam,rng.randrange(2**31))
        if selo:
            info['efeito']=beat.effect
            if beat.effect in powers:
                pl['camadas'].append(_effect_layer(powers[beat.effect],actor.name,frames,frames//2,'carga'))
            else:
                pl['efeitos']=[dict(tipo='brilho',inicio=.0,fim=frames/FPS,seguir=actor.name,ancora='contato',raio=.09)]
            som.append(dict(segundo=(start+frames//2)/FPS,tipo='poder',x=.5))
        return pl,info,som
    if framing!='inteiro' and beat.close and beat.fase in ('ataque','reacao','olhar','ativacao'):
        hero=actors[beat.role].name
        kind='olho' if beat.fase in ('olhar','ativacao') else 'expressao'
        entry=insercoes.buscar(extras,hero,kind)
        if entry:
            return insercoes.plano(entry,hero,beat.fase,beat.role,start,frames,aspect,cam,rng.randrange(2**31),
                                   beat.leitura)
    hit = max(6, min(frames-5,round(frames*rng.uniform(.48,.62))))
    if beat.leitura=='encontro' and frames>=24:
        hit=14
    physical = not beat.close and beat.action not in {'avanco','tecnica','esquiva'}
    if physical and not beat.effect and frames>=16:
        hit=min(hit,frames-8)
    # An actual change of axis is motivated by the end reveal.
    reverse = beat.action == 'virada'
    parts = []
    dash=None
    for i,action in enumerate((beat.action,beat.response)):
        if not action:
            continue
        actor = actors[beat.role^i]
        role = beat.role^i^int(reverse)
        lookup = ('corvos' if beat.effect == 'corvos' and actor.score('corvos') and not i else
                  'golpe' if action == 'virada' else action)
        if action == 'tecnica' and beat.effect in _ACTIONS and actor.score(beat.effect):
            lookup = beat.effect
        if i and beat.eco:
            lookup='tecnica'
        if action=='avanco' and beat.close and framing!='inteiro' and (role or framing=='sem_pes'):
            dash=_sprint(actor)
        effect=beat.eco if i else beat.effect if beat.fase=='lancamento' else ''
        charge=_investida(actor,effect,extras)
        sheet = charge or (dash[1] if dash else actor.choose(lookup,beat.close))
        cells = [dash[2]]*9 if dash else _sequence(sheet,'tecnica' if action=='tecnica' and lookup!='corvos' else lookup,physical and not i,index)
        if beat.fase in ('preparo','carga','lancamento') or (i and beat.eco):
            if sheet.apex is not None:
                # Exclude ground-bracing hands from the discharge. A cast is
                # allowed to keep the last grounded preparation before it.
                pre=[k for k in range(sheet.apex) if sheet.hand.get(k+1,(.5,.5))[1]<.72] or [0]
                if beat.fase in ('preparo','carga') and len(pre)>1:
                    cells=[sheet.cells[pre[round((len(pre)-1)*min(1,j/5))]] for j in range(9)]
                else:
                    cells=[sheet.cells[pre[-1] if j<3 else sheet.apex] for j in range(9)]
        if charge and not i:
            # Follow the hand through the extension into the final thrust.
            ids=(1,1,1,2,2,2,2,2,2) if beat.leitura=='soltura' else (0,0,1,1,2,2,2,2,2)
            cells=[sheet.cells[k] for k in ids]
        if beat.eco and i and sheet.apex is not None and sheet.apex+1 in sheet.hand:
            # Carry the fully extended arm across the reaction insert. Don't
            # replay the hand seal when the reverse angle reaches the shield.
            rest=max(0,sheet.apex-1) if charge and beat.leitura=='encontro' else 0
            cells=[sheet.cells[sheet.apex] if j<7 else sheet.cells[rest] for j in range(9)]
        if beat.eco and not i:
            # Hold a supported guard, not an accidental high kick, under the shield.
            stable=sorted(sheet.cells,key=lambda c:sheet.sinais[c.index]['firme']+2.3*c.box[3],reverse=True)
            if len(stable)>1:
                cells=[stable[1] if j<3 or j>6 else stable[0] for j in range(9)]
        if dash:
            # Alternate the extended and compressed silhouettes, aligning the
            # direction of the head and trailing foot even in opposite views.
            others=[c for c in sheet.cells if c!=dash[2] and
                    sheet.sinais[c.index]['corrida']>.58 and
                    abs(sheet.sinais[c.index]['cabeca'][0]-c.foot[0])*c.ratio>.28 and
                    abs(c.box[3]/dash[2].box[3]-1)<.19]
            if others:
                # Keep a drawn weapon in play through the cut to contact.
                armed=any(k in sheet.tags.split() for k in ('katana','espada','sword'))
                cells=[dash[2] if j<3 or (j>5 and not armed) else others[0] for j in range(9)]
        track = _track(sheet,cells,not i,role,aspect,beat.close)
        if beat.eco and not i:
            track.update(escudo=True,lado=bool(role))
        if dash:
            track.update(flip=dash[3]!=bool(role),height=min(.56/dash[2].box[3],.64*aspect/(dash[2].ratio*dash[2].box[2])))
        if (beat.close and action=='tecnica' or i and beat.eco) and sheet.apex is not None and sheet.apex+1 in sheet.hand:
            track['flip']=(sheet.hand[sheet.apex+1][0]<.5)!=bool(role)
            if i and beat.eco:
                track['ancora_mao']=sheet.hand[sheet.apex+1]
        parts.append((actor,sheet,cells,track,action,role,not i))
    sign = 1 if parts[0][5]==0 else -1
    x = rng.uniform(.472,.528)
    y = _align(parts,aspect) if physical else .5
    target = x, max(.15,min(.903,y))
    layers = [_layer(*a,physical,frames,hit,target,beat.close,index) for a in parts]
    if dash:
        # Brief ballistic push-off. A unique inclined drawing still has
        # limited leg travel, so flag it explicitly in the shot report.
        for j,pose in enumerate(layers[0]['poses']):
            # Ease out of the initial compression then move through the cut.
            u=(j/8)**1.23
            sig=dash[1].sinais[pose['celula']]
            reverse_cell=(sig['cabeca'][0]<sig['apoio'][0])!=dash[3]
            pose.update(centro=(.5+sign*(-.244+.46*u),.903-(.037+.062*motion)*4*u*(1-u)),
                        inverter_vista=reverse_cell,
                        giro=sign*(u-.5)*-7 if 0<j<8 else 0,sombra=.55-.34*math.sin(math.pi*u))
    elif beat.fase=='lancamento':
        for j,pose in enumerate(layers[0]['poses']):
            # Retain the coiled stance up to the snap. Continue the thrust
            # after extension, then let it settle instead of locking frame 5.
            dx=(-.045,-.064,-.043,.009,.038,.048,.065,.058,.055)[j]
            pose.update(centro=(.5+sign*dx,.903),giro=0,curva='linear' if 2<=j<=6 else 'suave')
    hero = layers[0]['nome']
    other = None if beat.close else layers[1]['nome']
    contacts = []
    if physical:
        contacts.append(dict(camada=hero,ancora='contato',inicio=hit/FPS,fim=(hit+2)/FPS,
                             outra=other,oposta='contato',tolerancia=.008))
    camera,kind=_lente(beat,parts,frames,hit,aspect,sign,cam,physical,dash,framing)
    if kind=='acompanhamento lateral' and len(layers)==1 and not physical:
        camera[-1]['segundo']=layers[0]['poses'][-1]['segundo']
        montagem.acompanhar_corrida(layers[0]['poses'],camera,sign)
    if beat.eco and (beat.leitura!='encontro' or frames>=24) and framing!='inteiro' and hit>=8:
        # Show the counter first. When the attacker re-enters, the arm is
        # still extended. This avoids repeating the entire launch after a cut.
        switch=hit-2
        closeup=layers[0]['poses'][0]['centro'][0]
        cx=max(.265,min(.735,closeup))
        actor_height=parts[0][2][0].box[3]*parts[0][3]['height']
        cy=min(.73,max(.46,.903-.57*actor_height))
        camera=[dict(segundo=0.,centro=(cx,cy),zoom=2.02,continuidade=True),
                dict(segundo=(switch-1)/FPS,centro=(cx+.024*sign,cy-.024),zoom=2.02),
                dict(camera[0],segundo=switch/FPS,corte=True)]+camera[1:]
        for key in layers[1]['poses']:
            if key['segundo']<switch/FPS:
                key.update(opacidade=0.,curva='segurar')
    wooded = bool(tags & {'bambu','floresta','arvore','arvores'})
    water = bool(tags & {'rio','lago','agua','cachoeira','mar'}) and not tags & {'ponte','porto','beira','margem','rua'}
    ambient = dict(fase=start/FPS,vento=.34+.34*motion,folhas=.42 if wooded else 0,
                   profundidade=.38 if beat.close and kind not in ('detalhe da passada','corpo inteiro') else 0.,
                   terreno=('cachoeira' if 'cachoeira' in tags else 'agua') if water else 'terra',
                   vegetacao_ate=.62 if wooded else 0,reflexo=.55 if water else 0,
                   chuva=.42 if 'chuva' in tags else 0,luz=.27)
    effects, events = [], []
    def cue(kind,t,u):
        events.append(dict(tipo=kind,segundo=(start+t)/FPS,x=u))
    def fx(effect,a,b,radius=.20,power=.72,count=22,**kw):
        effects.append(dict(tipo=effect,inicio=max(0,a)/FPS,fim=min(frames,b)/FPS,
                            raio=radius,intensidade=power,quantidade=count,**kw))
    source = dict(seguir=hero,ancora='contato')
    if beat.action == 'avanco':
        for layer in layers:
            for j in ((0,8) if dash else (0,4)):
                foot=layer['poses'][j]
                when=round(foot['segundo']*FPS)
                cue('passo',when,foot['centro'][0])
        cue('ar',hit,.5)
        fx('riscos',1,frames,.42,.28+motion*.42,13,origem=(.5+sign*.29,.52))
    elif not beat.close:
        cue('passo',round(hit*.25),.5-.23*sign)
        cue('ar',hit-4,.5-.12*sign)
        fx('riscos',hit-5,hit+3,.38,.52,14,origem=target)
    if physical:
        ambient['impactos'] = [dict(segundo=hit/FPS,ponto=target,tipo='luz',intensidade=.86),
                               dict(segundo=(hit+2)/FPS,ponto=(x,.90),tipo='agua' if water else 'poeira')]
        cue('impacto',hit,x)
        fx('choque',hit,hit+7,.23,.84,origem=target)
        fx('fagulhas',hit,hit+12,.24,.88,32,origem=target)
        if not water:fx('poeira',hit+2,frames,.14,.60,15,origem=(x,.89))
    elif not beat.close and beat.action == 'esquiva':
        fx('rastro',hit-4,hit+5,.06,.46,9,origem=(.5-.28*sign,.56),destino=(.5+.25*sign,.47))
    overlays=[]
    if powers and beat.effect in powers:
        overlays.append(_effect_layer(powers[beat.effect],hero,frames,hit,beat.fase))
        if beat.eco:
            overlays.append(_effect_layer(powers[beat.eco],other,frames,hit))
        if aspect<1.:
            for layer in overlays:
                for pose in layer['poses']:
                    pose['altura']*=max(.46,aspect)
        cue('poder',max(0,hit-5),.5-.17*sign)
        if not physical:
            fx('fagulhas',hit,frames,.16,.53,9,seguir=hero,ancora=powers[beat.effect][2])
            ambient['impactos']=[dict(segundo=max(0,hit-1)/FPS,ponto=(.5+sign*.08,.37),
                                      tipo='luz',intensidade=.68)]
    elif beat.effect:
        cue('poder',max(0,hit-5),.5-.17*sign)
        fx('brilho',0,hit+2,.11,.73,**source)
        if beat.effect in {'raio','agua','cone_fogo'}:
            if beat.effect == 'raio':
                fx('arco_eletrico',hit-5,hit+4,.13,.76,9,**source)
            fx(beat.effect,hit-1,hit+7,.17,.77,16,**source,seguir_destino=other,ancora_destino='foco')
            fx('fagulhas',hit+1,frames,.19,.72,18,seguir=other,ancora='foco')
            cue('impacto',hit+1,.5+.19*sign)
        elif beat.effect == 'corvos':
            fx('corvos',1,frames,.46,.85,14,seguir=hero,ancora='foco')
            fx('penas',hit-2,frames,.41,.84,20,origem=(.5,.47))
        elif beat.effect != 'brilho':
            fx(beat.effect,hit-3,frames,.36,.84,17,seguir=other,ancora='foco')
    # A short cutaway stays on the same clock as the impact. Keep the recoil
    # readable first. Never hide a named effect or an explicitly wide shot.
    detail=None
    if (physical and not beat.effect and beat.leitura!='continuo' and framing=='americano' and (water or wooded)
            and frames-hit>=8 and index<5):
        cut=max(hit+4,frames-min(8,round(.27*frames)))
        instant=cut/FPS
        detail=dict(quadro=cut,quadros=frames-cut,motivo='respingos' if water else 'poeira')
        ambient['impactos'][-1]['intensidade']=1.55 if water else 1.28
        # Pressure reaches the ground to either side of the central splash.
        for side in (-1,1):
            ambient['impactos'].append(dict(segundo=(cut-1)/FPS,
                ponto=(x+side*.039/aspect,.911),tipo='agua' if water else 'poeira',intensidade=.95))
        camera=[c for c in camera if c['segundo']<instant]
        camera.extend([dict(segundo=instant,centro=(x,.85),zoom=3.7,giro=2.*sign,corte=True),
                       dict(segundo=frames/FPS,centro=(x+.018*sign,.845),zoom=3.7,giro=1.3*sign)])
        for layer in layers:
            visible=[k for k in layer['poses'] if k['segundo']<instant]
            layer['poses']=visible
            layer['fim']=instant
        for e in effects:
            e['fim']=min(e['fim'],instant)
        effects=[e for e in effects if e['inicio']<e['fim']]
    plan = dict(tipo='anime',duracao=frames/FPS,fundo=row['imagem'],camadas=layers[::-1]+overlays,
                efeitos=effects,camera=camera,contatos=contacts,ambiente_anime=ambient,
                exigencias=['desenho','ambiente_anime','ancoras']+sorted({e['tipo'] for e in effects}),
                semente=rng.randrange(2**31))
    info = dict(acao=beat.action, resposta=beat.response, ator=hero, efeito=beat.effect,
                enquadramento=kind,detalhe_ambiente=detail,recorte=kind not in ('corpo inteiro','detalhe da passada'),
                seletor_neural=all(a[1].sinais[1]['neural'] for a in parts),
                impulso_isolado=bool(dash and len({p['celula'] for p in layers[0]['poses']})==1),
                close=beat.close, quadro_impacto=hit if physical else None, inicio=start/FPS)
    return Plano.model_validate(plan).model_dump(mode='json',exclude_unset=True), info, events


def planejar(texto: str, segundos: float, formato: str, semente: int, perfil: str='livre') -> dict:
    """Compile, but do not render. Errors always precede creation of a film."""
    if not math.isfinite(segundos) or not 1 <= segundos <= 120 or formato not in _RATIOS:
        raise ValueError('DIRECAO_FORMATO: use 1 a 120 segundos em 16:9, 9:16 ou 1:1.')
    p = _norm(texto)
    rng = random.Random(semente)
    extras = []
    names, cast = _catalog(extras)
    import gestos_anime
    import expansao
    if expansao.pedido(p) and not (
            gestos_anime.pedido(p) and segundos<=5 and not re.search(_VERSUS+'|'+_FIGHT,p)):
        return expansao.encenar(p,names,cast,extras,segundos,formato,semente,perfil)
    if gestos_anime.pedido(p) and not re.search(_VERSUS+'|'+_FIGHT,p):
        return gestos_anime.solo(p,extras,round(segundos*FPS),semente)
    chosen, generic = _choose(p,names,cast)
    import sequencia_anime as seq
    if seq.solicitado(p):
        return seq.encenar(p,chosen,cast,extras,segundos,formato,semente)
    p,opening,requested=montagem.abertura(p,round(segundos*FPS))
    setting = ' '+p+' '
    for name in chosen:
        setting = setting.replace(' '+_norm(name)+' ',' ')
    row, tags = _scene(setting.strip())
    actors = [_Actor(name,cast[_norm(name)]) for name in chosen]
    notices = []
    for actor in actors:
        n = sum(a['distintas'] for a in actor.items)
        if n < 2:
            raise ValueError('DIRECAO_POSES: faltam desenhos de ação para '+actor.name+'.')
        if all(a['distintas']==1 for a in actor.items):
            notices.append(actor.name+' tem apenas poses avulsas. Movimento limitado entre cortes.')
    powers = _powers(p,actors,extras)
    intro=None
    if opening:
        intro=montagem.estabelecer(actors,row,tags,_RATIOS[formato],opening,semente,requested)
        if not intro:
            opening=0
            notices.append('Apresentação opcional omitida. Faltam guardas compatíveis com os pés apoiados.')
    timing=[]
    script = _score(p,actors,round(segundos*FPS)-opening,rng,perfil,powers,extras,timing)
    lessons=montagem.licoes_anime.exemplos([b for b,_,_ in script])
    plans,directions,cues = [],[],[]
    tracks = list(_repertoire('movimento')) if any(b.close for b,_,_ in script) else []
    used = set()
    signatures = set()
    phases=[beat.fase or beat.action for beat,_,_ in script]
    framing='americano'
    if any(_has(p,w) for w in montagem.ABERTOS):
        framing='inteiro'
    if any(_has(p,w) for w in ('sem mostrar os pes','sem pes','sem mostrar pes','hide feet','no feet')):
        framing='sem_pes'
    used_faces=set()
    for j,(beat,start,frames) in enumerate(script):
        hint=rede_plano.sugerir(f.HOME,phases[j],phases[j-1] if j else '',
                                phases[j+1] if j+1<len(script) else '')
        face=(beat.role,beat.fase)
        selo=beat.fase=='carga' and (beat.leitura=='gesto' or j>0 and phases[j-1]=='preparo')
        reserve=beat.fase=='reacao' and not beat.leitura and any(
            later.role==beat.role and later.leitura=='resposta' for later,_,_ in script[j+1:])
        plan,direction,events = _shot(beat,start+opening,frames,actors,row,tags,_RATIOS[formato],rng,j,powers,
                                      extras if face not in used_faces and not reserve else (),hint,framing,selo)
        seq.conduzir(plan,direction,beat,start+opening,frames,actors,extras,powers,row,tags,_RATIOS[formato],p)
        direction.update(fase=phases[j],rede=hint,ritmo=timing[j],licao=lessons[j])
        if beat.leitura=='resposta' and direction.get('interpretacao') and plans:
            _reflexo(plan,plans[-1],beat.role,frames)
        if direction.get('impulso_isolado'):
            notices.append('Plano '+str(j+1+bool(intro))+': uma única pose inclinada. Impulso curto, sem ciclo completo de corrida.')
        if direction.get('inserto'):
            used_faces.add(face)
        elif framing!='inteiro' and beat.fase in ('ataque','reacao','olhar','ativacao'):
            notices.append('Plano '+str(j+1+bool(intro))+': sem tira facial inédita. Usado gesto corporal de '+direction['ator']+'.')
        _study(plan,direction,tracks,used)
        if not direction.get('inserto'):
            _vary(plan,signatures)
        plans.append(plan)
        directions.append(direction)
        cues.extend(events)
    if intro:
        plans.insert(0,intro[0])
        directions.insert(0,intro[1])
    note = 'Elenco escolhido pelo acervo. ' if generic else ''
    summary = (note + ' e '.join(chosen)+' em '+row['nome']+
               f'. {len(plans)} tomadas em desenho 2D. '+
               ('apresentação → ' if intro else '')+
               ' → '.join((b.fase or b.action)+(f' ({b.effect})' if b.effect else '') for b,_,_ in script)+'.')
    if used:
        summary += f' Ritmo e deslocamento derivados de {len(used)} estudo(s) de movimento.'
    return dict(planos=plans,elenco=chosen,evento_fps=FPS,direcao=directions,avisos=notices,
                resumo=summary,cenario=row['nome'],eventos=sorted(cues,key=lambda c:c['segundo']))
