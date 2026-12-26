"""Cenas nativas determinísticas. Esfera, plano dos anéis e estrelas em perspectiva."""
from functools import lru_cache
import math
import cv2 as cv
import numpy as np
from cinema import camera


def ruido(rng, w, h, tamanhos):
    out=np.zeros((h,w),np.float32)
    for fator,amplitude in tamanhos:
        small=rng.standard_normal((max(2,h//fator),max(2,w//fator)),dtype=np.float32)
        small[:,-1]=small[:,0]
        out+=cv.resize(small,(w,h),interpolation=cv.INTER_CUBIC)*amplitude
    return out


def rgb(a, cores):
    lut=np.array([np.interp(np.arange(256),[p[0] for p in cores],
                           [p[1][c] for p in cores]) for c in range(3)],np.float32).T
    return lut[np.clip(a,0,255).astype(np.uint8)]


@lru_cache(maxsize=2)
def ceu(w,h,seed):
    rng = np.random.default_rng(seed)
    ww,hh=int(w*1.25),int(h*1.25)
    b = ruido(rng,ww,hh,[(240,.55),(106,.36),(54,.24),(19,.18),(10,.1),(4,.06),(2,.036)])
    yy,xx=np.ogrid[:hh,:ww]
    yy,xx=yy.astype(np.float32),xx.astype(np.float32)
    banda = (yy/hh+.72*xx/ww-.9)
    gases=np.exp(-banda**2*9)*(1.28+b)**2*15
    fundo=rgb(gases, [(0,(2,4,11)), (20,(5,12,25)), (57,(18,35,52)),
                       (110,(50,68,87)), (165,(97,83,98)), (255,(183,138,114))])
    stars=np.zeros((hh,ww,3),np.float32)
    n=int(ww*hh*.0022)
    xs,ys=rng.integers(0,ww,n),rng.integers(0,hh,n)
    mag=10+310*rng.power(.25,n)**3
    stars[ys,xs]=(rng.choice([[.65,.84,1.],[1.,.85,.64],[1.,1.,1.]],n)*mag[:,None])
    for _ in range(max(12,w//52)):
        pos=(int(rng.integers(ww)),int(rng.integers(hh)))
        cv.circle(stars,pos,max(1,w//1650),(310,330,370),-1)
    stars=cv.GaussianBlur(stars,(0,0),max(.53,w*.00032))
    fundo += stars+cv.GaussianBlur(stars,(0,0),2.1)*1.7
    # Difração tênue das estrelas de maior magnitude.
    highlights=np.maximum(stars-62.,0)
    fundo+=cv.GaussianBlur(highlights,(19,1),4.)*.6
    fundo+=cv.GaussianBlur(highlights,(1,15),3.)*.52
    return np.clip(fundo,0,255).astype(np.uint8)


@lru_cache(maxsize=2)
def textura(seed,aneis):
    rng=np.random.default_rng(seed)
    w,h=3072,1536
    n=ruido(rng,w,h,[(250,.54),(120,.29),(62,.19),(28,.15),(13,.13),(6,.1),(3,.066),(1,.044)])
    vapor=None
    if aneis:
        faixas=ruido(rng,4,h,[(93,.48),(45,.3),(18,.22),(5,.11),(2,.07)])[:,0]
        y=np.arange(h,dtype=np.float32)[:,None]
        lat=(y+3.5*n+np.sin(n*4)*1.6)%h
        a=137+87*faixas[lat.astype(np.int32)] + 9*n + 6*np.sin(lat*.48)
        cores=[(0,(71,64,65)),(78,(160,110,72)),(128,(207,157,106)),(173,(232,196,150)),(255,(247,226,194))]
        tex=rgb(a,cores)
    else:
        a=125+n*73
        tex=rgb(a,[(0,(4,18,38)),(108,(11,57,89)),(138,(34,131,153)),(140,(170,165,113)),
                   (148,(102,122,80)),(172,(58,85,59)),(207,(143,118,88)),(255,(240,237,215))])
        # A atmosfera tem velocidade independente da crosta.
        del n,a
        clouds=ruido(rng,w,h,[(200,.38),(95,.29),(30,.22),(10,.2),(4,.15),(2,.11)])
        vapor=np.clip((clouds-.08)*350,0,238).astype(np.uint8)
    tex=np.clip(tex,0,255).astype(np.uint8)
    ramp=np.linspace(0,1,32,dtype=np.float32)[None,:]
    tex[:,:32]=ramp[...,None]*tex[:,:32]+(1-ramp[...,None])*tex[:,-1:]
    if vapor is not None:
        vapor[:,:32]=ramp*vapor[:,:32]+(1-ramp)*vapor[:,-1:]
    return tex,vapor


@lru_cache(maxsize=1)
def mundo(aneis,r):
    # Coordenadas da superfície vistas pela câmera. O mapa de longitude gira
    # no tempo, enquanto o terminador e a sombra dos anéis seguem a estrela.
    xx=(np.arange(-r,r,dtype=np.float32)/r*1.15)[None,:]
    yy=xx.T
    raio=np.sqrt(xx*xx+yy*yy)
    z=np.sqrt(np.maximum(0,1-raio**2))
    incl=.295
    co=math.sqrt(1-incl**2)
    u=(np.arctan2(xx,z*co+yy*incl)/math.tau+.5)*3071
    v=(np.arcsin(np.clip(yy*co-z*incl,-1,1))/math.pi+.5)*1535
    lx,ly,lz=-.903,-.416,-.106
    cos=xx*lx+yy*ly+z*lz
    luz=np.sqrt(np.clip(cos+.023,0,1))
    sombra=np.ones_like(cos)
    if aneis:
        dist=(yy*co-z*incl)/(-ly*co+lz*incl)
        cruz=np.sqrt((xx+dist*lx)**2+((yy+dist*ly)/incl)**2)
        sombra[(dist>0)&(cruz>1.17)&(cruz<2.18)]=.39
        sombra[(dist>0)&(cruz>1.72)&(cruz<1.80)]=.89
    halo=np.exp(-np.abs(raio-1)*(48 if aneis else 75))*np.clip(cos+.46,.03,1)
    borda=np.clip((1-raio)*r+.6,0,1)
    fresnel=(1-z)**3*np.clip(cos+.35,0,1)*borda
    cor=np.array([1,.79,.49] if aneis else [.28,.66,1],np.float32)
    ar=(halo*143+fresnel*112)[:,:,None]*cor
    # Brilho especular de oceanos pelo vetor intermediário vista/estrela.
    half=(xx*lx+yy*ly+z*(1+lz))/math.sqrt(lx**2+ly**2+(1+lz)**2)
    reflexo=np.clip(half,0,1)**92*156
    return u,v,luz*sombra*1.16,ar,borda,reflexo


@lru_cache(maxsize=1)
def disco(seed,r):
    rng=np.random.default_rng(seed)
    # Só construir a faixa efetivamente ocupada pelo plano inclinado.
    x=(np.arange(-r,r,dtype=np.float32)/r*2.3)[None,:]
    b=math.ceil(r*.304)
    y=(np.arange(-b,b,dtype=np.float32)/r*2.3)[:,None]
    z=y*math.sqrt(1-.295**2)/.295
    raio=np.sqrt(x*x+(y/.295)**2)
    samples=ruido(rng,8,2400,[(82,.13),(37,.1),(14,.12),(6,.13),(2,.18),(1,.1)])[:,2]
    dens=np.interp(raio,[0,1.16,1.19,1.38,1.4,1.55,1.7,1.72,1.8,1.81,1.98,2.12,2.14,2.18,2.19,2.3],
                   [0,0,.17,.3,.67,.95,.83,.06,.07,.68,.69,.58,.25,.45,0,0]).astype(np.float32)
    samples=cv.GaussianBlur(samples.reshape(-1,1),(1,5),.95).ravel()
    ruido_radial=samples[np.clip((raio*1000).astype(np.int32),0,2399)]
    dens=np.clip(dens*(1+ruido_radial*.62),0,1)
    ndotl=-.903*x-.416*y-.106*z
    delta=raio*raio-ndotl**2
    luz=np.where(ndotl<0,np.clip((delta-1)*22,.025,1),1).astype(np.float32)
    cor=(.68+.33*dens+ruido_radial*.22)*luz
    col=cor*dens
    return np.clip(np.dstack([235*col,202*col,165*col,255*dens]),0,255).astype(np.uint8)


def camada(dst,src,cx,cy,raio,angulo,vertical=.5):
    """RGBA pré-multiplicado por faixas. Sem buffer 4K flutuante por camada."""
    h,w=dst.shape[:2]
    r=src.shape[1]/2
    ry=src.shape[0]*vertical
    mat=cv.getRotationMatrix2D((r,ry),angulo,raio/r)
    mat[:,2]+=[cx-r,cy-ry]
    for linha in range(0,h,160):
        m=mat.copy()
        m[1,2]-=linha
        fundo=dst[linha:linha+160]
        bloco=cv.warpAffine(src,m,(w,len(fundo)),flags=cv.INTER_LINEAR)
        trans=cv.cvtColor(255-bloco[...,3],cv.COLOR_GRAY2RGB)
        cv.add(cv.multiply(fundo,trans,scale=1./255),bloco[...,:3],dst=fundo)


def quadro(c,t,w,h):
    k=min(1,t/c.duracao)
    x,y,escala,a=camera(c,k)
    cx,cy=w*x,h*y
    fator=min(1.,1920/max(w,h))
    fundo=ceu(round(w*fator),round(h*fator),c.semente)
    sky=cv.warpAffine(fundo,np.float32([[1/fator,0,-w*(.1+.035*k+.03*(x-.5))],
                                       [0,1/fator,-h*(.11-.04*k+.03*(y-.5))]]),(w,h),
                      borderMode=cv.BORDER_REFLECT_101)
    if c.fonte=='@voo':
        rng=np.random.default_rng(c.semente)
        x,y=rng.normal(size=(2,6300))*1.45
        z=(rng.uniform(0,5,6300)-t*c.intensidade*.66)%5+.015
        m=min(w,h)/(z*escala)
        co,si=math.cos(math.radians(a)),math.sin(math.radians(a))
        xx,yy=cx+(x*co+y*si)*m,cy+(y*co-x*si)*m
        valid=np.flatnonzero((xx>=0)&(xx<w)&(yy>=0)&(yy<h))
        layer=np.zeros_like(sky)
        for i in valid:
            cor=int(min(255,225/z[i])*(1-z[i]/5))
            p,q=int(xx[i]),int(yy[i])
            s=min(.23,.015*c.intensidade/z[i])
            cv.line(layer,(p,q),(round(p-(p-cx)*s),round(q-(q-cy)*s)),(int(.87*cor),cor,min(255,int(1.3*cor))),1,cv.LINE_AA)
        return cv.addWeighted(cv.add(sky,layer),1,cv.GaussianBlur(layer,(0,0),1.3),1.45,0)
    aneis = c.fonte=='@aneis'
    radius=min(w,h)*(.304 if aneis else .448)/escala
    r=max(204,min(928,int(min(w,h)*.74)))
    tex,vapor=textura(c.semente,aneis)
    u,v,base,ar,borda,reflexo=mundo(aneis,r)
    spin=t*26*c.intensidade
    img=cv.remap(tex,u+spin,v,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
    if vapor is not None:
        nuvens=cv.remap(vapor,u+spin*1.21,v,cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP)
        mar=np.clip((img[:,:,2].astype(np.float32)-img[:,:,0])/80.,0.,1.)
        brilho=(reflexo*mar).astype(np.uint8)
        cv.add(img,cv.cvtColor(brilho,cv.COLOR_GRAY2RGB),dst=img)
        sombra=cv.warpAffine(nuvens,np.float32([[1,0,r*.011],[0,1,r*.006]]),nuvens.shape[::-1])
        cobertura=cv.addWeighted(nuvens,1.,sombra,.22,0)
        cv.multiply(img,cv.cvtColor(255-cobertura,cv.COLOR_GRAY2RGB),dst=img,scale=1./255)
        cv.add(img,cv.cvtColor(nuvens,cv.COLOR_GRAY2RGB),dst=img)
    ball=np.empty((2*r,2*r,4),np.uint8)
    for j,fill in enumerate((.023,.04,.074)):
        col=img[...,j]*(base+fill)*borda+ar[...,j]
        ball[...,j]=np.clip(col,0,255).astype(np.uint8)
    ball[...,3]=(borda*255).astype(np.uint8)
    if aneis:
        rings=disco(c.semente,min(r*2,1450))
        meio=len(rings)//2
        camada(sky,rings[:meio],cx,cy,radius*2.3,a,1.)
    camada(sky,ball,cx,cy,radius*1.15,a)
    if aneis:
        camada(sky,rings[meio:],cx,cy,radius*2.3,a,0.)
    return sky
