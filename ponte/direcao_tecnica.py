"""2D skill direction in actor coordinates. No filesystem, inference or mutable simulation."""
from math import sin, pi, ceil
import cv2 as cv
import numpy as np

import articulacao2d as arm

# The same gesture can be performed by rigs with different art and proportions.
GESTOS={
    'expansao':((38,-13,13,78,88),'#80C4FF',.44),
    'descarga':((42,55,66,73,82),'#50EAFF',.25),
    'vortice':((31,4,28,55,77),'#CB85FF',.56),
}
DIGITOS=('polegar','indicador','medio','anelar','minimo')
# Fraction of the wind-up, time after the release and three editorial shot sizes.
PLANOS={'expansao':(.57,.16,1.85,2.05,1.52),
        'descarga':(.43,.11,1.46,1.70,1.28),
        'vortice':(.61,.22,1.68,1.94,1.38)}


def catalogo():
    return dict(ferramenta='dirigir_tecnica',campo='criar_sequencia → planos[].direcao',
        estilos=list(GESTOS),minimo=dict(ator='A',ancora='mao',estilo='expansao'),
        exemplo=dict(ator='A',adversario='B',cortes=True,rosto=dict(olhos='olhosA',boca='bocaA'),
                     dedos=dict(indicador=['proximal','media','distal']),flexao=dict(indicador=-28)),
        arte='Use atores RGBA com âncoras em todas as poses. Para cortes forneça olho nos atores. '
             'Para rosto e dedos informe camadas filhas com papel objeto, encaixe, pivô e uma pose neutra. '
             'Olhos, boca e sobrancelhas usam três células (neutra, contraída, aberta). Pupilas usam recorte independente.',
        reuso='Marque funcao_gesto nas peças de cada ator só uma vez (ex. olhos, indicador1, indicador2). '
              'Use ponta_de=indicador e ancora=ponta se o efeito nasce na ponta do dedo. '
              'Reaplique a direção indicando o novo ator. Exija partes específicas pelo nome, ex. olhos, indicador.',
        garantias=['rosto','olhos','boca','sobrancelhas','pupilas','dedos',*DIGITOS,'cinco_dedos','espaco_dinamico','luz_reativa','camera_tecnica'],
        limites='Sem peças não há gesto fino. Para fundo incorporado use ambiente=false. '
                'Informe as garantias necessárias em exigencias. Verifique reação e contato de cada ator no vídeo.')


def atlas_rosto(d):
    return {v for k,v in d.rosto.items() if k!='pupilas'}


def recursos(d):
    r=['luz_reativa',*d.rosto,*d.dedos]
    if d.ambiente:r.extend(['espaco_dinamico',d.estilo])
    if d.rosto:r.append('rosto')
    if d.dedos:r.append('dedos')
    if len(d.dedos)==5:r.append('cinco_dedos')
    if d.cortes:r.append('camera_tecnica')
    return r


def mapear(d,by):
    """Resolve semantic slots on the selected rig only. Keep the stored direction portable."""
    slots={}
    for c in by.values():
        key=c.funcao_gesto
        if not key:continue
        parent=c
        while parent.pai and parent.papel not in ('ator','plano'):
            parent=by[parent.pai]
        if parent.nome!=d.ator:continue
        if key in slots:
            raise ValueError('DIRECAO_MAPA: função repetida no mesmo ator. '+key)
        slots[key]=c.nome
    face={k:v for k,v in slots.items() if not k[-1].isdigit()}
    face.update(d.rosto)
    fingers=dict(d.dedos)
    for label in DIGITOS:
        if label in fingers:continue
        ids=[j for j in (1,2,3) if label+str(j) in slots]
        if ids:
            if ids!=list(range(1,len(ids)+1)):
                raise ValueError('DIRECAO_MAPA: numere as falanges a partir de 1 sem saltos. '+label)
            fingers[label]=[slots[label+str(i)] for i in ids]
    source=d.emissor
    if d.ponta_de:
        chain=fingers.get(d.ponta_de)
        if source or not chain:
            raise ValueError('DIRECAO_MAPA: ponta_de exige um dedo mapeado e substitui emissor.')
        source=chain[-1]
    return d.model_copy(update=dict(rosto=face,dedos=fingers,emissor=source,ponta_de=None))


def validar(p):
    by={c.nome:c for c in p.camadas}
    d=mapear(p.direcao,by)
    if p.tipo!='anime' or p.tela_dividida or (d.ambiente and not p.fundo):
        raise ValueError('DIRECAO_FUNDO: use anime com fundo separado ou desative ambiente em uma prancha integral.')
    if d.cortes and (p.camera or p.manter_camera):
        raise ValueError('DIRECAO_CAMERA: escolha cortes automáticos ou câmera manual.')
    if d.adversario==d.ator:
        raise ValueError('DIRECAO_ELENCO: os papéis precisam ser distintos.')
    if not set(d.flexao)<=set(d.dedos):
        raise ValueError('DIRECAO_DEDO: falta a cadeia do dedo solicitado.')
    def camada(nome,marco=None):
        c=by.get(nome)
        if not c or arm.inicio(c)>0 or (c.fim is not None and c.fim<p.duracao):
            raise ValueError('DIRECAO_CAMADA: mantenha '+nome+' ativa durante o plano.')
        if marco and marco not in c.poses[0].ancoras:
            raise ValueError('DIRECAO_MARCO: falta '+nome+'.'+marco)
        return c
    for n in (d.ator,d.adversario):
        if n and camada(n,d.olhar if d.cortes else None).papel not in ('ator','plano'):
            raise ValueError('DIRECAO_ATOR: identifique o papel do elenco.')
    def ligada(c):
        while c.pai and c.nome!=d.ator:
            c=camada(c.pai)
        if c.nome!=d.ator:
            raise ValueError('DIRECAO_VINCULO: a peça deve pertencer ao ator.')
    ligada(camada(d.emissor or d.ator,d.ancora))
    ocupadas={v for k in p.cadeias for v in (k.primeiro,k.segundo)}
    def peca(n):
        c=camada(n)
        if (not c.pai or c.papel!='objeto' or len(c.poses)!=1 or n in ocupadas or
            c.instancias or c.poses[0].opacidade==0):
            raise ValueError('DIRECAO_PECA: forneça uma peça visível, exclusiva e ligada, com uma pose neutra de objeto. '+n)
        ligada(c)
        ocupadas.add(n)
        return c
    for part,n in d.rosto.items():
        c=peca(n)
        if part!='pupilas' and (c.grade[0]*c.grade[1]<3 or c.poses[0].celula!=1):
            raise ValueError('DIRECAO_ROSTO: cada expressão requer três células, começando na primeira.')
    for digit,chain in d.dedos.items():
        if not 1<=len(chain)<=3:
            raise ValueError('DIRECAO_DEDO: use uma a três falanges por dedo.')
        for j,n in enumerate(chain):
            c=peca(n)
            if j and c.pai!=chain[j-1]:
                raise ValueError('DIRECAO_DEDO: encadeie as falanges de '+digit)
    return d


def preparar(p):
    """Compile a neutral rig without changing project data or accumulating rotations."""
    d=p.direcao
    if not d:return p
    d=validar(p)
    by={c.nome:c for c in p.camadas}
    D=p.duracao
    a=d.ativacao
    def poses(name,keys):
        c=by[name]
        neutral=c.poses[0]
        seq=[]
        for u,updates in keys:
            pose=neutral.model_dump()
            pose.update(segundo=u*D,acao='',curva='suave',arco=(0,0))
            pose.update(updates)
            seq.append(type(neutral).model_validate(pose))
        by[name]=c.model_copy(update={'poses':seq})
    # The blink leads the eyes opening, the brows and mouth lag independently.
    tracks={
        'olhos':[(0,1),(.45*a,2),(.64*a,1),(.91*a,3),(a+.14,1),(.86,2),(.92,1)],
        'sobrancelhas':[(0,1),(.35*a,2),(.93*a,3),(a+.18,1)],
        'boca':[(0,1),(.63*a,2),(a,3),(a+.10,2),(a+.20,1)],
    }
    for label,n in d.rosto.items():
        if label=='pupilas':
            q=by[n].poses[0]
            poses(n,[(u,dict(centro=(q.centro[0]+dx*q.altura,q.centro[1]+dy*q.altura)))
                     for u,dx,dy in [(0,0,0),(.34*a,-.09,.03),(.78*a,.12,-.055),(a+.13,.12,-.055),(.94,0,0)]])
        else:poses(n,[(u,dict(celula=cell)) for u,cell in tracks[label]])
    defaults=GESTOS[d.estilo][0]
    for label,chain in d.dedos.items():
        i=DIGITOS.index(label)
        target=d.flexao.get(label,defaults[i])
        weights={1:[1.],2:[.58,.42],3:[.43,.35,.22]}[len(chain)]
        for j,n in enumerate(chain):
            base=by[n].poses[0].giro
            lag=.024*i+.035*j
            seq=[(0,0),((.21+lag)*a,-.16),((.78+lag)*a,1), (a+.06,1),
                 (a+.13,.75),(.97,.08)]
            poses(n,[(u,dict(giro=base+target*weights[j]*bend)) for u,bend in seq])
    return p.model_copy(update={'camadas':list(by.values()),'direcao':d})


def momentos(d):
    pre,post,*_=PLANOS[d.estilo]
    return [0.,d.ativacao*pre,d.ativacao,d.ativacao+post] if d.cortes else [0.]


def relatorio(p,dim,tela,fps):
    d=p.direcao
    g=arm.Grafo(p,dim,*tela)
    # A charge on a hidden or out-of-frame hand must not be advertised as visible.
    frame=round(d.ativacao*p.duracao*fps)
    inicios=[ceil(x*p.duracao*fps-1e-8) for x in momentos(d)]
    if p.duracao*fps<8 or (d.cortes and (p.duracao*fps<18 or len(set(inicios))!=4)):
        raise ValueError('DIRECAO_TEMPO: reserve ao menos 8 quadros ou 18 com cortes.')
    for t in (frame/fps,d.ativacao*p.duracao, (d.ativacao+.12)*p.duracao):
        maps,_=g.estados(t)
        src=maps[d.emissor or d.ator]
        x,y=src.ponto(d.ancora)
        if src.alfa<.05 or not (0<=x<tela[0] and 0<=y<tela[1]):
            raise ValueError('DIRECAO_ORIGEM: emissor invisível ou fora da tela durante a ativação.')
    avisos=[]
    if not d.ambiente:avisos.append('Efeito espacial desligado. Permanecem luz e atuação. Para deformação use fundo separado.')
    if not d.rosto:avisos.append('Sem peças de rosto. Expressões dependem das poses fornecidas.')
    if not d.dedos:avisos.append('Sem articulação dos dedos. O poder segue a âncora.')
    if not d.adversario:avisos.append('Sem segundo papel declarado. Confira a reação se for um duelo.')
    return dict(estilo=d.estilo,ativacao_s=round(p.duracao*d.ativacao,5),
                cortes_s=[round(x/fps,6) for x in inicios[1:]],
                recursos=recursos(d),rosto=list(d.rosto),dedos=list(d.dedos),avisos=avisos,
                revisar='Confira o gesto antes do disparo, a reação do adversário e o contato. Use auditar_anime com caixas por ator.')

class Diretor:
    """Render in scene coordinates. All motion, including debris, is seekable."""
    def __init__(self,p,w,h):
        self.d=d=p.direcao
        self.duration=p.duracao
        self.w,self.h=w,h
        _,color,self.rotation=GESTOS[d.estilo]
        self.rgb=np.array(list(bytes.fromhex((d.cor or color)[1:])),dtype=np.float32)/255
        self.bgxy=np.meshgrid(np.linspace(0,w-1,min(448,w),dtype='f'),
                              np.linspace(0,h-1,min(300,h),dtype='f'))
        self.D=float(np.hypot(w,h))
        self.seed=p.semente
        self.sparks=np.random.default_rng(p.semente).random((196,5))
        self.palette={'expansao':(1.6,.13), 'descarga':(3.2,.045),'vortice':(2.1,.36)}[d.estilo]

    def ponto(self,maps):
        return maps[self.d.emissor or self.d.ator].ponto(self.d.ancora).astype('f')

    def fase(self,t):
        d=self.d
        v=t/self.duration
        phase=(v-d.ativacao)/(1-d.ativacao)
        charge=max(0,min(1,(v/d.ativacao-.22)/.78))
        flash=abertura=0.
        if phase>=0:
            flash=1/(1+(phase*17)**2)
            abertura=1-(1-min(1,phase*1.8))**3
        return phase,charge,flash,abertura

    def espaco(self,img,maps,t):
        u,_,_,a=self.fase(t)
        if u<=0 or not self.d.ambiente:return
        # An advancing front refracts the actual plate. The actors are drawn later.
        origin=self.ponto(maps)
        x,y=self.bgxy
        xx=(x-origin[0])/self.h
        yy=(y-origin[1])/self.h
        r=np.hypot(xx,yy)
        az=np.arctan2(yy,xx)
        speed,twist=self.palette
        radius=a*(self.D/self.h+.24)
        irregular=.055*np.sin(7*az+9*u)+.027*np.sin(13*az-7*u)
        dist=r-radius*(1+irregular)
        shell=np.exp(-np.square(dist/.048))
        inner=np.clip(.5-dist*11,0,1)
        turn=twist*inner*np.sin(4*r-u*speed)*a*3
        stretch=1+.09*shell+.03*inner*np.sin(26*r-16*u)
        c,s=np.cos(turn)*stretch,np.sin(turn)*stretch
        mx=origin[0]+self.h*(c*xx-s*yy)
        my=origin[1]+self.h*(s*xx+c*yy)
        # Three independently advected bands, narrow shell and deep colored interior.
        haze=np.zeros_like(x)
        for j in (1,2,3):
            swirl=az*j*3+10*r-u*speed*(1+j)
            haze+=np.maximum(0,np.cos(swirl)+.21*np.sin(33*r+5*az))**6/(j*3)
        tint=self.rgb*(.62 if self.d.estilo=='descarga' else 1.)
        shine=(64*haze*inner+128*shell)*self.d.intensidade
        weight=np.clip(1-inner*(.61+.22*a),.12,1)
        size=(self.w,self.h)
        warped=cv.remap(img,cv.resize(np.float32(mx),size),cv.resize(np.float32(my),size),
                        cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT_101)
        # Preserve the exterior exactly until the wave arrives.
        lit=cv.multiply(warped,cv.cvtColor(cv.resize(weight,size),cv.COLOR_GRAY2RGB),dtype=cv.CV_8U)
        field=shine[:,:,None]*tint+inner[:,:,None]*np.float32([5,5,15])
        bg=cv.add(lit,cv.resize(np.clip(field,0,255).astype('uint8'),size))
        mask=cv.resize(np.float32(np.clip(1.5-dist*14,0,1)),size)
        cv.copyTo(bg,(mask>0).astype('uint8'),img)
        self.raios(img,u,origin,radius*self.h)
        if self.d.estilo=='descarga':
            self.descarga(img,t,origin,radius*self.h)

    def descarga(self,img,t,origin,radius):
        rng=np.random.default_rng(self.seed+int(t*12))
        overlay=np.zeros_like(img)
        for i in range(8):
            a=i*pi/4+sin(t*4+i)*.25
            direction=np.array([np.cos(a),np.sin(a)])
            normal=np.array([-direction[1],direction[0]])
            length=min(radius,self.h*(.28+rng.random()*.7))
            x=np.linspace(0,1,23)
            y=rng.normal(0,.044,len(x))*np.sin(pi*x)
            pts=np.int32(origin+length*(x[:,None]*direction+y[:,None]*normal))
            width=max(1,round(self.h/430))
            color=tuple((self.rgb*230).tolist())
            cv.polylines(overlay,[pts],False,color,width*2,cv.LINE_AA)
            cv.polylines(overlay,[pts],False,(241,249,255),width,cv.LINE_AA)
            j=int(rng.integers(5,15))
            forks=pts[j:j+7]+np.int32(np.linspace(0,.14*length,7)[:,None]*normal)
            cv.polylines(overlay,[forks],False,color,width,cv.LINE_AA)
        small=cv.resize(overlay,(max(3,self.w//4),max(3,self.h//4)),interpolation=cv.INTER_AREA)
        aura=cv.resize(cv.GaussianBlur(small,(9,9),1.9),(self.w,self.h))
        cv.addWeighted(img,1,aura,.98*self.d.intensidade,0,dst=img)
        cv.addWeighted(img,1,overlay,.7*self.d.intensidade,0,dst=img)

    def raios(self,img,u,origin,radius):
        # Perspective projection. Near particles travel farther and have longer streaks.
        speed,_=self.palette
        zrate=speed*.92
        for idx,(x,y,z,m,n) in enumerate(self.sparks):
            depth=.09+(z-u*zrate)%1.7
            theta=x*2*pi+self.rotation*u*(1.5+m)/depth
            if self.d.estilo=='vortice':
                theta=(idx%3)*2*pi/3+4.8*y/depth+u*4+x*.25
            rad=(.06+.53*y)*self.h/depth
            if rad>radius or rad>self.D:continue
            length=min(.42, (.014+.068*m)*speed/depth)
            prev=theta-self.rotation*length*(2.8 if self.d.estilo=='vortice' else .23)
            p1=origin+rad*np.array([np.cos(theta),np.sin(theta)])
            p2=origin+rad*(1-length)*np.array([np.cos(prev),np.sin(prev)])
            glow=min(1,(1.85-depth)*.95)*self.d.intensidade
            color=tuple(np.minimum(255,(self.rgb*192+58*n)*glow).tolist())
            cv.line(img,tuple(np.rint(p1).astype(int)),tuple(np.rint(p2).astype(int)),
                    color,max(1,round(.00125*self.h/depth)),cv.LINE_AA)

    def luz(self,img,maps,t):
        u,charge,flash,opening=self.fase(t)
        if not charge:return
        x,y=self.bgxy
        ox,oy=self.ponto(maps)
        r2=((x-ox)**2+(y-oy)**2)/(self.h*self.h)
        intensity=self.d.intensidade
        pulse=charge**2*(.78+.12*sin(28*t)+.1*sin(54*t))
        core=np.exp(-r2/(.004+.04*flash))
        falloff=np.exp(-r2/(.035+opening*.68))
        field=core*(115*pulse+45*flash)+falloff*(33*pulse+54*flash)
        if u>=0:
            field+=flash*32
        light=cv.resize(field,(self.w,self.h))[:,:,None]
        # Soft shoulder preserves ink detail and avoids clipping the whole cel.
        scales=np.minimum(.9,light*(self.rgb*.78+.22)*(intensity/255))
        img[:]=np.rint(img+(255-img)*scales).astype('uint8')

    def camera(self,img,maps,t):
        d=self.d
        _,a,b,c=momentos(d)
        _,_,face,hand,response=PLANOS[d.estilo]
        f=t/self.duration
        if f<a:
            target=maps[d.ator].ponto(d.olhar)
            z=face
        elif f<b:
            target=self.ponto(maps)
            z=hand
        elif f<c:
            return img
        elif d.adversario:
            target=maps[d.adversario].ponto(d.olhar)
            z=response
        else:
            target=maps[d.ator].ponto(d.olhar)
            z=1.34
        center=np.array([self.w,self.h])*.5
        target=np.clip(target,center/z,2*center-center/z)
        m=np.column_stack((np.eye(2)*z,center-z*target))
        return cv.warpAffine(img,m,(self.w,self.h),flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
