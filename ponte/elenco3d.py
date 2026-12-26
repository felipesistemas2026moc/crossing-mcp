"""Serializable cast, timed abilities and procedural effects in camera space.

All animation phases are functions of the original frame number. A shot rendered
in parts uses the same charge, contact, pose and release as a single pass.
"""
from dataclasses import dataclass
from math import cos, exp, pi, sin
from typing import Annotated, Literal

import cv2 as cv
import numpy as np
from pydantic import Field, model_validator

import filme as f
from figurino3d import UP, X, Z, cross, unit, weapon_frame, expression


Nome = Annotated[str, Field(min_length=1, max_length=60, pattern=r'^[^\x00-\x1f\x7f]+$')]
Efeito = Literal['raio','onda','fogo','gelo','ilusao','corte','escudo']
Som = Literal['trovao','vento','chama','cristal','pulso','metal','eco']
Reacao = Literal['recuar','tremer','imobilizar','nenhuma']
SOM = dict(raio='trovao',onda='vento',fogo='chama',gelo='cristal',
           ilusao='eco',corte='metal',escudo='pulso')
COR = dict(raio='#50cfff',onda='#3dffd9',fogo='#ff4c19',gelo='#99eaff',
           ilusao='#ed459e',corte='#ffca52',escudo='#769cff')
IMPACTO = dict(raio=.41,onda=.62,fogo=.53,gelo=.56,ilusao=.42,corte=.47,escudo=.34)


class Paleta(f.Dados):
    base:f.Cor|None=None
    luz:f.Cor|None=None
    tecido:f.Cor|None=None
    detalhe:f.Cor|None=None
    pele:f.Cor|None=None
    cabelo:f.Cor|None=None
    iris:f.Cor|None=None

    def cores(self,defaults):
        values=(self.base,self.luz,self.tecido,self.detalhe,self.pele,self.cabelo)
        return tuple(int(c[1:],16) if c else d for c,d in zip(values,defaults))


class Tecnica(f.Dados):
    nome:Nome
    efeito:Efeito
    origem:Literal['wrist_r','wrist_l','ankle_r','ankle_l','olho','chest','arma']='wrist_r'
    cor:f.Cor|None=None
    duracao:float=Field(default=.8,ge=.10,le=10.)
    recarga:float=Field(default=1.,ge=0,le=120,description='Tempo mínimo em segundos entre dois disparos.')
    custo:float=Field(default=20,ge=0,le=1000)
    alcance:float=Field(default=8,gt=0,le=100)
    reacao:Reacao='recuar'
    som:Som|None=None


def _basic():
    return [Tecnica(nome='pulso',efeito='raio',reacao='tremer'),
            Tecnica(nome='onda',efeito='onda',origem='wrist_l'),
            Tecnica(nome='eclipse',efeito='ilusao',origem='olho',reacao='imobilizar')]


class Perfil(f.Dados):
    nome:Nome
    paleta:Paleta=Field(default_factory=Paleta)
    porte:float=Field(default=1.,ge=.82,le=1.20,description='Largura relativa do tronco e dos braços.')
    traje:Literal['faixa','manto','armadura']='faixa'
    cabelo:Literal['curto','tranca','coque','longo']='curto'
    arma:Literal['nenhuma','espada','bastao','adagas','kunai']='nenhuma'
    acessorio:Literal['nenhum','viseira','mascara','brincos']='nenhum'
    temperamento:Literal['focado','sereno','feroz','audaz']='focado'
    estilo:Literal['versatil','defensivo','ofensivo','agil']='versatil'
    energia:float=Field(default=100,ge=0,le=10000)
    tecnicas:list[Tecnica]=Field(default_factory=_basic,max_length=32)

    @model_validator(mode='after')
    def validar(self):
        if len({x.nome.casefold() for x in self.tecnicas})!=len(self.tecnicas):
            raise ValueError('Há técnicas com o mesmo nome no perfil.')
        if self.arma=='nenhuma' and any(x.origem=='arma' for x in self.tecnicas):
            raise ValueError('Uma técnica com origem na arma exige arma no perfil.')
        return self


class Ativacao(f.Dados):
    segundo:float=Field(ge=0,le=120,description='Início da preparação, em segundos desde o primeiro quadro.')
    ator:Literal[0,1]
    tecnica:Nome
    alvo:Literal[0,1]|None=None
    intensidade:float=Field(default=1.,ge=.1,le=2.)


def _frame(data,t):
    i=min(len(data['quadros'])-1,round(t*data['fps']))
    return [{k:np.asarray(v,float) for k,v in p.items()} for p in data['quadros'][i]]


def _origin(p,source,profile,acting=None):
    if source=='arma':
        return weapon_frame(p,profile.arma)[2]
    if source=='olho':
        forward=unit(p['nose']-p['head'],X)
        if acting is not None:
            relative=unit(p['shoulder_l']-p['shoulder_r'],Z)
            forward=unit(forward*cos(acting['virar'])+relative*sin(acting['virar'])+
                         UP*acting['inclinar'],forward)
        side=unit(cross(UP,forward),Z)
        return p['head']+.092*forward-.037*side-.009*cross(forward,side)
    if source.startswith('wrist'):
        return p[source]+.072*unit(p[source]-p['elbow'+source[-2:]])
    if source.startswith('ankle'):
        return p[source]+.09*unit(p['toe'+source[-2:]]-p[source])
    return p[source]


@dataclass(frozen=True)
class _Cast:
    spec:Tecnica
    start:float
    actor:int
    target:int
    power:float
    hit:float
    point:np.ndarray
    direction:np.ndarray
    seed:int


class Espetaculo:
    """Preflight once, then reuse the exact event timeline for each render segment."""
    def __init__(self,data,elenco=None,tecnicas=None):
        self.data=data
        n=len(data['quadros'][0])
        if elenco is not None and len(elenco)!=n:
            raise ValueError('Informe um perfil para cada ator das poses, na mesma ordem.')
        if len(tecnicas or [])>128:
            raise ValueError('Use até 128 ativações por tomada.')
        self.perfis=[None]*n
        self.cues=[]
        self.eventos=[]
        self.casts=[]
        self.energia=[]
        if elenco is None and not tecnicas:
            return
        self.perfis=([Perfil.model_validate(p) for p in elenco] if elenco is not None else
                     [Perfil(nome='Íria'),Perfil(nome='Nilo',cabelo='tranca')][:n])
        self.energia=[float(p.energia) for p in self.perfis]
        ready={}
        occupied={}
        for i,a in enumerate(sorted((Ativacao.model_validate(a) for a in tecnicas or []),
                                    key=lambda a:a.segundo)):
            j=a.ator
            if j>=n:
                raise ValueError('Ator da técnica ausente nas poses.')
            profile=self.perfis[j]
            spec=next((v for v in profile.tecnicas if v.nome.casefold()==a.tecnica.casefold()),None)
            if not spec:
                raise ValueError(f'{profile.nome} não possui a técnica {a.tecnica}.')
            shield=spec.efeito=='escudo'
            target=(j if shield else 1-j) if a.alvo is None else a.alvo
            if target>=n or (target==j)!=shield:
                raise ValueError('O escudo protege o próprio ator. Demais efeitos exigem um adversário.')
            if a.segundo+spec.duracao>len(data['quadros'])/data['fps']+1.e-8:
                raise ValueError(f'{spec.nome} ultrapassa a duração das poses.')
            if spec.duracao*data['fps']<1:
                raise ValueError('A técnica precisa durar pelo menos um quadro.')
            if ready.get((j,spec.nome),0)>a.segundo+1.e-8:
                raise ValueError(f'{spec.nome} está em recarga.')
            if occupied.get((j,spec.origem),0)>a.segundo+1.e-8:
                raise ValueError('Há duas técnicas simultâneas na mesma origem.')
            cost=spec.custo*a.intensidade
            if cost>self.energia[j]+1.e-8:
                raise ValueError(f'Energia insuficiente para {spec.nome}.')
            hit=a.segundo+IMPACTO[spec.efeito]*spec.duracao
            moment=self.pose(_frame(data,hit),hit)
            source=_origin(moment[j],spec.origem,profile)
            point=moment[target]['head' if spec.efeito=='ilusao' else 'chest']
            distance=float(np.linalg.norm(point-source))
            if not shield and distance>spec.alcance:
                raise ValueError(f'{spec.nome} fora de alcance ({distance:.2f} m).')
            self.energia[j]=max(0.,self.energia[j]-cost)
            ready[j,spec.nome]=a.segundo+spec.recarga
            occupied[j,spec.origem]=a.segundo+spec.duracao
            self.casts.append(_Cast(spec,a.segundo,j,target,a.intensidade,hit,point,unit(point-source,X),i))
            self.cues.append(dict(ator=j,alvo=target,segundo=a.segundo,impacto=hit,
                                  duracao=spec.duracao,efeito=spec.efeito,som=spec.som or SOM[spec.efeito],
                                  intensidade=a.intensidade,tecnica=spec.nome))
            self.eventos.append(dict(segundo=hit,apice=hit,ator=j,acao='tecnica',tecnica=spec.nome,
                                     resposta='bloqueio' if shield else spec.reacao,contato=not shield,
                                     alvo='head' if spec.efeito=='ilusao' else 'chest',membro=spec.origem,
                                     ponto=point.tolist(),intensidade=a.intensidade,
                                     impulso=0. if shield else 12.*a.intensidade))
        self.eventos.sort(key=lambda e:e['segundo'])

    def pose(self,actors,t):
        """Rigid thoracic rotation keeps hips, feet and all upper limb lengths intact."""
        if not self.casts and all(p is None for p in self.perfis):
            return actors
        out=list(actors)
        for i,(p,profile) in enumerate(zip(actors,self.perfis)):
            if profile is None:
                continue
            pitch,breath={'defensivo':(-.045,.006),'ofensivo':(.074,.009),
                          'agil':(.025,.016),'versatil':(0.,.007)}[profile.estilo]
            lateral=unit(p['shoulder_l']-p['shoulder_r'],Z)
            forward=unit(cross(lateral,p['chest']-p['pelvis']),X)
            amount=pitch+breath*sin(4.95*t+i)
            recoil=np.zeros(3)
            for cast in self.casts:
                if cast.start>t or t>cast.start+cast.spec.duracao:
                    continue
                if cast.actor==i:
                    u=(t-cast.start)/cast.spec.duracao
                    amount+=.073*sin(pi*u)*sin(2*pi*(u-.2))*cast.power
                elif cast.target==i and t>cast.hit:
                    u=(t-cast.hit)/(cast.start+cast.spec.duracao-cast.hit)
                    weight=cast.power*sin(pi*u)
                    if cast.spec.reacao=='imobilizar':
                        # Re-sample the original motion at a paused clock, easing
                        # back to the exact source time before the effect ends.
                        x=max(0.,(u-.55)/.45)
                        resume=x*x*(3-2*x)
                        p=_frame(self.data,cast.hit+(t-cast.hit)*resume)[i]
                        amount*=resume
                    elif cast.spec.reacao=='tremer':
                        recoil+=cast.direction*.105*sin(10*pi*u)*weight
                    elif cast.spec.reacao=='recuar':
                        recoil+=cast.direction*.39*weight*exp(-1.27*u)
            swing=amount*forward+recoil
            axis=cross(UP,swing)
            theta=min(.46,float(np.linalg.norm(axis)))
            if theta<1.e-9:
                out[i]=p
                continue
            axis=unit(axis)
            pivot=p['pelvis']
            updated=dict(p)
            for joint,v in p.items():
                if joint.startswith(('hip_','knee_','ankle_','toe_')) or joint=='pelvis':
                    continue
                r=v-pivot
                updated[joint]=pivot+r*cos(theta)+cross(axis,r)*sin(theta)+axis*(axis@r)*(1-cos(theta))
            out[i]=updated
        return out

    def pintar(self,img,cam,t,actors,controles=None,profundidade=None):
        """Composite over the final RGB image. Camera may be supersampled."""
        for cast in self.casts:
            u=(t-cast.start)/cast.spec.duracao
            if not 0<=u<1:
                continue
            profile=self.perfis[cast.actor]
            face=None
            if cast.spec.origem=='olho':
                face=expression(t,cast.actor,self.data.get('eventos',[])+self.eventos,controles or [],profile)
            origin=_origin(actors[cast.actor],cast.spec.origem,profile,face)
            target=actors[cast.target]['head' if cast.spec.efeito=='ilusao' else 'chest']
            if profundidade is not None and profundidade.shape!=img.shape[:2]:
                profundidade=cv.resize(profundidade,(img.shape[1],img.shape[0]),interpolation=cv.INTER_NEAREST)
            _Brush(img,cam,cast,profundidade).paint(origin,target,u)
        return img


def _ease(u):
    x=max(0.,min(1.,u))
    return x*x*(3.-2.*x)


_ANGLE=np.linspace(0,2*pi,73)
_CIRCLE=np.stack((np.cos(_ANGLE),np.sin(_ANGLE)),axis=1)


def iluminar_superficie(rgb, camera, depth, point, cor, potencia, raio=.93):
    """Approximate local light on visible surfaces using inverse camera depth."""
    if depth is None or potencia<=0 or raio<=0:
        return
    h,w=rgb.shape[:2]
    x,y,z=camera.project(point)
    if z<=.05 or not np.isfinite([x,y,z]).all():
        return
    fx,fy=camera.focal*w/camera.w,camera.focal*h/camera.h
    x,y=x*w/camera.w,y*h/camera.h
    size=raio*max(fx,fy)/max(.05,z-raio)
    a,b=max(0,int(x-size)),min(w,int(x+size)+1)
    c,d=max(0,int(y-size)),min(h,int(y+size)+1)
    if a>=b or c>=d:return
    color=np.asarray(list(bytes.fromhex(cor[1:])),np.float32)/255.
    # Shade in narrow rows to bound temporary memory at UHD.
    for top in range(c,d,128):
        end=min(d,top+128)
        values=depth[top:end,a:b]
        valid=values>0
        if not valid.any():continue
        distance=np.divide(1.,values,out=np.zeros_like(values),where=valid)
        dx=(np.arange(a,b,dtype=np.float32)-x)/fx*distance
        dy=(np.arange(top,end,dtype=np.float32)[:,None]-y)/fy*distance
        radial=(dx*dx+dy*dy+(distance-z)**2)/raio**2
        falloff=np.maximum(0,1.-radial)**2/(1.+4.*radial)
        weight=np.minimum(.84,falloff*potencia)*valid
        patch=rgb[top:end,a:b]
        lit=patch+(255.-patch)*color*weight[:,:,None]
        patch[:]=np.rint(lit).astype(np.uint8)


class _Brush:
    """Project luminous ribbons into the final image with a two-radius bloom pass."""
    def __init__(self,img,cam,cast,scene_depth):
        self.rgb=img
        self.cam=cam
        self.cast=cast
        self.h,self.w=img.shape[:2]
        self.ratio=np.array((self.w/cam.w,self.h/cam.h))
        self.width=self.h/540
        self.energy=np.zeros((self.h,self.w),np.uint8)
        self.scene_depth=scene_depth
        self.inv_depth=None if scene_depth is None else np.zeros((self.h,self.w),np.float32)
        self.rng=np.random.default_rng(87543+311*cast.seed+17*cast.actor)

    def project(self,points):
        points=self.cam.project(np.asarray(points))
        # Clip instead of connecting a point behind the eye to its projection.
        if not np.isfinite(points).all() or np.min(points[...,2])<.06:
            return None
        pixels=np.rint(np.clip(points[...,:2]*self.ratio,-32760,32760)).astype(np.int32)
        return pixels,points[:,2]

    def _stroke_depth(self,points,z,thickness):
        # Inverse depth is linear along a projected line. Subdivide strokes
        # crossing multiple planes, including discharges almost along the lens.
        buffer=self.inv_depth
        if np.ptp(z)<.024:
            cv.polylines(buffer,[points],False,1./float(np.mean(z)),thickness)
            return
        for i,(a,b) in enumerate(zip(points,points[1:])):
            steps=min(24,int(abs(z[i+1]-z[i])/.045)+1)
            inv_a=1./float(z[i])
            inv_b=1./float(z[i+1])
            if steps==1:
                cv.line(buffer,a,b,.5*(inv_a+inv_b),thickness)
                continue
            before=a
            for k in range(steps):
                after=np.rint(a+(b-a)*((k+1)/steps)).astype(np.int32)
                cv.line(buffer,before,after,inv_a+(inv_b-inv_a)*((k+.5)/steps),thickness)
                before=after

    def line(self,path,brightness=255,width=1.2):
        projected=self.project(path)
        if projected is not None:
            points,z=projected
            thickness=max(1,round(self.width*width))
            if self.inv_depth is not None:
                self._stroke_depth(points,z,thickness+2)
            cv.polylines(self.energy,[points],False,int(brightness),thickness,cv.LINE_AA)

    def facet(self,path,brightness):
        projected=self.project(path)
        if projected is not None:
            points,z=projected
            if self.inv_depth is not None:
                # Fill each triangle with its perspective-correct inverse depth
                # plane. Restrict rasterization to its on-screen bounding box.
                for j in range(1,len(z)-1):
                    ids=[0,j,j+1]
                    triangle=points[ids]
                    x,y,w,h=cv.boundingRect(triangle)
                    u,v=max(0,x),max(0,y)
                    right,bottom=min(self.w,x+w),min(self.h,y+h)
                    if right<=u or bottom<=v:
                        continue
                    try:
                        a,b,c=np.linalg.solve(np.c_[triangle,np.ones(3)],1./z[ids])
                    except np.linalg.LinAlgError:
                        continue
                    yy,xx=np.ogrid[v:bottom,u:right]
                    section=self.inv_depth[v:bottom,u:right]
                    mask=np.zeros(section.shape,np.uint8)
                    cv.fillConvexPoly(mask,triangle-np.int32([u,v]),1)
                    np.copyto(section,a*xx+b*yy+c,where=mask!=0,casting='unsafe')
            cv.fillConvexPoly(self.energy,points,int(brightness),cv.LINE_AA)

    def ring(self,center,a,b,r,brightness=255,width=1.3,start=0,end=73):
        self.line(center+r*(_CIRCLE[start:end]@np.stack((a,b))),brightness,width)

    def burst(self,center,size,u,count):
        # A fixed distribution of radial streaks, animated ballistically.
        if size<=0:
            return
        seeds=self.rng.uniform(-1,1,(count,3))
        seeds[:,1]+=.42
        heads=center+size*seeds-UP*(.24*u*u)
        tails=heads-seeds*min(.15,size*.28)
        for j in range(count):
            self.line([tails[j],heads[j]],255 if j%3 else 164,1+j%4*.43)

    def paint(self,source,target,u):
        cast=self.cast
        kind=cast.spec.efeito
        impact=IMPACTO[kind]
        progress=_ease((u-.09)/(impact-.09))
        release=_ease((u-impact)/(1-impact))
        # Once a projectile connects the shockwave stays at the impact point.
        end=cast.point if u>=impact else target
        vector=end-source
        axis=unit(vector,cast.direction)
        a=unit(cross(axis,UP),unit(cross(axis,Z),X))
        b=cross(axis,a)
        tip=source+vector*progress
        power=cast.power**.5
        size=power*(.05+.07*sin(pi*u))
        self.ring(source,a,b,size,176,2.2)
        self.ring(source,self.cam.basis[0],self.cam.basis[1],size*.45,255,3.4)
        if kind=='raio':
            x=np.linspace(0,1,31)[:,None]
            # Two independently phased discharges and branches grow from the emitter.
            for i in (1,0):
                phase=19*u+i
                noise=self.rng.standard_normal((len(x),2))
                displacement=noise[:,0:1]*np.sin(phase+31*x)*a+noise[:,1:2]*np.cos(phase-18*x)*b
                path=source+progress*(x*vector+.108*power*np.sin(x*pi)*displacement)
                for j in (7,14,20,23):
                    branch=path[j]+progress*(.08*axis+.13*displacement[j])
                    self.line([path[j],branch,branch+.07*unit(displacement[j])],185,1.)
                if not i:
                    self.line(path,134,5.1)
                self.line(path,255-i*55,2.1-i*.6)
        elif kind=='onda':
            for i in range(5):
                wave=max(0.,min(1.,progress-.09*i))
                if wave>0:
                    arc=source+wave*vector
                    r=(.08+.34*wave+.67*release)*power
                    self.ring(arc,a,b,r,255-25*i,3.1-.48*i)
                    self.ring(arc,a,b,r*.91,132,1.2,8,55)
        elif kind=='fogo':
            # Pointed flame tongues use a common 3-D cone, never screen billboards.
            for i in range(26):
                theta=2*pi*i/13+u*8
                spread=cos(theta)*a+sin(theta)*b
                normal=cross(axis,spread)
                life=(i*.381966+u*3)%1.
                start=source+progress*life*.64*vector
                center=source+progress*(.08+.75*life)*vector+spread*size*(.5+life)
                peak=source+progress*(.24+.76*life)*vector+size*(1.8*spread+UP*life*1.4)
                self.facet([start,center-.44*size*normal,peak,center+.44*size*normal],133+i*4)
                self.line([start,center,peak],225,1.)
            self.line([source,tip],255,3.4)
        elif kind=='gelo':
            for i in range(10):
                theta=i*pi/5+u*2.
                radial=cos(theta)*a+sin(theta)*b
                center=source+progress*vector*.67+radial*.16*power
                apex=tip+radial*(.04+release*.67)
                edge=cross(radial,axis)*.042*power
                self.facet([source,center-edge,apex],138+i*8)
                self.line([source,center+edge,apex,center-edge,source],240,1.)
                self.line([center-edge,center+edge],251,1.)
        elif kind=='ilusao':
            # Iris of tilted, rotating ellipses. Its normal turns with the camera.
            center=source+progress*.94*vector
            horizontal=self.cam.basis[0]
            vertical=self.cam.basis[1]
            radius=(.055+progress*.21+release*.39)*power
            self.ring(center,horizontal,vertical,radius,227,1.2)
            self.ring(center,horizontal,vertical,radius*.85,133,1.5)
            for i in range(6):
                angle=pi*i/3+u*6
                radial=horizontal*cos(angle)+vertical*sin(angle)
                tangent=vertical*cos(angle)-horizontal*sin(angle)
                self.ring(center+.47*radius*radial,radial,tangent*.32,.44*radius,210,1.5)
                self.line([center+.96*radius*radial,center+1.19*radius*radial],255,1.8)
            self.ring(center,horizontal,vertical,radius*.14,255,4.)
        elif kind=='corte':
            # An expanding, tapered crescent in the plane of the swing.
            side=unit(.78*b+.63*a,b)
            for j in range(3):
                theta=np.linspace(-1.22,.32+u*1.32,43)[:,None]
                spread=power*(.5+.35*progress)
                sweep=tip+spread*(np.sin(theta)*side+(np.cos(theta)-1)*axis)-.055*j*axis
                self.line(sweep,255-45*j,4.5-j*1.6)
            self.line([source,tip],220,1.1)
        elif kind=='escudo':
            center=target
            radius=power*(.12+.59*progress)*(1-.41*release)
            for i in range(6):
                angle=pi*i/6+u*2
                radial=X*cos(angle)+Z*sin(angle)
                self.ring(center,radial,UP,radius,123,1.05)
            for i in range(3):
                y=sin(u*7.+2*pi*i/3)*.82
                self.ring(center+y*radius*UP,X,Z,radius*(1-y*y)**.5,205,1.5)
            self.ring(center,self.cam.basis[0],self.cam.basis[1],radius,249,3.4)
        if u>=impact and kind!='escudo':
            self.burst(cast.point,power*(.035+.65*release**.5),release,29)
            self.ring(cast.point,a,b,power*(.065+.63*release**.5),223,1.7)
        opacity=min(1.,.36+u*7.)*(1.-_ease((u-.72)/.28))*power
        self.blend(cast.spec.cor or COR[kind],opacity,source,tip,release)

    def blend(self,hex_color,opacity,source,tip,release):
        x,y,w,h=cv.boundingRect(self.energy)
        if not w or not h:
            return
        pad=max(12,int(self.width*42))
        area=np.s_[max(0,y-pad):y+h+pad,max(0,x-pad):x+w+pad]
        mask=self.energy[area]
        if self.inv_depth is not None:
            # A 2.5 cm contact bias prevents shimmer on the hand and weapon.
            # Eliminate hidden energy before calculating bloom, not after.
            depth=self.inv_depth[area]
            foreground=self.scene_depth[area]
            hidden=foreground>depth*(1.+.025*foreground)
            mask[hidden]=0
            if not cv.countNonZero(mask):
                return
            iluminar_superficie(self.rgb,self.cam,self.scene_depth,source,hex_color,.30*opacity,.61)
            iluminar_superficie(self.rgb,self.cam,self.scene_depth,tip,hex_color,.63*opacity,1.+.7*release)
        small=cv.resize(mask,(max(1,mask.shape[1]//4),max(1,mask.shape[0]//4)),interpolation=cv.INTER_AREA)
        halo=cv.GaussianBlur(small,(0,0),max(.9,2.9*self.width))
        halo=cv.resize(halo,(mask.shape[1],mask.shape[0]))
        glow=cv.GaussianBlur(mask,(0,0),max(1.1,2.9*self.width))
        brightness=cv.addWeighted(glow,1.28,halo,2.18,0)
        tone=np.arange(256,dtype=float)[:,None]
        tint=np.asarray(list(bytes.fromhex(hex_color[1:])),float)[None,:]/255.
        outer=np.clip(tone*tint*opacity,0,255).astype(np.uint8)
        core=np.clip((tone*tint*.8+np.maximum(0,tone-172)*2.12)*opacity,0,255).astype(np.uint8)
        line=cv.add(outer[brightness],core[mask])
        # Screen-blend, retaining foreground highlights and soft luminous edges.
        dst=self.rgb[area]
        dst[:]=255-cv.multiply(255-dst,255-line,scale=1/255.)
