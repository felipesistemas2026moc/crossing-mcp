"""Direct a single continuous performance. All times refer to the original take."""
from math import atan2, degrees, sin, pi, asin
import json
import numpy as np
import filme as f


def salvar_elenco_3d(elenco):
    if not 1 <= len(elenco) <= 2:
        raise ValueError('Use um ou dois perfis, em ordem de atuação.')
    doc=dict(versao=1,elenco=[p.model_dump(mode='json') for p in elenco])
    raw=json.dumps(doc,allow_nan=False,ensure_ascii=False).encode()
    if len(raw)>262144:raise ValueError('Ficha acima de 256 KiB.')
    nome='elenco-'+f.uid()+'.json'
    with (f.pasta('gerados')/nome).open('xb') as out:out.write(raw)
    return dict(ficha='gerados/'+nome,elenco=doc['elenco'])


def elenco_validado(ficha,elenco):
    from elenco3d import Perfil
    if ficha is not None:
        if elenco is not None:raise ValueError('Use ficha ou elenco, um por vez.')
        path=f.recurso(ficha,('.json',))
        if path.stat().st_size>262144:raise ValueError('Ficha acima de 256 KiB.')
        doc=json.loads(path.read_bytes())
        if not isinstance(doc,dict) or doc.get('versao')!=1 or not isinstance(doc.get('elenco'),list):
            raise ValueError('Ficha de elenco inválida.')
        elenco=doc['elenco']
    if elenco is None:return None
    if not 1<=len(elenco)<=2:raise ValueError('Elenco inválido.')
    return [Perfil.model_validate(i).model_dump(mode='json') for i in elenco]


def ensaio(estilo):
    # Actor, action, response and a path on the ground. Facing is relative to the X axis.
    if estilo=='perseguicao':
        beats=[(.85,0,'corrida','recuo',-1.8,-1,12),(2.15,0,'salto','esquerda',.2,-1.2,18),
               (3.15,1,'giratorio','rolamento',1.2,-.5,-15),(4.1,0,'aereo','bloqueio',1.1,.4,-30),
               (5.2,1,'arremesso','queda',.35,.85,-42),(6.35,0,'mortal','direita',-.35,.15,2),
               (7.2,1,'tecnica','recuo',-.5,.0,16)]
    else:
        beats=[(.65,0,'direto','esquerda',-.48,-.15,0),(1.25,1,'cotovelada','bloqueio',-.3,.0,12),
               (2.15,0,'rasteira','rolamento',.22,.35,23),(3.15,1,'estrela','recuo',.68,-.2,36),
               (4.05,0,'uppercut','bloqueio',.8,-.5,22),(5.2,1,'voadora','queda',-.05,-.16,0)]
    return [dict(segundo=t,ator=i,acao=a,resposta=r,x=x,z=z,rumo=y) for t,i,a,r,x,z,y in beats]


def dirigir(data,modo,extras=()):
    """Choose shot sizes from the action, with camera clearance derived from the 3D joints."""
    from encenacao3d import Plano
    frames=data['quadros']
    fps=data['fps']
    dur=len(frames)/fps
    if (modo=='combate' and len(frames[0])==2 and fps>=12 and dur==10 and
            any(e.get('encenacao')=='emboscada' for e in data['eventos'])):
        import batidas3d
        return batidas3d.planos(data)
    ev=sorted([*data['eventos'],*extras],key=lambda e:e['segundo'])
    # Defer the cut until the anticipation, never cut on the contact frame.
    shots=[(0.,None)]
    for e in ev:
        t=round((e['segundo']-.34)*fps)/fps
        if t-shots[-1][0]>=.82 and dur-t>.45:
            shots.append((t,e))
    cuts=[]
    for i,(t,e) in enumerate(shots):
        end=shots[i+1][0] if i+1<len(shots) else dur
        parts=max(1,round((end-t)/2.3))
        cuts.extend((t+j*(end-t)/parts,e if j==0 else None) for j in range(parts))
    if modo=='orbita':cuts=[(i*dur/4,None) for i in range(4) if round(i*len(frames)/4)<len(frames)]
    # Keep a short contact insert on one side of the axis. Hold through
    # the strike and leave enough room afterwards to see the response.
    highlights={}
    if modo=='combate':
        shots={0.:None}
        last=-2.
        for e in ev:
            t=e['segundo']
            if not e.get('contato') or t-last<1.32 or t<.45 or t>dur-.47:continue
            begin,end=round((t-.24)*fps)/fps,round((t+.15)*fps)/fps
            shots[begin]=shots[end]=e
            highlights[begin]='contato'
            highlights[end]='consequencia'
            last=t
            if len(shots)>=95:break
        if highlights:
            cuts=list(shots.items())
            highlights[0.]='rasante'
    keys=[]
    choices=[]
    for i,(t,e) in enumerate(cuts):
        stop=cuts[i+1][0] if i+1<len(cuts) else dur
        a,b=round(t*fps),round(stop*fps)
        if b<=a:continue
        clip=frames[a:b]
        mid=clip[len(clip)//2]
        yaw=0.
        if len(mid)>1:
            dx,_,dz=np.subtract(mid[1]['pelvis'],mid[0]['pelvis'])
            yaw=degrees(atan2(-dz,dx))
        who=e['ator'] if e else 0
        action=str(e.get('acao','')) if e else ''
        high=action in ('voadora','mortal','aereo','salto','estrela')
        if not i:shot='abertura'
        elif modo=='orbita':shot='orbita'
        elif action in ('tecnica','ilusao') or (e and e in extras):shot='retrato'
        elif high:shot='baixo'
        elif action in ('arremesso','rasteira','queda'):shot='alto'
        else:shot=('travelling','ombro','alto','baixo','orbita')[i%5]
        if choices and shot==choices[-1]['plano'] and modo!='orbita':shot='travelling' if shot!='travelling' else 'alto'
        shot=highlights.get(t,shot)
        angle,arc,elev,lens={
            'rasante':(-57,23,-11,25),'contato':(-18,14,6,48),'consequencia':(24,23,12,29),
            'abertura':(-34,27,14,33),'travelling':(34,-28,5,44),'ombro':(-61,18,10,52),
            'alto':(49,-48,59,35),'baixo':(-32,38,-7,26),'orbita':(-52,98,13,32),
            'retrato':(68 if who==0 else -68,12,4,65)
        }[shot]
        if modo=='orbita':
            shot='orbita'
            angle,arc,elev,lens=360*t/dur,360*(stop-t)/dur,12,35
            yaw=0
        pts=np.asarray([[[*xyz] for p in row for xyz in p.values()] for row in clip])
        centers=np.array([np.mean([np.array(p['chest'])*.32+np.array(p['pelvis'])*.68 for p in row],axis=0) for row in clip])
        rel=pts-centers[:,None,:]
        height=max(abs(rel[:,:,1].min()),rel[:,:,1].max())+.18
        width=float(np.max(np.linalg.norm(rel[:,:,[0,2]],axis=2)))+.15
        dist=max(3.25,2*height*lens/20.25+.68,2*width*lens/36+.65)
        if shot=='alto':dist=max(dist,2.05*width*lens/20.25+.25)
        if shot=='abertura':dist*=1.12
        if shot=='ombro':dist*=.82
        if shot=='retrato':dist=2.15
        if dist>5.05:
            lens=max(15,5.05*lens/dist)
            dist=5.05
        if modo=='orbita':dist,lens=4.25,30
        if shot=='alto' and dist>4.1:
            lens=max(14,lens*4.1/dist)
            dist=4.1
        if shot=='baixo':
            # Aim at the torso during rolls and keep the lens clear of rocks
            # and foreground grasses even at the lowest point of a landing.
            elev=max(elev,degrees(asin(np.clip((.99-centers[:,1].min())/(dist*.92),-.9,.9))))
        if shot=='ombro':
            dist=min(dist,3.75)
            lens=min(40,lens)
        target=None
        if shot=='rasante':
            dist=min(4.2,dist)
            elev=degrees(asin(np.clip((.37-centers[:,1].min())/(dist*.92),-.6,.6)))
        elif shot=='contato':
            pt=np.asarray(e.get('ponto',()),float)
            if pt.shape==(3,) and np.isfinite(pt).all() and np.max(np.abs(pt))<999:
                target=tuple(pt)
                dist=2.47
        elif shot=='consequencia':
            lens=max(12,lens*.86)
        choices.append(dict(segundo=round(a/fps,5),plano=shot,ator=who,acao=action))
        for k in sorted(set([a,b-1])):
            u=(k-a)/max(b-a-1,1)
            keys.append(Plano(segundo=k/fps,alvo='mundo' if target else ('head' if shot=='retrato' else 'dupla'),
                 centro=target or (0.,1.,0.),ator=who,
                 distancia=min(199,dist*(1-.07*u*(modo!='orbita'))),azimute=(yaw+angle+arc*u+180)%360-180,
                 elevacao=elev+(2 if u and modo!='orbita' else 0),lente=lens,giro=0 if not i or modo=='orbita' else 2.2*sin(i*pi/2)*(1-u),
                 corte=bool(i and k==a and modo!='orbita')).model_dump())
    return dict(camera=keys,planos=choices,cortes=[q['segundo'] for q in keys if q['corte']])


def camera_real(w,h,t,actors,keys,eventos,impacto):
    import objetiva3d
    cam=objetiva3d.camera(w,h,t,actors,keys)
    if impacto:
        for event in eventos:
            age=t-event['segundo']
            if event.get('contato') and 0<=age<.17:
                # Stabilise immediately after a short impulse. No random walk.
                power=h*.011*impacto*(1-age/.17)**2
                cam.offset+=np.array([power*sin(133*age+.3),power*sin(100*age+2)],np.float32)
    return cam
