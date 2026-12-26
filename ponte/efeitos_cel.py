"""Procedural hand-drawn accents. Deterministic without reusing earlier frames."""
from math import pi,cos,sin,hypot
import cv2 as cv
import numpy as np

PALETTE={'folhas':'BE873D','penas':'111123','riscos':'DBEEE8',
         'arco_eletrico':'36AEFF','brilho':'FF362F','fagulhas':'FFB63C'}


def point(v):
    return tuple(np.rint(v).astype(int).tolist())


def compor(img,e,o,d,t,u,samples,seed):
    h,w=img.shape[:2]
    kind=e.tipo
    color=tuple(bytes.fromhex(e.cor[1:] if e.cor else PALETTE[kind]))
    r=h*e.raio
    width=max(1,round(h/500))
    gain=e.intensidade
    q=np.asarray(samples)
    if kind in ('penas','folhas'):
        # Wind, gravity and pitch move each silhouette independently.
        overlay=img.copy()
        for a,b,c,j,z in q:
            size=(.009+.052*c*c)*r
            ph=2*pi*a
            s=u*(.45+b*.7)
            axis=ph+3*s+sin(7*s+4*b)
            p=o+(d-o)*s+r*np.array([cos(ph)*(.22+z*.77)+sin(ph+6*s)*.15,
                     sin(ph)*(.21+.85*j)+e.gravidade*s*s*.5])
            tangent=size*np.array([cos(axis),sin(axis)])
            normal=np.array([-tangent[1],tangent[0]])
            pitch=cos(ph+11*s)
            def tip(x,y):
                return point(p+x*tangent+normal*((1-x*x)*.16+y*pitch))
            if kind=='penas':
                shape=[(-1,0),(-.42,.27),(.1,.3),(.24,.15),(.22,.3),(.73,.2),(1,0),(.58,-.17),(.32,-.26),(.1,-.1),(.13,-.28),(-.5,-.16)]
            else:
                shape=[(-1,0),(-.6,.29),(0,.33),(1,0),(.17,-.25),(-.2,-.31)]
            tint=tuple(round(k*(.6+.4*z)) for k in color)
            cv.fillPoly(overlay,[np.int32([tip(x,y) for x,y in shape])],tint,cv.LINE_AA)
            cv.polylines(overlay,[np.int32([tip(-1.16,0),tip(-.25,0),tip(.64,0)])],False,tuple(min(255,k+23) for k in tint),1,cv.LINE_AA)
        cv.addWeighted(img,1-min(gain,1),overlay,min(gain,1),0,dst=img)
        return
    glow=np.zeros_like(img)
    if kind=='riscos':
        delta=(d-o) if (e.destino or e.seguir_destino) else np.array([-w,0])
        delta=delta/max(1,np.linalg.norm(delta))
        for a,b,c,j,z in q:
            ortho=np.array([-delta[1],delta[0]])
            p=o+delta*((a+u*(1.2+z))%1-.5)*2*w+ortho*(b-.5)*2*r
            p2=p+delta*(.06+j*.28)*r
            cv.fillConvexPoly(glow,np.int32([p,p2,p2+ortho*width*(.5+c)]),color,cv.LINE_AA)
        cv.addWeighted(img,1,glow,min(.8,gain*.55),0,dst=img)
        return
    if kind=='fagulhas':
        gain*=max(0,1-u)**.7
        for a,b,c,j,z in q:
            ang=2*pi*a
            v=np.array([cos(ang),sin(ang)])*r*(.17+.95*b)
            s=max(0,u-.18*z)
            p=o+v*s**.64+np.array([0,h*e.gravidade*s*s*.5])
            step=v*(.012+.12*c)*(1-s)
            ortho=np.array([-sin(ang),cos(ang)])*width*(.33+1.5*j*j)
            cv.fillConvexPoly(glow,np.int32([p-step,p-ortho,p+step*.28,p+ortho]),color,cv.LINE_AA)
            cv.line(glow,point(p-step*.55),point(p),(255,255,235),1,cv.LINE_AA)
    elif kind=='brilho':
        gain*=sin(pi*u)**.55
        cv.circle(glow,point(o),max(1,round(r*.32)),color,-1,cv.LINE_AA)
        cv.ellipse(glow,point(o),(max(1,round(r*2)),width),-7,0,360,color,-1,cv.LINE_AA)
    else:
        rng=np.random.default_rng(seed+int(t*24))
        gain*=.76+.24*sin(12*pi*u)
        for j,(a,b,c,k,z) in enumerate(q[:min(36,len(q))]):
            theta=(a+.13*u)*2*pi
            v=np.array([cos(theta),sin(theta)])*r*(.38+b*.66)
            if (e.destino or e.seguir_destino) and not j:v=d-o
            ortho=np.array([-sin(theta),cos(theta)])
            m=np.linspace(0,1,14)
            pts=o+m[:,None]*v+np.sin(pi*m[:,None])*ortho*r*rng.normal(0,.064,(14,1))
            cv.polylines(glow,[np.int32(pts)],False,color,width+1,cv.LINE_AA)
            branch=np.array([pts[5],pts[5]+v*.13+ortho*r*.13,pts[5]+v*.31+ortho*r*.21])
            cv.polylines(glow,[np.int32(branch)],False,color,1,cv.LINE_AA)
            cv.polylines(glow,[np.int32(pts[:-2])],False,(230,250,255),1,cv.LINE_AA)
        cv.circle(glow,point(o),max(1,round(r*.08)),(252,255,255),-1)
    tiny=cv.resize(glow,(max(2,w//3),max(2,h//3)),interpolation=cv.INTER_AREA)
    blur=cv.resize(cv.GaussianBlur(tiny,(0,0),max(1,r*.05 if kind=='brilho' else h/232)),(w,h))
    cv.addWeighted(img,1,blur,1.8*gain,0,dst=img)
    cv.addWeighted(img,1,glow,gain*(.26 if kind=='brilho' else 1),0,dst=img)

def poder(img,e,o,d,t,u,samples,seed):
    """Draw cel-banded flame fronts and spatial lens effects in shot coordinates."""
    h,w=img.shape[:2]
    radius=h*e.raio
    envelope=min(1,u*8,(1-u)*5)
    gain=min(1,envelope*e.intensidade)
    tint={'chama_negra':'9B3256','cone_fogo':'FF4B1B','vortice':'493479','lua_vermelha':'DF1635'}
    color=np.float32(tuple(bytes.fromhex(e.cor[1:] if e.cor else tint[e.tipo])))
    # Calculate the fields at a fixed preview scale, retain original detail in the lens.
    step=max(1,h/600)
    sh,sw=round(h/step),round(w/step)
    y,x=np.ogrid[:sh,:sw]
    x=x.astype("f")*(w/sw)-float(o[0])
    y=y.astype("f")*(h/sh)-float(o[1])
    def expand(arr):
        return cv.resize(arr,(w,h),interpolation=cv.INTER_LINEAR)

    if gain<=0:return
    if e.tipo=='vortice':
        dist=np.hypot(x,y)/radius
        phase=np.arctan2(y,x)*5+dist*10+t*13
        falloff=np.clip(1-dist,0,1)**2
        twist=falloff*sin(pi*u)*(4+.21*np.sin(phase))*e.intensidade
        a=np.cos(twist)
        b=np.sin(twist)
        pull=1+.81*falloff*sin(pi*u)
        dx=expand(pull*(a*x-b*y)-x)
        dy=expand(pull*(b*x+a*y)-y)
        dx+=np.arange(w,dtype='f')
        dy+=np.arange(h,dtype='f')[:,None]
        warped=cv.remap(img,np.float32(dx),np.float32(dy),cv.INTER_CUBIC,borderMode=cv.BORDER_REFLECT_101)
        k=expand(falloff*(.78+.22*np.sin(phase)))*gain
        img[:]=warped*(1-k[:,:,None])+color*k[:,:,None]
        return
    if e.tipo=='lua_vermelha':
        dist=np.hypot(x,y)/radius
        luma=cv.cvtColor(img,cv.COLOR_RGB2GRAY)
        red=(luma.astype('f')/255)**1.25
        dim=cv.addWeighted(img,.2,np.uint8(red[:,:,None]*color),.73,0)
        halo=np.exp(-np.maximum(0,dist-1)*6)
        field=np.sin(y*.09+t*2+np.sin(x*.05))*np.sin(x*.052+y*.012+t)
        disc=np.where(dist<1,.62+.17*field+.18*dist,.36*halo)
        clouds=np.clip(.42*np.sin(y*.14+x*.011+t*1.7)+.33*np.cos(y*.29+x*.012+t)+.15,0,1)
        dim=cv.add(dim,np.uint8(expand(disc*(1-.73*clouds))[:,:,None]*color))
        cv.addWeighted(img,1-gain,dim,gain,0,dst=img)
        return

    # Advected harmonics break up the edge of the plume. A single source
    # and its wind remain coherent even if the caller seeks backwards.
    black=e.tipo=='chama_negra'
    rng=np.random.default_rng(seed)
    phi,theta=map(float,rng.uniform(0,2*pi,2))
    if black:
        along=-y/radius+.08
        across=x/radius
        profile=.43
    else:
        axis=d-o
        length=max(hypot(*axis),1.)
        tx,ty=map(float,axis/length)
        along=(x*tx+y*ty)/length
        across=(y*tx-x*ty)/radius
        profile=.095+np.clip(along,0,1)*.72
    v=along-t*1.9
    drift=.09*np.sin(5*v+theta)+.05*np.cos(11*v+phi)
    a=across+drift*along
    tongues=.19*np.sin(21*a+3*v+phi)+.12*np.sin(47*a+6*v+theta)+.043*np.cos(88*a+19*v)
    front=min(1,3*u)
    noise=.08*np.sin(18*v+9*a)+.05*np.cos(24*v-12*a+phi)
    heat=1-np.abs(a)/profile+noise
    field=np.minimum(heat,(front-along+tongues)*2.5)
    field=np.minimum(field,(along-max(-.04,3*u-2.1))*12)
    if black:
        inner=np.array([12,9,25],'f')
        middle=np.array([43,17,40],'f')
    else:
        inner=np.array([255,243,171],'f')
        middle=np.clip(color+[65,90,17],0,255)
    band=np.where(field[:,:,None]>.62,inner,np.where(field[:,:,None]>.26,middle,color))
    flame=expand(band.astype('f'))
    mask=np.clip(field*7,0,1)
    alpha=expand(mask)[:,:,None]*gain
    blur=cv.GaussianBlur(mask,(0,0),max(1,min(20,radius*.075/step)))
    bloom=expand(blur)[:,:,None]*color*gain*(.24 if black else .47)
    img[:]=np.clip((img+bloom)*(1-alpha)+flame*alpha,0,255)
    # Sparse glowing fragments carry the plume's direction after the wave passes.
    for a,b,c,j,z in samples[:96]:
        s=u*1.65-.65*a
        if not 0<s<1:continue
        side=(b-.5)*1.7*s+.04*sin(6*t+7*a)
        if black:pt=o+radius*np.array([side,-s])
        else:pt=o+axis*s+radius*np.array([-ty,tx])*side
        shade=tuple(int(value*(.65+.35*c)) for value in color)
        cv.circle(img,point(pt),max(1,round(radius*.014*z*gain)),shade,-1,cv.LINE_AA)
