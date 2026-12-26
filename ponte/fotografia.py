"""Cortes, ponto de vista, exposição e composição da ação no relógio da sequência."""
from math import sin, cos, pi, exp, hypot

import cv2 as cv
import numpy as np
from PIL import Image

from acao import curva, pulso, sat
from filme import Tomada

# As chaves pertencem à coreografia original. Um corte impede a interpolação
# desde a tomada anterior. A direção do cliente usa o tempo real do clipe.
CINEMA=tuple(Tomada(segundo=t,alvo=a,escala=z,x=x,y=y,giro=g,inclinacao=b,corte=c)
    for t,a,z,x,y,g,b,c in (
    (0.,'olhar_hana',.74,-.06,-.032,-4,0,1),
    (.41,'olhar_hana',1.06,-.04,0,-1,0,0),
    (.42,'hana',1.07,-.15,0,-3,0,1),
    (.81,'geral',1.02,0,0,0,.06,0),
    (1.41,'geral',.95,0,0,1,.09,0),
    (1.68,'contato',1.1,0,.022,3,.055,0),
    (1.97,'geral',.92,0,0,0,0,0),
    (2.41,'geral',.96,0,0,-4,.045,0),
    (2.56,'contato',1.11,0,.04,-6,.075,0),
    (2.81,'geral',.96,0,0,-1,0,0),
    (2.82,'olhar_vesper',.77,.08,0,3,0,1),
    (3.09,'olhar_vesper',1.05,.04,0,1,0,0),
    (3.10,'geral',.9,0,0,-3,.08,1),
    (3.38,'contato',1.04,0,0,-5,.085,0),
    (3.65,'geral',.91,0,0,-1,.03,0),
    (3.94,'geral',.97,0,.03,0,.13,0),
    (4.61,'geral',.86,0,-.03,7,.085,0),
    (5.05,'geral',.93,0,0,1,0,0),
    (5.24,'contato',1.04,0,.033,-5,-.04,0),
    (5.85,'geral',.84,0,0,0,0,0),
    (6.02,'pouso',1.,-.072,0,3,0,1),
    (6.32,'pouso',.93,-.04,.04,0,0,0),
    (6.33,'geral',.84,0,0,0,.045,1),
    (6.88,'geral',.90,0,0,-3,.085,0),
    (7.32,'contato',1.12,0,.035,5,.105,0),
    (7.71,'geral',.89,0,0,1,.05,0),
    (8.44,'geral',.94,0,0,0,0,0),
    (9.,'geral',1.02,0,0,0,0,0)))


def relogio(segundo,golpes,config):
    from duelo import CONTATOS,tempo
    passo=tempo(segundo,golpes)
    if not config or config.hitstop==0:return passo
    for i,alvo in enumerate(golpes or CONTATOS):
        dt=segundo-alvo
        # A sustentação preserva o tempo absoluto dos contatos seguintes e o som.
        pausa=(config.hitstop-.5)/60
        if -.009<=dt<=pausa:return CONTATOS[i]
        if pausa<dt<pausa+.135:
            return CONTATOS[i]+(passo-CONTATOS[i])*curva(pausa,pausa+.135,dt)
    return passo


def chaves(lista,t,calcular):
    if t<=lista[0].segundo:return calcular(lista[0])
    for a,b in zip(lista,lista[1:]):
        if t<b.segundo:
            if b.corte:return calcular(a)
            u=curva(a.segundo,b.segundo,t)
            return tuple(x+(y-x)*u for x,y in zip(calcular(a),calcular(b)))
    return calcular(lista[-1])


def enquadrar(segundo,t,relogio_real,w,h,config):
    from duelo import visor,ator,CONTATOS,salto
    original=visor(t,w,h)
    if not config:return (*original,0.,0.)
    cam,s,chao=original
    def quadro(q):
        alvo=q.alvo
        if alvo=='geral':
            a,z,y=cam,s,chao
        elif alvo=='contato':
            z=min(w*.54,h*.965)
            a=0.
            y=h*.47+(salto(t)+.59)*z
        else:
            lado=-1 if 'vesper' in alvo else 1
            p=ator(t,lado,0,(0.,1.,0.))
            if alvo.startswith('olhar'):
                x,y0=p['cabeca']
                a=(x+.04)*lado
                z=min(h*6.25,w*5.3)
                y=h*.5-y0*z
            elif alvo=='pouso':
                a=p['quadril'][0]*lado
                z=min(h*1.91,w*1.58)
                y=h*.79+salto(t)*z
            else:
                a=(p['quadril'][0]+.16)*lado
                z=min(h*1.12,w*.86)
                y=h*.48-(p['peito'][1]+.104)*z
        # O zoom é feito em torno do centro da composição.
        y=(y-h*.5)*q.escala+h*(.5+q.y)
        z*=q.escala
        return a-q.x*w/z,z,y,q.giro,q.inclinacao
    if config.tomadas:
        base=chaves(config.tomadas,segundo,quadro)
    elif config.estilo=='cinema':
        base=chaves(CINEMA,relogio_real,quadro)
    else:base=(*original,0.,0.)
    a,z,y,g,b=base
    golpe=sum(sin((relogio_real-m)*66)*exp(-14*(relogio_real-m)) for m in CONTATOS if m<=relogio_real)
    return a+config.tremor*golpe*.013,z,y+h*.016*golpe*config.tremor,g+.62*golpe*config.tremor,b


def criar_fundo(arena,t,visao,energia,config):
    cam,s,chao,_,inclinacao=visao
    w,h=arena.w,arena.h
    if config and config.passe not in ('final','fundo'):return Image.new('RGB',(w,h))
    if getattr(arena,'integral',False):
        return Image.fromarray(arena.panorama.copy())
    # Um close usa o fundo distante fora de foco. O tamanho do rosto não deve
    # ampliar artificialmente a geometria do piso e dos efeitos distantes.
    if config and s>h*2.25:
        a=cv.resize(arena.panorama,(max(4,w//10),max(4,h//10)),interpolation=cv.INTER_AREA)
        a=cv.GaussianBlur(a,(0,0),max(1.2,h*.002))
        return Image.fromarray(cv.resize(a,(w,h)))
    img=arena.quadro(t,cam,s,chao,energia,inclinacao)
    if not config or not config.velocidade_fundo:return img
    velocidade=sum(pulso(t,ti,k) for ti,k in ((.66,.18),(1.48,.18),(3.8,.12),(4.93,.28),(6.82,.28),(7.71,.21)))
    raio=round(sat(velocidade)*config.velocidade_fundo*.023*w)
    if raio<1:return img
    pixels=np.asarray(img)
    linhas=cv.blur(pixels,(2*raio+1,1))
    return Image.fromarray(cv.addWeighted(pixels,.31,linhas,.69,0))


def arrastar(img,atual,anterior,cor,forca):
    """Faixas afuniladas que ligam os contornos do braço ao punho anterior."""
    s=atual['s']
    x,y=atual['mao']
    u,v=anterior['mao']
    d=hypot(u-x,v-y)
    if d<.062*s or d>1.55*s:return
    k=min(1.,d/(s*.34))*forca
    from PIL import ImageDraw
    pincel=ImageDraw.Draw(img,'RGBA')
    nx,ny=-(v-y)/d,(u-x)/d
    for a in (-.049,-.028,.004,.031,.05):
        larg=.015*s*k
        f=s*(a+.013*sin(128*a))
        pts=[(x+nx*(f-larg),y+ny*(f-larg)),(x+nx*(f+larg),y+ny*(f+larg)),
             (u+nx*f*1.8,v+ny*f*1.8)]
        pincel.polygon(pts,(*cor,int(150*k)))


def raios(luz,t,energia,ruido,config):
    if config is None or config.linhas<=0:return
    h,w=luz.shape[:2]
    k=max(energia*.76,pulso(t,1.29,.18),pulso(t,4.96,.17),pulso(t,7.06,.21))*config.linhas
    if k<.03:return
    for i,(ang,v,compr,brilho,larg) in enumerate(ruido):
        a=ang*pi*2
        x=w*.5*cos(a)
        y=h*.5*sin(a)
        r=(1.08+.51*((v+t*(2+v))%1.))
        u=r-(.18+.38*compr)*k
        cv.line(luz,(round(w*.5+x*r),round(h*.5+y*r)),(round(w*.5+x*u),round(h*.5+y*u)),
                tuple(int(q*k*brilho) for q in (204,181,140)),max(1,round(h*.002*larg)),cv.LINE_AA)


def compor(base,luz,config,intensidade,energia,angulo,impacto):
    h,w=base.shape[:2]
    passe=config.passe if config else 'final'
    if passe=='mascara':
        mask=cv.threshold(cv.cvtColor(base,cv.COLOR_RGB2GRAY),3,255,cv.THRESH_BINARY)[1]
        base=cv.cvtColor(mask,cv.COLOR_GRAY2RGB)
    if passe in ('final','efeitos'):
        mini=cv.resize(luz,(max(2,w//5),max(2,h//5)),interpolation=cv.INTER_AREA)
        glow=cv.resize(cv.GaussianBlur(mini,(0,0),max(1,h*.004)),(w,h))
        fx=cv.addWeighted(luz,.81,glow,1.18,0)
        base=cv.addWeighted(base if passe=='final' else np.zeros_like(base),1.,fx,intensidade,0)
    if abs(angulo)>.01:
        rad=abs(angulo)*pi/180
        z=cos(rad)+sin(rad)*max(w/h,h/w)
        m=cv.getRotationMatrix2D((w*.5,h*.5),angulo,z)
        base=cv.warpAffine(base,m,(w,h),flags=cv.INTER_NEAREST if passe=='mascara' else cv.INTER_LINEAR)
    if config and passe=='final':
        if config.impacto_pb and impacto:
            # Impacto de um único quadro nos dois acentos principais.
            bw=cv.threshold(cv.cvtColor(base,cv.COLOR_RGB2GRAY),116,255,cv.THRESH_BINARY)[1]
            base=cv.cvtColor(bw,cv.COLOR_GRAY2RGB)
        elif config.aberracao and energia>.12:
            base=base.copy()
            for canal,k in ((0,1),(2,-1)):
                z=1+k*.009*config.aberracao*energia
                m=cv.getRotationMatrix2D((w*.5,h*.5),0,z)
                base[:,:,canal]=cv.warpAffine(base[:,:,canal],m,(w,h),borderMode=cv.BORDER_REFLECT_101)
    return base
