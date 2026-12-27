"""Ilustração astronômica procedural em radiância relativa. Sem imagens ou rede externas."""
from math import pi,sin,cos,exp,hypot
import cv2 as cv
import numpy as np
import pranchas

def clip(a):return np.clip(a,0,1)
def ease(t):
    u=clip(t)
    return u*u*(3-2*u)

def ruido(rng,n,base,oitavas,p=.60):
    out=np.zeros((n,n),'f')
    for i in range(oitavas):
        k=min(n,base*2**i)
        out+=cv.resize(rng.standard_normal((k,k),dtype=np.float32),(n,n),interpolation=cv.INTER_CUBIC)*p**i
        if k==n:break
    return (out-out.mean())/(out.std()+1e-6)

def amostra(img,x,y):
    return cv.remap(img,np.asarray(x,dtype='f'),np.asarray(y,dtype='f'),cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)

def grad(luz,r,g,b):
    return np.dstack((luz*r,luz*g,luz*b)).astype('f',copy=False)

def glow(rgb,h):
    small=cv.resize(rgb,(max(4,rgb.shape[1]//5),max(4,h//5)),interpolation=cv.INTER_AREA)
    glow=cv.GaussianBlur(np.maximum(small-.24,0),(0,0),max(.65,h/370))
    fog=cv.GaussianBlur(glow,(0,0),max(1.,h/80))
    line=cv.GaussianBlur(glow,(0,0),max(1.,h/32),sigmaY=.7)
    rgb+=cv.resize(.30*glow+.13*fog+.07*line,(rgb.shape[1],h))
    return np.uint8(255*np.power(1-np.exp(-np.maximum(rgb,0)),.74))

def fase(t,p):
    f=p.evento
    u=clip((t/p.duracao-f)/(1-f))
    return float(u),float((u**.74)*.452)

class Universo:
    def __init__(self,p,w,h):
        self.p,self.w,self.h=p,w,h
        if p.tipo=='planeta':
            from planeta import Planeta
            self.voo=Planeta(p,w,h)
            return
        rng=np.random.default_rng(p.semente)
        y,x=np.mgrid[:h,:w].astype('f')
        self.X,self.Y=x,y
        x=(x-w*.5)/h;y=(y-h*.5)/h
        self.x,self.y=x,y
        self.r=np.hypot(x,y)+1e-6
        self.ang=np.arctan2(y,x)
        self.n=ruido(rng,1024,6,9,.76)
        self.m=ruido(rng,1024,12,8,.74)
        self.fino=ruido(rng,1024,56,6,.69)
        self.plasma=ruido(rng,1024,12,8,.84)
        self.map=None if not p.textura else pranchas.carregar(p.textura,False).astype('f')/255.
        self.luz=rng.random((2200,5),dtype=np.float32)
        self.raios=rng.random((460,4),dtype=np.float32)
        if p.fundo:
            img=pranchas.carregar(p.fundo,False)
            z=max(w/img.shape[1],h/img.shape[0])
            self.bg=cv.warpAffine(img,np.float32([[z,0,(w-img.shape[1]*z)/2],[0,z,(h-img.shape[0]*z)/2]]),(w,h)).astype('f')/255
            self.bg=-np.log(1-np.minimum(self.bg,.998)**(1/.74))
        else:
            ne=amostra(self.n,515+570*x,240+600*y)
            faixa=np.exp(-((y-.34*x+.062*ne+.12)*3.8)**2)
            gas=faixa*clip((ne+1.2)*.31)**2*(.9+.3*amostra(self.fino,500+x*341,500+y*430))
            self.bg=grad(.0014+gas*.021,.55+.66*clip(ne),1.12,2.5)
            poeira=np.zeros_like(self.bg)
            for _ in range(int(w*h/210)):
                a,b=int(rng.uniform(0,w)),int(rng.uniform(0,h))
                br=.013+rng.power(.19)**5*.5
                cor=(1.,.77,.52) if rng.random()<.22 else (.65,.81,1.)
                poeira[b,a]=np.multiply(cor,br)
                if br>.39:
                    cv.circle(poeira,(a,b),max(1,h//560),tuple(2*k for k in cor),-1)
            self.bg+=poeira+cv.GaussianBlur(poeira,(0,0),1.6)*.86
        # Cada filamento tem raio e velocidade próprios no referencial ejetado.
        aa=amostra(self.n,400+179*x/self.r,470+179*y/self.r)
        bb=amostra(self.fino,400+96*x/self.r,470+96*y/self.r)
        self.frente=1+.054*aa+.017*bb+.052*np.sin(3*self.ang+.65)+.029*np.sin(7*self.ang)
        self.risco=clip((aa*.37+.44))**2*(.7+.3*np.sin(39*self.ang+bb))
        self.sementes=rng.random((19,4)).tolist()

    def superficie(self,t,raio):
        x,y=self.x/raio,self.y/raio
        rho=self.r/raio
        z=np.sqrt(clip(1-rho*rho))
        lon=np.arctan2(x,z+.0001)+t*.43
        lat=np.arcsin(np.clip(y,-1,1))
        a=lon*161+450;b=lat*182+500
        gases=amostra(self.n,a,b)
        g=amostra(self.plasma,a+gases*9+5*t,b+np.sin(t)*12)
        gran=amostra(self.fino,2*a+g*11-5*t,2*b+gases*7)
        br=(.36+.64*z)*np.maximum(.14,1.12+.32*g+.33*gran+.18*gases)
        lum=grad(br,2.1,.48*br+.1,.042*br*br)
        if self.map is not None:
            H,W=self.map.shape[:2]
            lum*=.38+amostra(self.map,(lon/(2*pi)+.5)*W,(lat/pi+.5)*(H-1))
        return lum,clip((1-rho)*raio*self.h+.6),g

    def estrela(self,t):
        s=t*self.p.velocidade
        l,m,g=self.superficie(s,.31)
        atm=np.exp(-np.abs(self.r-.31)*28)*(.68+.31*np.sin(self.ang*23+g+s*2))
        bg=self.bg+grad(atm,.97,.26,.047)
        layer=np.zeros_like(bg)
        for i,(a,b,c,d) in enumerate(self.sementes):
            u=(d+s*.15)%1.
            ang=np.linspace(a*6.28,a*6.28+.16+.28*c,110)
            r=.298+(.045+b*.109)*np.sin(np.linspace(0,pi,110))**.72*sin(pi*u)
            r+=.004*np.sin(ang*107+s*3)
            pts=np.int32(np.stack((self.w*.5+self.h*r*np.cos(ang),self.h*(.5+r*np.sin(ang))),axis=1))
            cv.polylines(layer,[pts],False,(2.3,.73,.08),max(1,self.h//390))
        bg+=layer+.55*cv.GaussianBlur(layer,(0,0),max(1,self.h*.005))
        # Corte em cunha mostra o núcleo em escala ilustrativa.
        cut=clip((.39-np.abs(self.ang+.18))*160)*m
        interior=grad(np.maximum(.12,.48+.076*g+.16*np.sin(self.r*91))*m,1.7,.48,.04)+grad((1+.17*sin(t*11))*np.exp(-self.r**2/.008),6.,2.9,.87)
        l+=cut[:,:,None]*(interior-l)
        return bg+(l-bg)*m[:,:,None]

    def supernova(self,t):
        p=self.p
        u,R=fase(t,p)
        dt=t-p.evento*p.duracao
        r,x,y=self.r,self.x,self.y
        s=t*p.velocidade
        flash=exp(-abs(dt)*(28 if dt<0 else 8.2))
        if dt<0:
            q=float(ease(t/(p.evento*p.duracao)))
            rad=.127-.105*q**2.6
            surf,m,g=self.superficie(s,rad)
            surf*=1+q**5*5
            surf[:,:,1:]+=q**4*surf[:,:,:1]*.55
            shell=np.exp(-np.abs(r-rad)*32)*(.63+.36*np.sin(self.ang*21+s+g))
            ray=np.exp(-r*9)*self.risco*(1+q*q)
            bg=self.bg+grad(shell+ray,1.,.28+.33*q,.05+.31*q)
            bg+=(surf-bg)*m[:,:,None]
        else:
            # Gás em expansão, dobras frias e jatos de plasma.
            scale=max(.027,R)
            a=x/scale;b=y/scale
            q=r/scale
            n=amostra(self.n,416+a*206+11*s,420+b*206-7*s)
            v=amostra(self.m,360+a*139-8*s,530+b*139+6*s)
            # The slow lobes expand more densely than the fast bipolar plumes.
            bulge=1+.088*np.cos(2*self.ang+.67)+.042*np.sin(5*self.ang-.73+u)
            d=q/np.maximum(.52,bulge*self.frente+.035*n+.02*v)
            fil=amostra(self.plasma,490+215*a+n*15+v*7,520+214*b+v*17-n*6)
            dust=amostra(self.fino,480+178*a+fil*6+12*s,540+178*b-n*19)
            d+=.018*fil+.009*dust
            shock=(np.exp(-np.abs(d-1)*92)+.28*np.exp(-np.abs(d-1)*25))*clip(.79+.32*fil)
            outer=np.exp(-((d-.84)*4.9)**2)
            folds=clip(1-np.abs(.72*fil+.24*v+.52*dust)*1.8)**2
            filaments=(folds*.84+np.exp(-np.abs(fil-.82)*6.3)+.18)*clip(.58+.37*n+.28*v)
            inner=np.exp(-((d-.51)*3.3)**2)
            hot=np.maximum(.0,.56+.21*fil+.25*dust+.16*n)**2
            jets=clip(.56+.47*np.sin(self.ang*2+1.5))**4
            gold=(shock*(.19+hot*.41)+outer*filaments*1.47+hot*outer*.45)*(.8+jets)
            cold=(inner*(.18+.63*filaments+.54*hot)+.18*shock)*(.8+jets*.5)
            bg=self.bg+grad(gold,1.65,.32+.19*hot,.067)+grad(cold,.082,.63,1.58)
            bg+=grad(self.risco*np.exp(-d*1.72)*clip(1.8-d)*(.36+jets),.9,.34,.13)
            bg+=grad(np.exp(-d*6.9)*(1.8-u)*2.6,.5,.85,1.37)
            bg+=grad(.021/(.001+140*r*r)*(.28+exp(-u*10)),.66,.88,1.21)
            campo=np.zeros_like(bg)
            # Curved wakes sample earlier positions on the very same trajectory.
            a1,b1,c1,e1=self.raios.T[:, :, None]
            history=u*np.linspace(1,.875,6,dtype='f')
            angle=2*pi*a1+.54*history*(e1-.5)+.023*np.sin(18*history+25*b1)
            radius=.452*history**.74*(.2+1.34*b1**.84)*(1+.1*np.cos(2*angle+.67))
            trail=np.stack((self.w*.5+self.h*radius*np.cos(angle),
                            self.h*.5+self.h*radius*np.sin(angle)),axis=-1)
            paths=np.int32(np.rint(trail*16))
            for path,(_,_,c1,e1) in zip(paths,self.raios):
                brightness=.1+1.74*float(c1)**4
                color=(.86,.58,.31) if e1<.76 else (.28,.52,1.)
                tint=tuple(k*brightness for k in color)
                cv.polylines(campo,[path],False,tuple(.16*k for k in tint),1,shift=4)
                cv.polylines(campo,[path[:3]],False,tuple(.43*k for k in tint),1,shift=4)
                cv.circle(campo,tuple(path[0]),int(16*c1**8*self.h/355),tint,-1,shift=4)
            bg+=campo*(.91-.47*u)
        pulse=flash*(np.exp(-r*8.6)*(5.6+5*self.risco)+1.63*np.exp(-np.abs(y)*190-np.abs(x)*2))
        bg+=grad(pulse,.67+.29*self.risco,.86,1.)
        # Compress peak radiance without clipping the entire hot core to white.
        if flash>.0001:
            bg/=1+.195*flash*np.max(bg,axis=2,keepdims=True)
        return bg

    def buraco_negro(self,t):
        x,y,r=self.x,self.y,self.r
        t*=self.p.velocidade
        k=.014/np.maximum(.009,r**2)
        bg=amostra(self.bg,self.X-x*k*self.h,self.Y-y*k*self.h)
        # Anel projetado e imagem secundária comprimida do lado oculto.
        def disco(a,b):
            rr=np.hypot(a,b)+1e-6
            ang=np.arctan2(b,a)
            rot=ang-t*.44*(.28/np.maximum(.124,rr))**1.5
            tx=(rr*1100+44*np.sin(3*rot+rr*43)+t*56)
            f=amostra(self.m,tx+98*np.sin(rot),516+98*np.cos(rot))
            g=amostra(self.plasma,rr*3700+102*np.sin(rot)+95*t,256+54*np.cos(rot)+f*5)
            nu=clip((rr-.117)*45)*clip((.65-rr)*4)*(.22/np.maximum(.115,rr))**2
            linha=.14+.48*clip(.56+.28*f+.27*g)**2+.15*np.sin(rr*340+3*f+rot*2+3*t)**2
            return nu*linha*(1.15-.77*a/rr)
        til=.245+(.116*np.sin(t*.37) if getattr(self,'camera_orbital',False) else 0.)
        arco=disco(x*.86,(r-.149)*5.5)*np.exp(-((r-.175)*14)**2)
        core=clip((r-.122)*300)
        br=disco(x,y/til)*clip((r-.118)*110)+arco*clip(-y*12)
        bg*=core[:,:,None]
        bg+=grad(br,2.5,1.02+.13*br,.31+.15*br)
        bg+=grad(np.exp(-np.abs(r-.126)*510)*(.8-.47*x/r),3.7,2.05,1.)
        halo=.017*np.exp(-np.abs(r-.13)*12)
        bg+=grad(halo,1.4,.61,.32)
        v=np.abs(y)
        jet=np.exp(-((x+.045*y)/(.004+.068*v))**2)*clip((v-.14)*16)*(.27+.09*np.sin(v*108-16*t+np.sin(73*x))+.075*amostra(self.plasma,500+x*1150,420+v*580-46*t))
        bg+=grad(jet,.51,1.14,2.1)
        for a,b,c,_ in self.raios[:172]:
            s=(b-.12*t)%1
            rr=.14+.44*s
            ang=6.28*a+12/(s+.44)
            xx=rr*cos(ang);yy=rr*til*sin(ang)
            if hypot(xx,yy)>.13:
                cv.circle(bg,(round(self.w/2+xx*self.h),round((yy+.5)*self.h)),max(0,int(c*self.h/750)),(2.1,.88,.34),-1)
        return bg

    def orbita(self,t):
        p=self.p
        s=t*p.velocidade
        x=self.x/.263;y=self.y/.263
        z=np.sqrt(clip(1-x*x-y*y))
        lon=(np.arctan2(x,z+.0001)/(2*pi)+.5+s*.057)%1
        lat=np.arcsin(np.clip(y,-1,1))/pi+.5
        terra=amostra(self.n,1024*lon,1023*lat)
        if self.map is None:
            k=clip((terra-.18)*4)
            rgb=grad(1-k,.04,.23,.51)+grad(k,.25,.38,.18)
        else:
            h,w=self.map.shape[:2]
            rgb=amostra(self.map,w*lon,(h-1)*lat)
        nuvem=clip((amostra(self.plasma,1024*lon+s*9,1023*lat)-.46)*.66)
        rgb+=nuvem[:,:,None]*.67
        sol=clip(-.79*x-.38*y+.29*z)
        rgb*=.026+sol[:,:,None]
        rgb+=grad((1-z)**3*(sol+.13),.23,.57,1.1)
        bg=self.bg+grad(np.exp(-np.abs(self.r-.265)*191)*(.14+sol),.05,.28,.71)
        bg+=clip((.264-self.r)*self.h)[:,:,None]*(rgb-bg)
        ang=2*pi*s/p.duracao+.24
        xx=.408*cos(ang);yy=.155*sin(ang)+.13*xx
        if sin(ang)>0 or hypot(xx,yy)>.28:
            C=np.array([self.w*.5+xx*self.h,(yy+.5)*self.h])
            for j in (-1,1,0):
                box=cv.boxPoints((tuple(C+[j*.033*self.h,0]),(.026*self.h if j==0 else .04*self.h,.03*self.h if j==0 else .016*self.h),0))
                cv.fillConvexPoly(bg,box.astype('i'),(.73,.63,.48) if j==0 else (.11,.27,.57))
                cv.polylines(bg,[box.astype('i')],True,(.71,.85,1.2),1)
        # A estação transmite uma frente esférica à velocidade definida na cena.
        ang0=2*pi*p.evento*p.velocidade+.24
        x0=.408*cos(ang0);y0=.155*sin(ang0)+.13*x0
        u=(t/p.duracao-p.evento)/(1-p.evento)
        if u>=0:
            dx=self.x-x0;dy=self.y-y0
            bg+=grad(np.exp(-np.abs(np.hypot(dx,dy)-u*1.16)*330)*(1-u),.18,1.,1.9)
            bg+=grad(np.exp(-((dx+u*x0)**2+(dy+u*y0)**2)*17500),1.1,2.,3.)
        return bg

    def voo_luz(self,t):
        bg=self.bg.copy()
        for x,y,z,c,_ in self.luz:
            q=.045+(z-t*.29*self.p.velocidade)%1
            a=(x-.5)*self.h;b=(y-.5)*self.h
            r=1/(q+.032*self.p.velocidade)
            u=float((1-q)**2*(c+.06))
            cv.line(bg,(round(self.w*.5+a*r),round(self.h*.5+b*r)),(round(self.w*.5+a/q),round(self.h*.5+b/q)),(.52*u,.84*u,1.48*u),1)
        return bg

    def quadro(self,t):
        if self.p.tipo=='planeta':return self.voo.quadro(t)
        return glow(getattr(self,self.p.tipo)(t),self.h)
