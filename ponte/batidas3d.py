"""Key poses, director cues and perspective motion accents for an action scene."""
import math
import cv2 as cv
import numpy as np
import luta3d as rig


def _turn(p,angle):
    """Rotate the upper body around the spine. Preserve hip and foot contacts."""
    axis=np.subtract(p['chest'],p['pelvis'])
    axis/=np.linalg.norm(axis)
    origin=np.asarray(p['chest'])
    for k in ('neck','head','nose','shoulder_l','shoulder_r','elbow_l','elbow_r','wrist_l','wrist_r'):
        d=np.asarray(p[k])-origin
        p[k]=(origin+d*math.cos(angle)+np.cross(axis,d)*math.sin(angle)+
              axis*np.dot(axis,d)*(1-math.cos(angle))).tolist()


def _stance(p,t):
    f,side=rig._eixos(0)
    ramp=rig._curva
    wave=rig._janela
    load=wave(t,1.23,1.78,2.88,3.13)
    dodge=wave(t,2.92,3.24,3.28,3.48)
    recover=wave(t,3.58,3.93,4.35,5.21)
    wind=wave(t,5.25,6.27,6.39,6.96)
    finish=wave(t,7.06,7.33,7.64,8.21)
    _turn(p,-.5*load+.78*dodge-.43*recover-.78*wind+.51*finish)
    hand=wave(t,.08,.48,1.10,1.47)
    guard=wave(t,1.14,1.62,2.96,3.28)
    release=wave(t,3.6,3.88,4.47,5.06)
    for key,sign in rig.LADOS:
        name='wrist_'+key
        def place(offset,amount):
            if amount<=0:return
            q=rig._eixo(p['chest'],f,side,*offset)
            rig._dobrar(p,f,side,name,q,amount,sign)
        place((.24,.028 if sign==1 else -.025,.044*sign),hand)
        place((.39,-.145,.18) if sign==1 else (.27,.17,-.29),guard)
        place((.16,-.29,.48) if sign==1 else (.39,.045,-.1),dodge)
        place((-.22,-.29,.32) if sign==1 else (.28,-.15,-.29),release)
        place((.29,-.22,.24) if sign==1 else (.2,.09,-.29),wind)
        place((.14,-.17,-.27) if sign==1 else (-.1,-.34,-.26),finish)
        place((.25,.015,.14) if sign==1 else (.33,.075,-.075),ramp(7.83,8.49,t))
    # Dip the head out of the strike line, with the pelvis and both feet planted.
    lean=-.51*dodge+.25*recover-.22*load+.27*wind-.25*finish
    if lean:
        c,s=math.cos(lean),math.sin(lean)
        center=np.asarray(p['pelvis'])
        for name in ('chest','neck','nose','head','shoulder_l','shoulder_r','elbow_l','elbow_r','wrist_l','wrist_r'):
            x,y,z=np.asarray(p[name])-center
            p[name]=(center+[x*c-y*s,x*s+y*c,z]).tolist()
    # Settle into a held silhouette. Continue the eye-line instead of looping a pose.
    gaze=ramp(8.13,9.56,t)
    head=np.asarray(p['head'])
    delta=np.asarray(p['nose'])-head
    c,s=math.cos(.32*gaze),math.sin(.32*gaze)
    p['nose']=(head+np.array([c*delta[0]+s*delta[2],delta[1],c*delta[2]-s*delta[0]])).tolist()


def criar(fps):
    if type(fps) is not int or not 12<=fps<=120:raise ValueError("Use um número inteiro de 12 a 120 fps.")
    data=rig.criar(fps,[dict(segundo=3.62,acao='direto',ator=1,resposta='bloqueio'),
                         dict(segundo=7.08,acao='gancho',ator=0,resposta='queda')])
    frames=data['quadros']
    for _ in range(10*fps-len(frames)):
        frames.append([{k:list(v) for k,v in p.items()} for p in frames[-1]])
    # Delay the return to guard until the cut. Preserve the actual fall and
    # its original joint lengths by sampling whole poses.
    original=[row[1] for row in frames]
    for n,row in enumerate(frames):
        t=n/fps
        if t>=7.4:
            clock=7.4+.07*rig._curva(7.4,8.08,t)+.41*rig._curva(8.08,9.7,t)
            row[1]={k:list(v) for k,v in original[round(clock*fps)].items()}
    for n,(lead,other) in enumerate(frames):
        t=n/fps
        # Approach from off axis, transferring support on alternating steps.
        offset=1.-rig._curva(2.47,3.46,t)
        for k,(x,y,z) in other.items():other[k]=[x+3.1*offset,y,z-1.13*offset]
        weight=rig._janela(t,2.47,2.69,3.29,3.46)
        if weight>0:
            front,side=rig._eixos(1,-.33)
            for key,sign in rig.LADOS:
                phase=sign*math.sin(4*math.pi*(t-2.47))
                lift=max(0.,sign*math.cos(4*math.pi*(t-2.47)))
                target=rig._eixo(other['hip_'+key],front,side,.33*phase,-.79+.29*lift,.035*sign)
                rig._dobrar(other,front,side,'ankle_'+key,(target[0],max(.09,target[1]),target[2]),weight,sign)
        _stance(lead,t)
    for e in data['eventos']:
        e['encenacao']='emboscada'
    data['eventos'][0].update(selo_inicio=.08,selo_fim=1.46,selo_ator=0)
    return data


def sons():
    """Beat-specific cues. Room tone, footfalls and impacts are handled by the mixer."""
    return [dict(ator=i,segundo=t,som=name,intensidade=g) for t,name,i,g in (
        (1.24,'metal',0,.58),(2.97,'vento',0,.47),(3.53,'metal',1,.74),
        (6.54,'vento',0,.54),(7.02,'trovao',0,1.1))]


def planos(data):
    """The shot list is aligned to the source clock, then snapped to frames."""
    from encenacao3d import Plano
    fps=data['fps']
    shots=[
        (0.,'selo','chest',63,72,2.16,1.93,42,6),
        (1.44,'guarda','dupla',11,-9,4.2,4.,32,4),
        (2.94,'esquiva','chest',41,14,2.76,2.33,35,6),
        (3.45,'entrada','dupla',-43,-7,4.1,4.51,33,-4),
        (4.71,'retomada','chest',62,29,2.2,1.94,36,4),
        (6.64,'ataque','dupla',-12,3,3.33,3.15,36,5),
        (7.11,'reacao','dupla',21,42,4.6,5.,30,11),
        (8.08,'olhar','head',27,40,1.68,1.39,57,0)]
    keys=[]
    info=[]
    for i,(t,label,joint,a,b,d0,d1,lens,elev) in enumerate(shots):
        start=round(t*fps)
        end=round(shots[i+1][0]*fps) if i+1<len(shots) else len(data['quadros'])
        info.append(dict(segundo=start/fps,plano=label,ator=0,acao='emboscada'))
        for n,angle,dist in ((start,a,d0),(end-1,b,d1)):
            target=joint
            center=(0.,1.,0.)
            if label=='guarda':
                target='mundo'
                center=tuple(np.asarray(data['quadros'][n][0]['pelvis'])*[1,0,1]+[0,.96,0])
            keys.append(Plano(segundo=n/fps,ator=0,alvo=target,centro=center,azimute=angle,
                              distancia=dist,lente=lens,elevacao=elev,
                              giro=4 if n==start and label in ('entrada','esquiva','ataque') else 0,
                              corte=bool(i and n==start)).model_dump())
    return dict(camera=keys,planos=info,cortes=[k['segundo'] for k in keys if k['corte']])


def choque(img,cam,depth,events,t,force):
    """Short warm bounce on the limbs and a longer falloff after the counter."""
    from elenco3d import iluminar_superficie
    if not force or depth is None:return
    h,w=img.shape[:2]
    if depth.shape!=(h,w):depth=cv.resize(depth,(w,h),interpolation=cv.INTER_NEAREST)
    for event in events:
        if event.get('encenacao')!='emboscada' or not event.get('contato'):continue
        age=t-event['segundo']
        if not -.08<age<.53:continue
        pt=event.get('ponto')
        if not isinstance(pt,(tuple,list)) or len(pt)!=3 or not all(isinstance(x,(int,float)) and abs(x)<1000 for x in pt):continue
        q=cam.project(pt)
        if q[2]<.25:continue
        x,y=np.int32(q[:2]*[w/cam.w,h/cam.h])
        if not (0<=x<w and 0<=y<h):continue
        if depth[y,x]>1./max(.1,q[2]-.37):continue
        decay=math.exp(-max(0,age)*6.)*rig._curva(-.08,0.,age)
        power=force*decay
        iluminar_superficie(img,cam,depth,pt,'#ff8126',1.19*power,1.85)
        if not 0<=age<.21:continue
        light=np.zeros_like(img)
        rng=np.random.default_rng(3077+int(event['segundo']*100))
        for i in range(25):
            theta=i*2.4
            length=rng.uniform(.08,.39)*h
            ray=np.array([math.cos(theta),math.sin(theta)])
            normal=np.array([-ray[1],ray[0]])
            start=q[:2]*[w/cam.w,h/cam.h]+ray*(length*3.1*age)
            end=start+ray*length*(1.-age/.21)
            width=h*.009*(1.-age/.21)
            cv.fillConvexPoly(light,np.int32([start+width*normal,start-width*normal,end]),(255,144,38),cv.LINE_AA)
            cv.line(light,tuple(np.int32(start)),tuple(np.int32(end)),(255,247,189),max(1,h//350),cv.LINE_AA)
        cv.addWeighted(img,1,light,power,0,dst=img)


def rastro(img,cam,anterior,atual,fps,forca,depth=None):
    """Tapered exposure on moving limbs only. Both poses use this frame's camera."""
    if not forca or anterior is None:return 0
    h,w=img.shape[:2]
    ratio=np.array([w/cam.w,h/cam.h])
    count=0
    if depth is not None and depth.shape!=(h,w):
        depth=cv.resize(depth,(w,h),interpolation=cv.INTER_NEAREST)
    for prev,now in zip(anterior,atual):
        for end in ('wrist_l','wrist_r','ankle_l','ankle_r'):
            mid=('elbow' if end.startswith('wrist') else 'knee')+end[-2:]
            speed=np.linalg.norm(np.subtract(now[end],prev[end]))*fps
            if speed<1.8:continue
            q=cam.project([prev[mid],prev[end],now[mid],now[end]])
            if not np.isfinite(q).all() or q[:,2].min()<.2:continue
            a,b,c,d=q[:,:2]*ratio
            v=d-b
            length=np.linalg.norm(v)
            if length<.009*h:continue
            # Limit exposure without enlarging a one-frame teleport.
            if length>.56*w:continue
            amount=min(1.,(speed-1.8)/4.)*forca
            tail=d-v*min(.92, .155*h/length)
            normal=np.array([-v[1],v[0]])/length
            thick=min(.024*h,cam.focal*ratio[1]*.043/q[3,2])
            start=.7*tail+.3*a
            pts=np.array([start,tail+normal*thick*.27,d+normal*thick,
                          d-normal*thick,.53*c+.47*d])
            x,y,bw,bh=cv.boundingRect(pts.astype(np.float32))
            x1,y1=max(0,x),max(0,y)
            x2,y2=min(w,x+bw),min(h,y+bh)
            if x1>=x2 or y1>=y2:continue
            region=img[y1:y2,x1:x2]
            buf=np.zeros(region.shape[:2],np.uint8)
            cv.fillPoly(buf,[np.int32(pts-[x1,y1])],round(134*amount),cv.LINE_AA)
            # Streaks inherit the moving sleeve's hue.
            sample=.74*d+.26*c
            sx,sy=np.rint(sample).astype(int)
            if not (0<=sx<w and 0<=sy<h):continue
            tint=img[sy,sx].astype(np.float32)
            cv.line(buf,tuple(np.int32(start-[x1,y1])),tuple(np.int32(d-[x1,y1])),
                    round(200*amount),max(1,h//390),cv.LINE_AA)
            if depth is not None:
                buf[depth[y1:y2,x1:x2]>1./max(.1,q[:,2].min()-.09)]=0
            if not cv.countNonZero(buf):continue
            alpha=buf[:,:,None].astype(np.float32)/255
            region[:]=np.clip(region+alpha*(tint-region),0,255).astype(np.uint8)
            count+=1
    return count
