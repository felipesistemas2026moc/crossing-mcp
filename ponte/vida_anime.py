"""Ambiente determinístico em dois passes para os desenhos e o elenco articulado."""
from math import cos,sin,pi
from typing import Annotated
import cv2 as cv
import numpy as np
from pydantic import Field,validate_call
import filme as f
from roteiro2d import VidaAnime

class Ambiente:
    def __init__(self,parametros,w,h,semente):
        self.p=parametros
        self.w,self.h=w,h
        self.unit=max(1,round(h/620))
        rng=np.random.default_rng(semente)
        self.rain=rng.random((round(520*self.p.chuva),5))
        self.leaves=rng.random((round(45*self.p.folhas),5))
        self.shocks=[rng.random((round(e.intensidade*34),4)) for e in self.p.impactos]
        self.x,self.y=np.meshgrid(np.linspace(0,1,min(w,320),dtype='f'),
                                  np.linspace(0,1,min(h,180),dtype='f'))
        self.row=np.arange(w,dtype='f')
        self.col=np.arange(h,dtype='f')[:,None]

    def _mover(self,img,t):
        p=self.p
        x,y=self.x,self.y
        dx=np.zeros_like(x)
        dy=np.zeros_like(x)
        if p.vegetacao_ate and p.vento:
            mask=np.clip(1-y/p.vegetacao_ate,0,1)**1.4
            dx+=p.vento*mask*(.008*np.sin(2.1*t+5*x)+.003*np.sin(4*t+18*x+12*y))
            dy+=p.vento*mask*.003*np.sin(3*t+32*x-7*y)
        if p.reflexo:
            z=np.clip((y-p.linha_agua)/(1-p.linha_agua),0,1)
            amp=p.reflexo*np.minimum(1,8*z)*(.4+.6*z)
            dx+=amp*.004*np.sin(9*x+72*z+3*t)
            dy+=amp*(.008*np.sin(49*z+2.5*t+7*x)+.003*np.sin(117*z-4*t-11*x))
        if p.reflexo or (p.vegetacao_ate and p.vento):
            mx=cv.resize(dx*self.w,(self.w,self.h))+self.row
            my=cv.resize(dy*self.h,(self.w,self.h))+self.col
            img[:]=cv.remap(img,mx,my,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT101)
        if p.luz:
            v=.5+.5*np.cos(18*x+6*y+.85*t+np.sin(12*y+1.2*t))
            field=cv.resize((23*p.luz*v**4*(1-.75*y)).astype('uint8'),(self.w,self.h))
            cv.add(img,cv.cvtColor(field,cv.COLOR_GRAY2RGB),dst=img)

    def _ar(self,img,t,near):
        p,w,h=self.p,self.w,self.h
        if len(self.rain):
            layer=img.copy()
            for x,y,r,s,d in self.rain:
                if (d>.72)!=near:continue
                speed=(.65+.63*d+.3*r)
                yy=(y+t*speed)%1.1-.05
                xx=(x+.21*p.vento*t*speed)%1.1-.05
                length=h*(.012+.045*d)
                pt=(int(xx*w),int(yy*h))
                cv.line(layer,pt,(int(pt[0]+p.vento*length*.3),int(pt[1]+length)),
                        (171,197,216),self.unit,cv.LINE_AA)
            a=.32 if near else .18
            cv.addWeighted(img,1-a,layer,a,0,dst=img)
        for x,y,r,s,d in self.leaves:
            if (d>.73)!=near:continue
            angle=r*2*pi+t*(1+2*d)
            u=(x+(s+.5)*p.vento*.17*t+.04*sin(angle))%1.08-.04
            v=(y+(.047+.10*d)*t+.028*cos(angle*1.4))%1.1-.05
            length=h*(.004+.011*d)
            axes=(max(1,round(length)),max(1,round(length*.47*abs(cos(angle)))))
            cv.ellipse(img,(round(u*w),round(v*h)),axes,angle*80,0,360,
                       (int(77+66*r),int(83+49*s),41),-1,cv.LINE_AA)

    def _impactos(self,img,t,near):
        h,w=self.h,self.w
        for event,grains in zip(self.p.impactos,self.shocks):
            dt=t-event.segundo
            if not 0<=dt<.94:continue
            x,y=round(event.ponto[0]*w),round(event.ponto[1]*h)
            force=event.intensidade
            if event.tipo=='luz':
                if near or dt>=.32:continue
                glow=np.exp(-((self.x-event.ponto[0])**2*(w/h)**2+(self.y-event.ponto[1])**2)/(.022+dt*.17))
                glow=cv.resize(glow*min(125,88*force)*(1-dt/.32)**2,(w,h))
                cv.add(img,cv.cvtColor(glow.astype('uint8'),cv.COLOR_GRAY2RGB),dst=img)
                continue
            wet=event.tipo=='agua'
            layer=img.copy()
            if wet and not near:
                for start in (0,.12,.28):
                    if dt>start:
                        rad=h*force*.29*(dt-start)**.72
                        cv.ellipse(layer,(x,y),(int(rad),int(rad*.21)),0,0,360,(161,211,226),self.unit,cv.LINE_AA)
            for r,s,d,k in grains:
                if (d>.62)!=near:continue
                age=dt-.055*k
                if age<0 or age>.24+.63*d:continue
                u=(2*r-1)*force*(.20+.48*k)
                v=(.26+.72*s)*force**.5
                px=x+h*(u*age+self.p.vento*.13*age**2)
                py=y+h*(1.27*age**2-v*age if wet else -.18*v*age**.6)
                if wet and py>y:continue
                pos=int(px),int(py)
                if wet:
                    cv.line(layer,pos,(int(px-h*.012*u),int(py-h*.012*(2.54*age-v))),
                            (192,226,252),self.unit,cv.LINE_AA)
                else:
                    cv.circle(layer,pos,round(h*(.003+.022*age)*(.4+d)),(188,157,119),-1,cv.LINE_AA)
            a=(.78 if wet else .38)*(1-dt/.94)
            cv.addWeighted(img,1-a,layer,a,0,dst=img)

    def fundo(self,img,t):
        self._mover(img,t+self.p.fase)
        self._ar(img,t+self.p.fase,False)
        self._impactos(img,t,False)

    def frente(self,img,t):
        self._ar(img,t+self.p.fase,True)
        self._impactos(img,t,True)

@validate_call
def animar_ambiente(projeto:f.Id,cena:Annotated[int,Field(ge=1)],ambiente:VidaAnime,
                    validar_apenas:bool=True)->dict:
    """Adicione vento, chuva, água, folhas e impactos em um plano anime ou mocap. Coordenadas em fração da tela, tempos na fonte. fase mantém o clima entre cortes. Salve nova revisão com validar_apenas=false."""
    film,_=f.abrir(projeto)
    if cena>len(film.cenas):raise ValueError('AMBIENTE_CENA: cena inexistente.')
    data=film.model_dump()
    c=data['cenas'][cena-1]
    if c['fonte'] not in ('@mocap','@plano'):
        raise ValueError('AMBIENTE_CENA: escolha @plano anime ou @mocap com fundo.')
    target=c['plano'] if c['plano'] else c
    end=c['inicio']+c['duracao']*c['velocidade']
    if any(not c['inicio']<=e.segundo<end for e in ambiente.impactos):
        raise ValueError('AMBIENTE_TEMPO: impacto fora do trecho visível.')
    target['ambiente_anime']=ambiente.model_dump()
    new=f.Filme.model_validate(data)
    result=dict(cena=cena,validar_apenas=validar_apenas,impactos=len(ambiente.impactos))
    if not validar_apenas:result.update(f.salvar(new,projeto))
    return result
