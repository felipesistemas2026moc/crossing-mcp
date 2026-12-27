"""Plan coverage from reviewed drawings. Preserve screen direction across hard cuts."""
import re
from dataclasses import replace
import ritmo_neural
import insercoes
import licoes_anime
from roteiro2d import Plano

ABERTOS=('corpo inteiro','plano aberto','plano geral','full body','wide shot')
FPS=24

def acompanhar_corrida(poses, camera, sentido):
    """Match a solo runner's world travel to the lens, leaving lead room.

    Only for a continuous lateral shot. Vertical acting and cel timing remain
    independent. Paired drawings never freeze the background.
    """
    if (sentido not in (-1,1) or len(camera)<2 or len(poses)<2
            or any(c.get('corte') for c in camera)):
        raise ValueError('CORRIDA: escolha um plano lateral contínuo.')
    z=camera[0]['zoom']
    start=poses[0]['segundo']
    duration=poses[-1]['segundo']-start
    if duration<=0 or z<=1.05:
        raise ValueError('CORRIDA: reserve duração e margem para acompanhar o corredor.')
    span=min(.5-.52/z,.23)
    def path(k):
        return .5+sentido*span*(2*(k['segundo']-start)/duration-1)
    for key in camera:
        key.update(centro=(path(key),key['centro'][1]),zoom=z,giro=0.,continuidade=True)
    for pose in poses:
        pose.update(centro=(path(pose)-sentido*.043/z,pose['centro'][1]),curva='linear')

def abertura(p,frames):
    """Reserve a self-contained establishing shot, never a blanket wide lens."""
    intro=r'\b(?:abra|abrir|comece|inicie|comecar|iniciar|abertura|inicio) (?:a cena )?(?:com |em |de )?(?:um |os dois em )?(?:plano aberto|plano geral|corpo inteiro)\b'
    explicit=bool(re.search(intro,p) or re.search(
        r'\b(plano de apresentacao|plano de estabelecimento|os dois parados|ambos parados|establishing shot)\b',p))
    action=re.sub(intro,' ',p)
    skip=re.search(r'\b(sem abertura|sem mostrar (?:os )?pes|sem pes|hide feet|no feet|apenas no contato|so no contato|somente no contato|plano conjunto continuo|continuous two shot)\b',p)
    if skip:
        if explicit:
            raise ValueError('DIRECAO_ABERTURA: retire a apresentação ou a restrição ao plano conjunto de corpo inteiro.')
        return p,0,False
    if not explicit and (frames<9*FPS or re.search(
            r'\b(cortes rapidos|montagem rapida|quick cuts|fast cuts|rapid cuts|angulos|angles|comece|inicie|plano aberto|corpo inteiro|plano geral|wide shot|full body)\b',p)):
        return p,0,False
    if frames<5*FPS:
        raise ValueError('DIRECAO_ABERTURA: reserve ao menos 5 segundos para a apresentação seguida da ação.')
    return ' '.join(action.split()),min(48,max(24,frames-7*FPS)),explicit


def _guarda(actor):
    # Do not mistake a running foot or an airborne kick for a neutral stance.
    choices=[]
    for i,tags in enumerate(actor.tags):
        if not set(tags.split()) & {'guarda','postura','stance','guard','idle'}:
            continue
        sheet=actor.sheet(actor.items[i])
        for cell in sheet.cells:
            sig=sheet.sinais[cell.index]
            x,y,w,h=cell.box
            if h<.42 or sig['apoio'][1]<y+h*.91 or sig['cabeca'][1]>y+h*.33:
                continue
            if sig['corrida']>.35 or sig['firme']<.6 or cell.ratio*w/h>1.12:
                continue
            # Prefer a grounded three-quarter pose over a frontal rest if
            # the head, torso and supporting foot point into the scene.
            lean=(sig['cabeca'][0]-cell.foot[0])*cell.ratio/h
            score=sig['firme']-.4*sig['corrida']+.22*h/sheet.base
            if abs(lean)>.28 and sig['cabeca'][1]<y+.19*h:score+=.18
            choices.append((score,sheet,cell))
    return max(choices,key=lambda k:k[0])[1:] if choices else None


def estabelecer(actors,row,tags,aspect,n,seed,explicit):
    """Block two stable silhouettes, then pan the lens. Soles stay in world space."""
    pair=[_guarda(a) for a in actors]
    if not all(pair):
        if explicit:
            missing=', '.join(a.name for a,g in zip(actors,pair) if not g)
            raise ValueError('DIRECAO_GUARDA: falta uma pose de corpo inteiro com apoio para '+missing+'.')
        return None
    # Infer a common height in world coordinates, including for portrait
    # delivery. Leave overscan at both ends of the pan and air between tips.
    span=max(c.box[2]*c.ratio/c.box[3] for _,c in pair)
    height=min(.58,aspect*.339/span)
    floor=.874
    separation=max(.18,.032+.5*span*height/aspect)
    layers=[]
    for i,((sheet,c),actor) in enumerate(zip(pair,actors)):
        x,y,w,h=c.box
        sig=sheet.sinais[c.index]
        aim=(.5+(-separation if not i else separation),floor)
        pose=dict(segundo=0,celula=c.index,pivo=(x+w*.5,c.foot[1]),centro=aim,
                  altura=height/h,curva='segurar',giro=0,sombra=.69,chao=floor,acao='guarda_sustentada',
                  ancoras=dict(apoio=c.foot,cabeca=sig['cabeca'],foco=(x+w*.5,y+h*.4)))
        layers.append(dict(nome=actor.name,papel='ator',imagem=sheet.src,sha256=sheet.sha,
                           grade=sheet.grade,espelhar=sheet.left!=bool(i),poses=[pose]))
    water=bool(tags & {'rio','cachoeira','lago','mar','agua'}) and not tags & {'ponte','rua','beira','margem','porto'}
    forest=bool(tags & {'floresta','bambu','arvores'})
    terrain=('cachoeira' if 'cachoeira' in tags else 'agua') if water else 'terra'
    ambient=dict(terreno=terrain,vento=.48,luz=.35,folhas=.35 if forest else 0,
                 vegetacao_ate=.51 if forest else 0,reflexo=.63 if water else 0)
    pan=.038 if aspect>1. else .031
    camera=[dict(segundo=t/FPS,centro=(.5+dx,.50),zoom=1.12,giro=0,continuidade=False)
            for t,dx in ((0,-pan),(n-1,pan))]
    plan=Plano.model_validate(dict(tipo='anime',duracao=n/FPS,fundo=row['imagem'],camera=camera,
         camadas=layers,ambiente_anime=ambient,semente=seed,
         exigencias=['desenho','ambiente_anime','ancoras','sombra']))
    info=dict(acao='guarda',fase='apresentacao',ator=actors[0].name,resposta='guarda',efeito='',
              enquadramento='corpo inteiro',close=False,quadro_impacto=None,inicio=0,
              seletor_neural=all(s.sinais[c.index]['neural'] for s,c in pair),
              interpretacao=dict(intencao='Em guarda, pés plantados e câmera lateral',exposicoes=[n]),
              licao=dict(exemplo='apresentacao',referencia_24fps=n,
                         objetivo='Estabelecer distância e direção antes de aproximar a câmera.'))
    return plan.model_dump(mode='json',exclude_unset=True),info

def encontrar(extras,nome,fase):
    kind='guarda' if fase=='guarda_multi' else 'selo'
    count=3 if kind=='guarda' else 2
    for item in extras:
        if item['categoria']!='ator' or item['distintas']!=count or list(item['grade'])!=[count,1]:
            continue
        tags={t.casefold() for t in item['etiquetas']}
        if not {'multiangulo:'+kind,'ator:'+nome.casefold()}<=tags:continue
        sides={t.split(':')[3] for t in tags if re.fullmatch(
            r'vista:[123]:(frente|tres_quartos|perfil|detalhe):(neutro|direita|esquerda)',t)}
        names=['frente','tres_quartos','perfil'] if count==3 else ['frente','detalhe']
        if all(any(f'vista:{i}:{label}:{side}' in tags for side in sides)
               for i,label in enumerate(names,1)):
            if count==2 and not all(any(t.startswith(f'mao:{i}:') for t in tags) for i in (1,2)):
                continue
            return item

def encadear(script,frames,actors,extras,beat,p):
    """Turn anticipation and hand preparation into motivated, optional coverage."""
    out=list(script)
    multi=bool(re.search(r'\b(dois|tres|2|3|varios|multiple|two|three) (angulos|vistas|angles)\b',p))
    room=frames-13*len(out)
    opening=out[0].role
    # React to the first runner from the opposite side of the line.
    guard=next((r for r in (1-opening,opening)
                if encontrar(extras,actors[r].name,'guarda_multi')),None)
    if multi and (guard is None or room<14):
        raise ValueError('DIRECAO_VISTAS: reserve mais tempo e registre guarda frontal, três quartos e perfil para o elenco.')
    if guard is not None and room>=14 and (frames>=96 or multi):
        out.insert(0,beat('guarda',guard,'',weight=.66,fase='guarda_multi'))
        room-=14
    for i,b in enumerate(out):
        if b.fase=='carga' and room>=12 and encontrar(extras,actors[b.role].name,'selo'):
            # Read the physical preparation before cutting in to the seal.
            # Move the named charge to the registered hand insert exactly once.
            out[i:i+1]=[beat('tecnica',b.role,'',weight=.52,fase='preparo'),
                        beat(b.action,b.role,'',b.effect,.62,'carga')]
            break
    # An eye line reads before the approach. Avoid consecutive eye and face
    # inserts of the same actor right after a collision.
    for i,b in enumerate(out):
        if i and b.fase=='olhar' and i+1<len(out) and out[i+1].fase in ('ataque','selo','carga'):
            out.insert(0,out.pop(i))
            break
    if multi or re.search(r'\b(cortes rapidos|montagem rapida|fast cuts|quick cuts|rapid cuts)\b',p):
        return out
    return _interpretar(out,frames,actors,extras,beat,p)


def _interpretar(out,frames,actors,extras,beat,p):
    """Spend the cut budget on a change of intention, not more coverage."""
    i=next((i for i,b in enumerate(out) if b.fase=='ataque'),None)
    if i is None or frames<4*FPS:
        return out
    owner=out[i].role
    if not insercoes.buscar(extras,actors[owner].name,'expressao'):
        return out
    j=i+1
    if j<len(out) and out[j].fase=='preparo':
        j+=1
    if j>=len(out) or out[j].fase!='carga' or out[j].role!=owner:
        return out
    hand=encontrar(extras,actors[owner].name,'selo')
    phrase=[replace(out[i],leitura='decisao'),replace(out[j],leitura='gesto' if hand else 'energia')]
    tail=list(out[j+1:])
    if tail and tail[0].fase=='lancamento' and tail[0].role==owner:
        launch=tail.pop(0)
        if tail and tail[0].fase=='reacao' and tail[0].role!=owner:
            phrase.append(replace(tail.pop(0),leitura='resposta'))
        elif insercoes.buscar(extras,actors[1-owner].name,'expressao'):
            phrase.append(beat('guarda',1-owner,'',fase='reacao',leitura='resposta'))
        phrase.append(replace(launch,leitura='soltura'))
        if tail and tail[0].fase=='choque' and tail[0].eco==launch.effect:
            phrase.append(replace(tail.pop(0),leitura='encontro'))
    lead=list(out[:i])
    # Remove only automatic coverage. Never trim a named action, the payoff,
    # a requested run or a user's explicit eye insert to pay for this close-up.
    want=sum(licoes_anime.INTERPRETACAO[b.leitura].duracao for b in phrase)
    for phase,request in (('guarda_multi',r'guarda|stance'),('olhar',r'olhar|olhos|eyes|gaze'),
                          ('avanco',r'passada|avanco|avancam|corrida|correndo|sprint|rush|running')):
        if want+16*(len(lead)+len(tail))>frames and not re.search(r'\b('+request+r')\b',p):
            lead=[b for b in lead if b.fase!=phase or b.effect or not b.close]
    if sum(_minimo(b) for b in lead+phrase+tail)>frames:
        return out
    if lead and not lead[-1].close and frames<=8*FPS:
        lead[-1]=replace(lead[-1],leitura='continuo')
    return lead+phrase+tail


def _minimo(b):
    return {'decisao':48,'gesto':24,'energia':12,'resposta':12,'soltura':16,
            'encontro':16}.get(b.leitura,16 if not b.close or b.effect else 14 if b.fase=='guarda_multi' else 12)


def _reservar(script,frames,floors):
    # First reserve the lower bound. Distribute spare frames up to the lesson
    # targets. Only the other actions share the remaining neural timing budget.
    fixed=[i for i,b in enumerate(script) if b.leitura in licoes_anime.INTERPRETACAO]
    if not fixed:
        return False
    for i,b in enumerate(script):
        floors[i]=_minimo(b)
    extra=[licoes_anime.INTERPRETACAO[script[i].leitura].duracao-floors[i] for i in fixed]
    available=min(frames-sum(floors),sum(extra))
    acc=0
    for i,amount in zip(fixed,extra):
        floors[i]+=round(available*(acc+amount)/sum(extra))-round(available*acc/sum(extra))
        acc+=amount
    return True

def tempos(script,frames,weights,actors,extras,home):
    labels=[]
    floors=[]
    used=set()
    for b in script:
        label=b.fase or b.action
        kind='olho' if label in ('olhar','ativacao') else 'expressao'
        face=(label in ('olhar','ativacao','ataque','reacao') and (label,b.role) not in used
              and insercoes.buscar(extras,actors[b.role].name,kind))
        if face:used.add((label,b.role))
        labels.append('expressao' if face and label=='ataque' else label)
        if label=='guarda_multi':floor=14
        elif face:floor=9
        elif not b.close and not b.effect:floor=16
        elif b.fase in ('lancamento','choque') or label=='tecnica' and b.effect.startswith('vfx '):floor=16
        else:floor=12
        floors.append(floor)
    protected=_reservar(script,frames,floors)
    if sum(floors)>frames:
        floors=[min(12,frames//len(script))]*len(script)
    learned=[]
    adjusted=[]
    for i,(label,w) in enumerate(zip(labels,weights)):
        h=ritmo_neural.sugerir(home,label,labels[i-1] if i else '',
                                labels[i+1] if i+1<len(labels) else '')
        learned.append(h)
        factor=h['fator'] if h else 1.
        if label in ('olhar','expressao','reacao','selo'):factor*=.69
        if label in ('carga','lancamento'):factor*=.74
        if label=='choque':factor*=.82
        # Assign more of the discretionary budget to actual actions.
        fixed=script[i].leitura in licoes_anime.INTERPRETACAO
        adjusted.append(0. if fixed else w*factor*(.8+.4*h['atividade'] if h else 1.))
    if protected and not any(adjusted):
        adjusted[-1]=1.
    free=frames-sum(floors)
    cuts=[0]
    for i in range(1,len(script)+1):
        cuts.append(sum(floors[:i])+round(free*sum(adjusted[:i])/sum(adjusted)))
    return licoes_anime.ajustar(cuts,floors,licoes_anime.exemplos(script)),learned

def _articular(item,poses,frames):
    # Only use landmarks measured on this specific drawing. The second view
    # keeps its own pivot, independently of the first camera and elbow rig.
    tag=next((t for t in item['etiquetas'] if t.startswith('rig_selo:')),None)
    if not tag or frames<12:
        return False
    try:
        x,tip,y,left,right=map(float,tag.split(':')[1:])
    except ValueError:
        return False
    if not (.05<=left<x-.22 and x+.22<right<=.95 and .2<=tip<y-.16 and y<.80):
        return False
    for i,p in enumerate(poses):
        dy=min(.093,(.925-y)*.42) if i==0 else 0.
        x0,y0=p['pivo']
        p['ancoras'].update(contato=(x0,y0+dy),selo_topo=(x,tip),
                            selo_esq=(left,y),selo_dir=(right,y),selo_alvo=(x,tip+dy))
    poses[0]['curva']='suave'
    poses[0]['acao']='subir mãos'
    poses.insert(1,dict(poses[1],segundo=(frames-4)/FPS,acao='firmar selo'))
    return True


def vistas(sheet,item,nome,beat,start,frames,aspect,row,tags,cam,seed):
    """Each angle must have its own drawing. Never orbit a flat image."""
    hand=beat.fase=='carga'
    sign=1-2*beat.role
    cuts=[0,round(frames*.5),frames] if hand else [0,round(.33*frames),round(.62*frames),frames]
    poses=[]
    camera=[]
    views=[]
    for i,(first,stop) in enumerate(zip(cuts,cuts[1:]),1):
        c=sheet.cells[i-1]
        _,_,name,direction=next(t.casefold().split(':') for t in item['etiquetas']
                                if t.casefold().startswith(f'vista:{i}:'))
        invert=direction!='neutro' and (direction=='esquerda')!=bool(beat.role)
        x,y,w,h=c.box
        if hand:
            pivot=sheet.hand[i]
            height=1.08 if i==1 else min(1.76,max(1.22,aspect))
            ax,ay=.5,.70 if i==1 else .155+height*(pivot[1]-y)
            zoom=1.06 if i==1 else 1.11
        else:
            # Register above the waist. This also supports a mix of bust and
            # full-body reference plates without inventing a lower body.
            bust=y+h>.99 and w/h>.67
            height=(1.10 if bust else 1.65)/h
            head=sheet.sinais[c.index]['cabeca'][0]
            pivot=(head if aspect<1.12 else x+w*.5,y)
            ax=.5-sign*(.012 if i==1 else .072)
            ay=.088
            zoom=(1.09,1.24,1.15)[i-1]
        # A fixed key in the world can read clearly during a lens move.
        # Only the follow-through of the guard moves across the second cut.
        hold=hand or i==1
        for k in (first,stop-1):
            u=int(k!=first)
            poses.append(dict(segundo=k/FPS,centro=[ax,ay] if hold else [ax+sign*(u-.5)*.017,ay-.012*u],
                          pivo=pivot,altura=height,celula=i,inverter_vista=invert,
                          ancoras={'contato':pivot,'foco':pivot} if hand else {'contato':pivot},
                          curva='segurar' if u or hold else 'linear',
                          acao=name+(' saída' if u else ' entrada')))
            travel=(.034+.022*cam) if hold else (.016+.015*cam)
            pad=.505/zoom
            align=.5 if hand else .36
            aim=align+(.035*(u-.5) if hand else 0)
            camera.append(dict(segundo=k/FPS,centro=[max(pad,min(1-pad,.5-(u-.5)*sign*travel)),
                     max(pad,min(1-pad,aim))],zoom=zoom,corte=bool(first and not u),continuidade=True))
        views.append(dict(quadro=first,vista=name,desenho=i,quadros=stop-first,
                          pose_sustentada=hold))
    if hand and beat.leitura=='gesto' and _articular(item,poses,cuts[1]):
        views[0].update(pose_sustentada=False,movimento='elevação das mãos',fim_gesto=cuts[1]-4)
    water=bool(tags & {'rio','cachoeira','lago','mar','agua'}) and not tags & {'ponte','rua','beira','margem','porto'}
    terrain=('cachoeira' if 'cachoeira' in tags else 'agua') if water else 'terra'
    p=dict(tipo='anime',duracao=frames/FPS,fundo=row['imagem'],camera=camera,
        camadas=[dict(nome=nome,papel='ator',imagem=sheet.src,sha256=sheet.sha,
                     grade=sheet.grade,poses=poses)],ambiente_anime=dict(terreno=terrain,fase=start/FPS,
                     profundidade=.40,vento=.42,luz=.27,reflexo=.55 if water else 0,folhas=.34 if 'floresta' in tags else 0),
        semente=seed,exigencias=['desenho','ambiente_anime'])
    info=dict(acao=beat.action,ator=nome,resposta='',close=True,inserto=True,efeito='',
        inicio=start/FPS,recorte=True,vistas=views,enquadramento='selo e detalhe das mãos' if hand else
        'guarda em três ângulos',quadro_impacto=None)
    return Plano.model_validate(p).model_dump(mode='json',exclude_unset=True),info,[
        dict(tipo='ar',segundo=(start+cuts[-2])/FPS,x=.5-sign*.06)]
