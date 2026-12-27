"""Compile an actor-specific domain sequence from private art and timing data."""
from pathlib import Path
import json
import re
import math
import numpy as np
import cv2 as cv
import estudo_tecnica as estudo

FPS=24
TERM=r'\b(?:expansao (?:de |do )?dominio|domain expansion|unlimited void|infinite void|vazio infinito|muryokusho)\b'
ESTILOS=('olhar','selo','abertura','reacao','fluxo','imersao')


def pedido(p):
    return bool(re.search(TERM,p))


def _check(ok,msg):
    if not ok:
        raise ValueError('DIRECAO_TECNICA: '+msg)


def duracoes(model,n):
    # Keep the hand readable and reserve a reaction before the environment changes.
    minima=[10,15,12,9,18,12]
    _check(n>=sum(minima),'reserve tempo para olhar, gesto, reação e ambiente.')
    weights=[]
    for label in ESTILOS:
        a,b=model['intervalos'][label]
        _check(24<=b-a<=480,'intervalo de estudo inválido.')
        weights.append(b-a)
    scale=(n-sum(minima))/sum(weights)
    offsets=[round(sum(weights[:i])*scale) for i in range(7)]
    return [m+b-a for m,a,b in zip(minima,offsets,offsets[1:])]


def _reference(home,key):
    _check(re.fullmatch('[0-9a-f]{16}',key),'atlas inválido.')
    file=Path(home)/'direcao'/'tecnicas'/key/estudo.ARQUIVO
    _check(file.is_file() and file.stat().st_size<256000,'falta o estudo privado associado ao gesto.')
    try:
        model=json.loads(file.read_text('utf8'))
        _check(model['atlas']==key and model['aprovado'] is True,'estudo sem validação.')
        return model,{k:estudo.curvas(model,k) for k in ESTILOS}
    except (KeyError,TypeError,ValueError,IndexError,OverflowError) as exc:
        raise ValueError('DIRECAO_TECNICA: confira as curvas e o atlas aprovados.') from exc


def _montar(rec,name,ids,n,focus,seed,drift):
    import gestos_anime as ga
    _check(len(ids)<=n and all(1<=i<=math.prod(rec['grade']) for i in ids),'faltam células do gesto.')
    # First two keys stage the action. The last pose holds through the cut.
    weights=[2]*(len(ids)-1)+[4]
    keys=ga.exposicao([('fase',ids,weights)],n)
    poses=[dict(segundo=k/FPS,altura=1,celula=i,curva='segurar',
                ancoras={'alvo_inserto':focus}) for k,i in keys]
    layer=dict(nome=name,papel='plano',imagem=rec['fonte'],grade=rec['grade'],sha256=rec['sha256'],poses=poses)
    camera=[dict(segundo=k/FPS,centro=[.5+dx,.5],zoom=z,continuidade=True)
            for k,dx,z in [(0,-drift,1.095),(n-1,drift,1.13)]]
    return dict(tipo='anime',duracao=n/FPS,camadas=[layer],camera=camera,semente=seed)


def encenar(p,names,cast,extra,seconds,fmt,seed,perfil):
    import diretor_auto as d
    import atlas
    import insercoes
    import gestos_anime as ga
    people=[name for key,name in names.items() if d._has(p,key)]
    duel=bool(re.search(d._FIGHT+'|'+d._VERSUS,p)) or len(people)>1
    if duel:
        people,generic=d._choose(p,names,cast)
        _check(not generic,'indique os dois atores.')
    _check(len(people)==(2 if duel else 1),'identifique o elenco da expansão.')
    _check(not re.search(r'\b(?:sem (?:a )?expansao|sem poderes|apenas corpo a corpo|no powers|without domain)\b',p)
           and perfil!='corporal','confirme o uso da técnica.')
    roles=[(who,row) for who in people for row in ga.candidatos(extra,who,'unlimited void')]
    _check(len(roles)==1,'a expansão requer um único ator com um gesto compatível.')
    hero,row=roles[0]
    other=next((a for a in people if a!=hero),None)
    if other:
        op=re.escape(d._norm(other))
        _check(not re.search(r'\b'+op+r' (?:usa|usando|faz|fazendo|ativa|ativa a|realiza|uses|casts) (?:a |sua )?'+TERM+
                             '|'+TERM+r' (?:de|do|da|by) '+op+r'\b',p),
               'o gesto disponível pertence ao outro ator.')
    _check(fmt=='16:9' and (7<=seconds<=24 if duel else 4<=seconds<=7),
           'use 16:9, 7 a 24 s para duelo ou 4 a 7 s para a técnica isolada.')
    model,curves=_reference(d.f.HOME,row['atlas'])
    rec=atlas.consultar_atlas(atlas=row['atlas'])
    _check(rec['sha256']==model.get('arte_sha256') and rec['grade']==[4,4],
           'o desenho mudou desde a revisão da coreografia.')
    def face(actor,kind):
        source=insercoes.buscar(extra,actor,kind)
        _check(source,'falta a vista '+kind+' de '+actor+'.')
        return atlas.consultar_atlas(atlas=source['atlas'])
    eye=face(hero,'olho')
    reaction=face(other,'expressao') if other else eye
    span=min(7,max(4,round(seconds*.55))) if duel else seconds
    lead=seconds-span
    if duel:
        # Only strip this action. Other unsupported powers must still fail preflight.
        setup=' '.join(re.sub(TERM,' ',p).split())
        data=d.planejar(setup,lead,fmt,seed,perfil)
        _check(set(data['elenco'])==set(people),'o elenco mudou no prólogo.')
        import correcoes
        revised=correcoes.buscar(extra,'contra-ataque',hero,other,data['cenario'])
        if (revised and perfil=='livre' and not re.search(
                r'\b(sem cortes|plano conjunto|espada|aereo|magia|outra tecnica|abertura)\b',p)
                and not any(x.get('efeito') for x in data['direcao'])):
            correcoes.confronto(data,revised,hero,other,lead,seed)
    else:
        data=dict(planos=[],direcao=[],elenco=[hero],avisos=[],eventos=[],evento_fps=FPS,
                  resumo='Expansão',cenario='Interior da expansão')
    # Reviewed exposure order for this atlas family. A full-figure reveal uses
    # the last cell after the hand sequence, never as an interchangeable attack.
    shots=[
        (hero,eye,[4,1,2],(.5,.5),'olho em foco','Abrir o olho antes do gesto.'),
        (hero,rec,[1,2,3,4,5,6,7],(.53,.32),'dedos cruzados','A luz começa no cruzamento.'),
        (hero,rec,[8,9,10],(.53,.32),'abertura da barreira','Levar o brilho da mão ao ambiente.'),
        (other or hero,reaction,[1,2,5] if other else [3,2],(.5,.40),'contraplano','Mostrar a resposta antes da imersão.'),
        (hero,rec,[11,12,13,14],(.53,.33),'linhas de fuga','Acelerar em profundidade.'),
        (hero,rec,[15,16],(.50,.35),'interior do domínio','Revelar o ator depois da luz.')]
    start=lead*FPS
    for j,(label,n,shot) in enumerate(zip(ESTILOS,duracoes(model,round(span*FPS)),shots)):
        who,art,ids,focus,view,reason=shot
        plan=_montar(art,who,ids,n,focus,(seed+start)%(2**31),.017*(-1)**j)
        fx=dict(tipo='campo_infinito',inicio=0,fim=n/FPS,origem=[.53,.4],quantidade=172,
                fase_campo=label,curva_campo=curves[label])
        plan.update(efeitos=[fx],exigencias=['plano','campo_infinito'])
        data['planos'].append(plan)
        data['direcao'].append(dict(acao=label,ator=who,close=True,efeito='campo_infinito',fase=label,
                inicio=start/FPS,enquadramento=view,licao=dict(exemplo=label,referencia_24fps=n,objetivo=reason),
                estudo_tecnica=dict(fase=label,curvas=model['avaliacao']['usar'],versao=model['versao'])))
        if label in ('selo','abertura','fluxo'):
            data['eventos'].append(dict(tipo='poder' if label=='abertura' else 'ar',x=.53,segundo=start/FPS))
        start+=n
    data['resumo']+=' • '+hero+' • '+' → '.join(ESTILOS)
    return data


def compor(img,e,o,u,particles):
    """Screen-space light spill, dispersing wave and a seeded star tunnel."""
    h,w=img.shape[:2]
    lane=np.asarray(e.curva_campo)
    f=u*(len(lane)-1)
    j=min(int(f),len(lane)-2)
    light,activity=lane[j]+(lane[j+1]-lane[j])*(f-j)
    # Integrate speed so that lower energy slows rays without reversing them.
    travel=.7*u+lane[:j,1].sum()/len(lane)+activity*(f-j)/len(lane)
    phase=e.fase_campo
    cx,cy=o
    if phase=='fluxo':
        cx=w*(.78-.45*u)
        cy=h*(.43+.12*math.sin(u*math.pi))
    elif phase=='imersao':
        cx,cy=w*.79,h*.33
    elif phase=='reacao':
        cx,cy=w*.09,h*.46
    # Compute smooth lighting at low resolution. Keep ink and fine sparks native.
    bw,bh=240,135
    y,x=np.ogrid[:bh,:bw]
    x=(x/bw-cx/w)*w/h
    y=y/bh-cy/h
    r=np.hypot(x,y)
    a=np.arctan2(y,x)
    pulse=math.sin(math.pi*u)
    intensity=(.52+.47*light+.26*activity)*e.intensidade
    if phase=='olhar':
        glow=np.exp(-18*r*r)*(.2+.8*u)*.36
    elif phase=='selo':
        glow=np.exp(-r*r/(.003+.044*u))*u*.55
    elif phase=='abertura':
        radius=.07+u*1.16
        front=r+.023*np.sin(6*a+u*6)+.012*np.cos(11*a-u*4)
        glow=.91*np.exp(-70*(front-radius)**2)+pulse*.22
    elif phase=='reacao':
        glow=.85*(1-u)**2*np.exp(-2*r*r)
    elif phase=='fluxo':
        glow=(.55+.42*np.sin(a*40+np.cos(19*a)+travel*5))*np.minimum(r,.75)*.44
    else:
        radius=.12+.023*math.sin(u*2.7)
        glow=.92*np.exp(-55*abs(r-radius))+.34*np.exp(-8*r*r)
        shadow=cv.resize(np.clip((radius-r)*100,0,1).astype('f'),(w,h))
        img[:]=np.uint8(img*(1-.91*shadow[:,:,None]))
    g=cv.resize(np.float32(np.minimum(glow*intensity,1)),(w,h))
    img[:]=np.uint8(img+(255-img)*g[:,:,None]*np.float32([.54,.82,1]))
    if phase in ('olhar','selo','reacao'):
        return
    ink=np.zeros_like(img)
    for angle,z,k,width,_ in particles:
        angle=angle*math.tau+.05*travel
        d=(z+travel*(.34+.45*k))%1
        dist=.02+1.24*d*d
        size=(.04+.52*k)*d if phase=='fluxo' else .025*d
        if phase=='imersao':
            dist=.15+(.91*z+.035*travel)%1
            size=.002*(1+k)
        px,py=math.cos(angle)*h,math.sin(angle)*h
        start=(round(cx+px*dist),round(cy+py*dist))
        end=(round(cx+px*(dist+size)),round(cy+py*(dist+size)))
        c=int(min(245,255*intensity*(.35+.65*k)*math.sin(math.pi*d)))
        cv.line(ink,start,end,(c*2//3,c*(2+int(2*width))//3,c),1+int(width>.93),cv.LINE_AA)
    cv.add(img,ink,dst=img)
