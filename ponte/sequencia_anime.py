"""Actor-bound inserts and continuous action in the automatic 2D director.

All asset selection is in the caller's library. A palm has six registered cels
(fist, opening, empty, cupped, pronating, extended) with palm UVs. Never pass
a projectile through a cut by guessing the hand from the centre of the actor.
"""
import math
import re
import gestos_anime as ga
from roteiro2d import Plano

FPS=24
POWER='vfx rasengan'

def solicitado(p):
    return bool(re.search(r'\b(agua|rio|cachoeira|lago)\b',p) and
                re.search(r'\b(passos?|pisando|caminha\w*|andando)\b',p) and
                re.search(r'\b(clones?|rasenshuriken|rasen shuriken)\b',p))

def _require(ok,what):
    if not ok:raise ValueError('DIRECAO_GESTO: '+what)

def _find(actor,extra,tag,required=True):
    for a in list(actor.items)+list(extra):
        tags=[t.casefold() for t in a['etiquetas']]
        if a['categoria']!='ator' or 'ator:'+actor.name.casefold() not in tags:continue
        for t in tags:
            if t==tag or t.startswith(tag+':'):
                return a,t[len(tag):].strip(':').split(':')
    if required:_require(False,'falta '+tag+' de '+actor.name+'.')
    return None,None

def _cam(k,x,y,z):
    pad=.501/z
    return dict(segundo=k/FPS,centro=[max(pad,min(1-pad,v)) for v in (x,y)],zoom=z,continuidade=True)

def _pose(k,i,pivot,center,height,anchors=None,**kw):
    return dict(segundo=k/FPS,celula=i,pivo=pivot,altura=height,centro=center,ancoras=anchors or {},**kw)

def _layer(name,s,poses,**kw):
    return dict(nome=name,papel='ator',imagem=s.src,sha256=s.sha,grade=s.grade,poses=poses,**kw)

def _fx(kind,a,b,r,name=None,**kw):
    if name:kw.update(seguir=name,ancora='contato')
    return dict(tipo=kind,inicio=a/FPS,fim=b/FPS,raio=r,**kw)

def _stage(row,tags,n,start,seed,layers,cam,fx,**kw):
    water=bool(tags & {'rio','lago','mar','agua','cachoeira'}) and not tags & {'margem','ponte','rua','porto'}
    terrain=('cachoeira' if 'cachoeira' in tags else 'agua') if water else 'terra'
    return dict(tipo='anime',fundo=row['imagem'],duracao=n/FPS,camera=cam,camadas=layers,efeitos=fx,
        ambiente_anime=dict(fase=start/FPS,terreno=terrain,vento=.48,luz=.29,reflexo=.62 if water else 0,
        linha_agua=.735,profundidade=.37,folhas=.35 if 'floresta' in tags else 0),
        semente=seed,exigencias=['desenho','ambiente_anime'],**kw)

def palma(actor,s,row,tags,aspect,start,n,seed,stage='abrir',flip=False):
    _require(set(range(1,7))<=s.hand.keys() and len(s.cells)>=6,'faltam poses ou marcas de palma de '+actor.name+'.')
    # Ratio-independent radius. The sleeve should exit through the bottom left.
    final=n-1
    origin=actor.name
    facing=-1 if flip else 1
    def x(u):return .5+facing*(u-.5)*min(1,aspect)
    def at(u):return round(final*u)
    if stage=='abrir':
        cues=[(0,1,.39,.65,-12),(.14,1,.42,.56,-7),(.22,2,.445,.535,-5),
              (.31,3,.48,.51,-4),(.42,3,.49,.495,1),(.51,4,.5,.47,3),(1,4,.53,.435,0)]
        fx=[_fx('condensacao',at(.435),n,.156,origin,intensidade=.82)]
    elif stage=='vento':
        cues=[(0,3,.47,.53,-8),(.23,4,.49,.5,2),(.71,4,.535,.45,6),(1,4,.50,.44,-5)]
        fx=[_fx('vento_cortante',0,n,.14,origin,intensidade=.84)]
    else:
        cues=[(0,4,.39,.53,-13),(.16,4,.343,.55,-17),(.26,5,.45,.49,-7),
              (.42,6,.61,.424,4),(.56,6,.64,.41,7),(1,6,.601,.46,2)]
        fx=[_fx('projecao',0,n,.149,origin,destino=[1.2 if not flip else -.2,.29],intensidade=.82),
            _fx('tracos_rapidos',at(.29),at(.82),.1,intensidade=.47)]
    poses=[]
    for u,i,cx,cy,roll in cues:
        uv=s.hand[i]
        # Place the optical centre just above the skin. Foreground knuckles
        # mask the halo while the palm still receives the reflected light.
        tip,thumb={4:((.746,.446),(.48,.27)),5:((.77,.5),(.31,.43)),
                   6:((.82,.52),(.28,.45))}.get(i,((.84,.45),(.32,.33)))
        center=(uv[0]+.016,uv[1]+.01)
        poses.append(_pose(at(u),i,uv,(x(cx),cy),1.41 if i!=6 else 1.49,
            dict(contato=center,frente_dedo=tip,frente_polegar=thumb),giro=roll*facing,curva='linear'))
    z=1.38 if aspect>1.2 else 1.08
    return _stage(row,tags,n,start,seed,[_layer(origin,s,poses,espelhar=flip)],
                  [_cam(0,x(.46),.536,z),_cam(final,x(.54),.43,z)],fx)

def conduzir(plan,info,beat,start,n,actors,extra,powers,row,tags,aspect,p=''):
    # This path also applies outside the scripted water sequence.
    layers=plan['camadas']
    focus=[c for c in layers if c.get('papel')=='efeito' and c.get('pai') and c.get('encaixe')=='foco']
    if focus:
        # Keep the character's silhouette above full-body auras.
        layers[:]=focus+[c for c in layers if c not in focus]
    if beat.close and beat.fase=='carga' and n>=12:
        # Use a reviewed drawn insert, including its own light and contact.
        # No luminous overlay on top of the already painted energy.
        actor=actors[beat.role]
        names=([beat.effect[4:]] if beat.effect.startswith('vfx ') else
               [name for name in ('chidori','amaterasu','katon') if name in p.split()])
        match=[a for tech in names for a in ga.candidatos(extra,actor.name,tech)]
        if len(match)==1:
            shot,views=ga.plano(match[0],actor.name,n,plan.get('semente',0),True)
            plan.clear()
            plan.update(shot)
            info.update(inserto=True,recorte=True,enquadramento=views[0]['vista'],vistas=views,
                        interpretacao=dict(gesto=match[0]['atlas'],luz_integrada=True))
            return
    if POWER not in powers or POWER not in (beat.effect,beat.eco):return
    role,item,anchor=powers[POWER]
    actor=actors[role]
    layer=next((c for c in layers if c['nome']=='VFX '+item['atlas'] and c.get('pai')==actor.name),None)
    if not layer:return
    art,_=_find(actor,extra,'multiangulo:palma',False)
    if art and n>=12 and beat.close and beat.leitura=='gesto' and beat.effect==POWER:
        shot=palma(actor,actor.sheet(art),row,tags,aspect,start,n,plan.get('semente',0),flip=bool(role))
        plan.clear()
        plan.update(shot)
        info.update(inserto=True,recorte=True,enquadramento='palma em três quartos',vistas=[],
                    interpretacao=dict(palma_vazia=True,inicio_carga=round(.435*(n-1))))
        return
    if anchor!='contato':return
    actor_layer=next((c for c in layers if c['nome']==actor.name),None)
    if not actor_layer:return
    t0=round(actor_layer['poses'][0]['segundo']*FPS)
    if t0>=n:return
    layers.remove(layer)
    charge=beat.fase=='carga'
    plan.setdefault('efeitos',[]).append(_fx('condensacao' if charge else 'nucleo',t0,n,
                                          .077*min(1,aspect),actor.name,intensidade=.79))

def _steps(actor,extra,row,tags,aspect,start,n,seed):
    item,indices=_find(actor,extra,'passo_perfil')
    s=actor.sheet(item)
    first,passing,stop,lift,back=map(int,indices)
    poses,cam,fx,cues=[],[],[],[]
    h=.75
    z=3.67
    ground=.862
    def at(u):return round((n-1)*u)
    def advance(k,i,foot):
        c=s.cells[i-1]
        x=foot-(c.foot[0]-.5)*h*c.ratio/aspect
        poses.append(_pose(k,i,(.5,c.foot[1]),(x,ground),h,{'apoio':c.foot},
                           curva='segurar',acao='passada '+str(k),chao=ground,sombra=.48))
        return x
    def touch(k,x):
        fx.append(_fx('passo_agua',k,min(n,k+21),.126,origem=(x,ground),intensidade=.97))
        cues.append(dict(tipo='passo',segundo=(k+start)/FPS,x=x))
    stride=(s.cells[first-1].foot[0]-s.cells[back-1].foot[0])*h/aspect
    _require(.065<stride<.24,'passada sem apoio calibrado.')
    for j in range(3):
        a=.15*j
        foot=.322+stride*j
        k=at(a)
        x=advance(k,first,foot)
        cam.append(_cam(k,x+.012,.809,z))
        touch(k,foot)
        advance(at(a+.054),passing,foot)
        advance(at(a+.104),back,foot)
    last=at(.45)
    foot=.322+stride*3
    x=advance(last,first,foot)
    cam.extend([_cam(last,x+.012,.809,z),_cam(at(.52),x+.015,.809,z),
                _cam(at(.91),x+.03,.232,z),_cam(n-1,x+.034,.225,z)])
    touch(last,foot)
    return _stage(row,tags,n,start,seed,[_layer(actor.name,s,poses)],cam,fx,repetir_acao=True),cues

def _assist(actor,extra,row,tags,start,n,seed):
    one,_=_find(actor,extra,'multiangulo:investida')
    two,parts=_find(actor,extra,'assistente')
    s,assist=actor.sheet(one),actor.sheet(two)
    first,last=map(int,parts[:2])
    tip=tuple(map(float,parts[2:]))
    _require(2 in s.hand and len(tip)==2,'marque a mão na investida e no assistente.')
    center=(.493,.48)
    # Preserve the charged pose on the reverse cut. Shoulder and off-hand
    # move independently while the arm holding the charge stays planted.
    lead=[]
    for k,b in ((0,0),(round(n*.4),.018),(round(n*.72),-.015),(n-1,.006)):
        mesh=[(.2,.31),(.4,.27),(.5,.15),(.60,.25),(.72,.30+b),(.79,.38+b),(.55,.52),(.35,.7)]
        lead.append(_pose(k,2,s.hand[2],center,1.18,dict(contato=s.hand[2],cabeca=s.sinais[2]['cabeca']),pontos=mesh))
    helper=[_pose(round(n*.255),first,(.5,.3),(.223,.503),1.02,curva='segurar'),
            _pose(round(n*.455),last,tip,(.406,.517),1.02),
            _pose(round(n*.69),last,tip,(.469,.47),1.02,giro=-4),
            _pose(n-1,last,tip,(.451,.492),1.02,giro=1)]
    fx=[_fx('sopro_clone',round(n*.17),round(n*.69),.435,origem=(.22,.48)),
        _fx('vento_cortante',0,n,.105,actor.name,intensidade=.62)]
    return _stage(row,tags,n,start,seed,[_layer(actor.name,s,lead),_layer('assistente',assist,helper)],
                  [_cam(0,.556,.42,1.15),_cam(round(n*.44),.472,.469,1.15),
                   _cam(n-1,.50,.436,1.19)],fx)

def _sprint(actor,extra,row,tags,start,n,seed):
    item,parts=_find(actor,extra,'disparo_perfil')
    s=actor.sheet(item)
    i=int(parts[0])
    u,v=map(float,parts[2:])
    keys,cam=[],[]
    for k in sorted(set(range(0,n,3))|{n-1}):
        f=k/(n-1)
        a=math.sin(f*math.tau*2.6)
        b=math.cos(f*math.tau*2.6)
        x=.359+.276*f
        # Drive opposite elbows and pelvis in counterphase. No fabricated
        # full-body foot cycle for a single side-view drawing.
        dy=.039*a
        mesh=[(.29,.19),(.4,.16),(.41,.295),(.31,.41-dy),(.23,.44-dy),(.57,.24),
              (.62,.28+dy),(.72,.32+dy),(.54,.49),(.43,.58+.024*b),(.71,.68-.02*b),(.68,.83)]
        keys.append(_pose(k,i,(.46,.34),(x-.055+.116*f,.50+.035*b),1.38,
                     dict(contato=(u,v+dy),cabeca=(.293,.16)),pontos=mesh,giro=2.6*a,curva='linear'))
        cam.append(_cam(k,x,.418+.01*b,1.45))
    from montagem_anime import acompanhar_corrida
    acompanhar_corrida(keys,cam,1)
    return _stage(row,tags,n,start,seed,[_layer(actor.name,s,keys,espelhar=parts[1]=='esquerda')],
            cam,[_fx('tracos_rapidos',0,n,.1,intensidade=.71),_fx('vento_cortante',0,n,.09,actor.name,intensidade=.88)])

# Lengths in 24 fps reference frames. Quantize absolute boundaries once.
TIMING=(98,34,30,43,60,36,40,31,36)

def tempos(n):
    start=0
    for j,w in enumerate(TIMING):
        end=round(n*sum(TIMING[:j+1])/sum(TIMING))
        yield start,end-start
        start=end

def encenar(p,chosen,cast,extra,seconds,fmt,seed):
    import diretor_auto as d
    import montagem_anime as m
    import insercoes,atlas
    _require(fmt=='16:9' and 15<=seconds<=20,'a sequência da água precisa de 15 a 20 s em 16:9.')
    _require(len(chosen)==2,'indique dois atores para este arco.')
    setting=' '+p+' '
    actors=[]
    for name in chosen:
        setting=setting.replace(' '+d._norm(name)+' ',' ')
        actors.append(d._Actor(name,cast[d._norm(name)]))
    row,tags=d._scene(' '.join(setting.split()))
    _require(tags & {'agua','lago','rio','cachoeira'} and not tags & {'ponte','margem','rua','porto'},
             'selecione um cenário com superfície de água.')
    _require(re.search(r'\brasengan\b|\brasen ?shuriken\b',p) and 'clone' in p and 'corr' in p and
             not re.search(r'\b(sem clone|sem rasengan|sem correr|sem lancar|sem lancamento)\b',p),
             'esta sequência combina Rasengan, clone, corrida e lançamento. Reveja as ações.')
    powers=d._powers(p+' rasengan',actors,extra)
    _require(set(powers)=={POWER},'confirme a técnica e o elenco para a sequência da água.')
    i=powers[POWER][0]
    hero,other=actors[i],actors[1-i]
    face=insercoes.buscar(extra,other.name,'expressao')
    seal=m.encontrar(extra,hero.name,'selo')
    guard=m.encontrar(extra,other.name,'guarda_multi')
    _require(face and seal and guard,'confira expressão, selo e guarda antes da montagem.')
    hands=hero.sheet(_find(hero,extra,'multiangulo:palma')[0])
    import correcoes
    run=correcoes.buscar(extra,'impulso',hero.name,other.name,row['nome'])
    arc=correcoes.buscar(extra,'arco',hero.name,other.name,row['nome'])
    aspect=d._RATIOS[fmt]
    plans,info,sounds=[],[],[]
    slots=iter(tempos(round(seconds*FPS)))
    def take():
        a,b=next(slots)
        return a,b,(seed+len(plans))%(2**31)
    def emit(plan,actor,phase,frame,lesson,effect='',**kw):
        plans.append(Plano.model_validate(plan).model_dump(mode='json',exclude_unset=True))
        info.append(dict(acao=phase,fase=phase,ator=actor.name,efeito=effect,close=phase!='clone',resposta='',
                         inicio=t/FPS,quadro_impacto=None,recorte=True,inserto=True,enquadramento=frame,
                         licao=dict(exemplo=phase,referencia_24fps=TIMING[len(plans)-1],objetivo=lesson),**kw))
    def sound(kind,f,x):
        sounds.append(dict(tipo=kind,segundo=(t+round(f*n))/FPS,x=x))
    t,n,r=take()
    pl,cues=_steps(hero,extra,row,tags,aspect,t,n,r)
    sounds.extend(cues)
    emit(pl,hero,'chegada','pés até rosto','Plantar a sola antes de elevar a câmera. Seguir o corpo sem recuar.')
    t,n,r=take()
    rec=atlas.consultar_atlas(atlas=face['atlas'])
    close=dict(nome=other.name,papel='plano',imagem=rec['fonte'],sha256=rec['sha256'],grade=rec['grade'],
               poses=[dict(segundo=0,celula=2,altura=1,curva='segurar'),dict(segundo=round(.73*n)/FPS,celula=3,altura=1)])
    pl=dict(tipo='anime',duracao=n/FPS,camadas=[close],camera=[_cam(0,.52,.54,1.14),_cam(n-1,.47,.53,1.14)],semente=r)
    emit(pl,other,'vigilia','olhar fechado','Entrar já concentrado e sustentar a expressão antes de tensionar o olhar.')
    t,n,r=take()
    beat=d._Beat('tecnica',0,'',POWER,fase='carga',leitura='gesto')
    sign=ga.candidatos(extra,hero.name,'clone das sombras')
    if sign:
        pl,views=ga.plano(sign[0],hero.name,n,r,True)
        sound('ar',.36,.49)
    else:
        pl,detail,cues=m.vistas(hero.sheet(seal),seal,hero.name,beat,t,n,aspect,row,tags,.54,r)
        sounds.extend(cues)
        views=detail['vistas']
    emit(pl,hero,'selo','busto e dedos','Elevar as mãos e cortar no mesmo gesto. Manter os dedos livres de luz.',vistas=views)
    t,n,r=take()
    ready=ga.candidatos(extra,hero.name,'rasengan')
    if ready:
        pl,views=ga.plano(ready[0],hero.name,n,r,True)
        onset=round(pl['camadas'][0]['poses'][2]['segundo']*FPS)
    else:
        pl=palma(hero,hands,row,tags,aspect,t,n,r)
        views=[]
        onset=round(.435*(n-1))
    sound('poder',onset/n,.46)
    emit(pl,hero,'carga','palma em três quartos','Abrir a mão vazia antes de condensar. Separar brilho e dedos.',POWER,
         vistas=views,interpretacao=dict(palma_vazia=True,inicio_carga=onset,luz_integrada=bool(ready)))
    t,n,r=take()
    sound('ar',.21,.24)
    pl=correcoes.plano(arc,'clone',n,r,hero.name) if arc else _assist(hero,extra,row,tags,t,n,r)
    emit(pl,hero,'clone','duas mãos convergem','Mostrar o assistente só no encontro com a técnica.',POWER)
    t,n,r=take()
    wind=ga.candidatos(extra,hero.name,'rasenshuriken')
    if wind:
        pl,views=ga.plano(wind[0],hero.name,n,r,True,skip=2)
    else:
        pl=palma(hero,hands,row,tags,aspect,t,n,r,'vento')
        views=[]
    sound('poder',.33,.55)
    emit(pl,hero,'vento','detalhe das lâminas','Ler as lâminas num plano inclinado mantendo o núcleo na palma.','vento_cortante',vistas=views)
    t,n,r=take()
    pl=correcoes.corrida(run,n,r,hero.name,row,tags,t) if run else _sprint(hero,extra,row,tags,t,n,r)
    sound('ar',.1,.35)
    emit(pl,hero,'arrancada','perfil acima do joelho','Contrapor os braços. Manter a mão armada atrás do rosto.','vento_cortante')
    t,n,r=take()
    if run:info[-1]['correcao']=correcoes.registro(run,'arrancada')
    pl=correcoes.plano(arc,'lancamento',n,r,hero.name) if arc else palma(hero,hands,row,tags,aspect,t,n,r,'soltar')
    sound('ar',.46,.72)
    emit(pl,hero,'lancamento','escorço do braço','Concluir a extensão antes de liberar o projétil. Deixar a mão sair do brilho.',
         'projecao',interpretacao=dict(extensao=round(.42*(n-1)),soltura=math.ceil(.46*n)))
    t,n,r=take()
    g=other.sheet(guard)
    poses=[_pose(k,j,(.48,.32),pos,1.18,curva='segurar') for k,j,pos in
           [(0,2,(.57,.401)),(round(n*.4),3,(.595,.398))]]
    pl=_stage(row,tags,n,t,r,[_layer(other.name,g,poses)],[_cam(0,.51,.41,1.29),_cam(n-1,.47,.39,1.29)],
              [_fx('luz_indireta',0,n,.49,origem=(.22,.52),cor='#51CFFF',intensidade=.95)])
    sound('ar',.4,.36)
    emit(pl,other,'defesa','guarda de perfil','Responder no contracampo pela direção do olhar e reflexo da luz.')
    if arc:
        plans[-1]=correcoes.plano(arc,'defesa',n,r,other.name)
        info[-1].update(enquadramento='guarda e onda na água',efeito='impacto na água')
        sounds.append(dict(tipo='impacto',x=.66,segundo=(t+round(.65*n))/FPS))
        for j in (4,7,8):
            info[j]['correcao']=correcoes.registro(arc,info[j]['fase'])
        # Preserve the original clock. Insert the drawing at the first contact
        # and shorten the walk by exactly that duration.
        duration=round(plans[0]['duracao']*FPS)
        prefix=round(.26*duration)
        plans[0],cues=_steps(hero,extra,row,tags,aspect,prefix,duration-prefix,seed)
        sounds=[c for c in sounds if c['segundo']>=duration/FPS]+cues
        sounds.append(dict(tipo='passo',segundo=round(prefix*.3)/FPS,x=.52))
        info[0]['inicio']=prefix/FPS
        plans.insert(0,correcoes.plano(arc,'passo',prefix,seed,hero.name))
        info.insert(0,dict(acao='passo',fase='passo',inicio=0,ator=hero.name,close=True,
                           enquadramento='entrada da sola na água',correcao=correcoes.registro(arc,'passo')))
    warnings=[] if run else ['Arrancada de perfil com uma pose articulada. Sem ciclo completo de corrida.']
    warnings.append('Profundidade por camadas 2D.' if arc else 'A defesa encerra a sequência antes do impacto.')
    return dict(planos=plans,direcao=info,elenco=chosen,cenario=row['nome'],evento_fps=FPS,
                resumo=' → '.join(k['fase'] for k in info)+'. '+row['nome']+'.',
                avisos=warnings,
                eventos=sorted(sounds,key=lambda k:k['segundo']))
