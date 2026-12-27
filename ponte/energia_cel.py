"""Deterministic multilayer effects in world coordinates, before the lens."""
import math
import cv2 as cv
import numpy as np

TIPOS={'condensacao','nucleo','vento_cortante','projecao','sopro_clone','passo_agua','tracos_rapidos'}
TAU=math.tau

def ramp(x):
    x=min(1.,max(0.,x))
    return x*x*(3-2*x)

def _filamentos(dst,o,r,t,samples,color):
    # Spin a set of tilted orbits in 3D. Perspective changes the thickness
    # and speed of each visible trace. Far arcs are dimmer than near arcs.
    for i,(a,b,c,d,f) in enumerate(samples[:32]):
        v=np.linspace(-1.,0.,26)
        theta=v*(1.3+2*c)+TAU*f+(6+7*d)*t*(-1 if i%3 else 1)
        tilt=.28+2.6*b
        angle=TAU*a+t*(.7+d)
        z=np.sin(theta)*math.sin(tilt)
        x=np.cos(theta)
        y=np.sin(theta)*math.cos(tilt)
        radius=r*(.32+.65*math.sqrt(c))*(1+.06*np.sin(3*theta))/(1-.18*z)
        sn,cs=math.sin(angle),math.cos(angle)
        pts=np.rint(o+np.column_stack((cs*x-sn*y,sn*x+cs*y))*radius[:,None]).astype('i')
        k=.5+.4*z[-1]
        cv.polylines(dst,[pts],False,tuple((color*k).tolist()),max(1,round(r*.021)),cv.LINE_AA)
        cv.polylines(dst,[pts[-9:]],False,tuple(((color*.42+145)*k).tolist()),
                     max(1,round(r*(.012+.025*k))),cv.LINE_AA)

def _vent(dst,o,r,t,color,intensity):
    # Four curved blades lie in an inclined plane, precessing around the core.
    ang=.4*math.sin(t*3.)
    sn,cs=math.sin(ang),math.cos(ang)
    v=np.linspace(0,1,40)
    for i in range(4):
        a=t*10+i*math.pi/2+v*.71
        for j in range(4):
            length=r*(.7+intensity*v*(2.2-.16*j))
            x=length*np.cos(a-.06*j)
            y=length*np.sin(a-.06*j)*(.43+.16*math.sin(t*2))
            pts=np.rint(o+np.column_stack((x*cs-y*sn,y*cs+x*sn))).astype('i')
            tint=(color*.26+180)*(1-.14*j)*intensity
            cv.polylines(dst,[pts],False,tuple(tint.tolist()),max(1,round(r*.047)),cv.LINE_AA)
            if j==0:
                tail=o+np.column_stack((x*cs-y*sn,y*cs+x*sn))[::-1]*np.linspace(1,.64,len(x))[:,None]
                tail[:,1]+=np.sin(v*math.pi)*r*.22
                cv.fillPoly(dst,[np.vstack([pts,tail]).astype('i')],tuple((tint*.93).tolist()),cv.LINE_AA)

def _fumaca(img,o,r,u,samples):
    h,w=img.shape[:2]
    opacity=ramp(u*6)*ramp((1-u)*1.8)
    layer=img.copy()
    for i,(a,b,c,d,f) in enumerate(samples[:34]):
        a=a*TAU
        dist=r*(.07+.66*u)*(.37+b)
        p=o+np.array([math.cos(a)*dist,math.sin(a)*dist*1.2-u*u*d*r])
        radius=max(1,round(r*(.09+.19*c)*(.6+u)))
        cv.circle(layer,tuple(np.rint(p).astype(int)),radius,(110,136,155),-1,cv.LINE_AA)
        cv.circle(layer,tuple(np.rint(p-radius*.20).astype(int)),round(radius*.89),(201,218,222),-1,cv.LINE_AA)
        cv.ellipse(layer,tuple(np.rint(p).astype(int)),(radius,radius),0,201,295,(241,249,248),max(1,h//330),cv.LINE_AA)
    cv.addWeighted(img,1-opacity,layer,opacity,0,dst=img)

def desenhar(img,e,origin,t,u,samples,maps,clock):
    h,w=img.shape[:2]
    r=e.raio*h
    o=np.array(origin,dtype='f')
    kind=e.tipo
    if kind=='sopro_clone':
        return _fumaca(img,o,r,u,samples)
    ink=np.zeros_like(img)
    color=np.float32(tuple(bytes.fromhex((e.cor or '#46CFFF')[1:])))
    gain=e.intensidade
    if kind=='passo_agua':
        gain*=ramp(1-u)
        for j in range(3):
            size=r*(.18+.89*u-.09*j)
            if size<1:continue
            for a in (19,172,270):
                cv.ellipse(ink,tuple(np.int32(o)),(round(size),max(1,round(size*.119))),0,
                           a+u*85,a+65+u*85,(94,217,254),max(1,h//460),cv.LINE_AA)
        for a,b,c,d,f in samples[:48]:
            p=o+r*np.array([(2*b-1)*(.17+u),-u*(1-u)*1.16*d+.14*u])
            cv.circle(ink,tuple(np.int32(p)),max(1,round(r*.017*c)),(189,244,255),-1,cv.LINE_AA)
    elif kind=='tracos_rapidos':
        for a,b,c,d,f in samples[:75]:
            x=int(((a-1.8*u*(1+b))%1)*w)
            y=round(h*c)
            if .12<c<.82:continue
            cv.line(ink,(x,y),(round(x+w*.24*d),y-2),(106,149,167),max(1,h//520),cv.LINE_AA)
    else:
        charge=ramp(u*1.25) if kind=='condensacao' else 1.
        r*=.25+.75*charge
        gain*=ramp(u*5) if kind=='condensacao' else 1.
        if kind=='projecao':
            # Keep energy attached during arm extension. Travel independently
            # only after the release key, with a trailing cone of light.
            f=max(0.,(u-.46)/.54)**1.45
            delta=(np.float32(e.destino or (1.15,.32))*[w,h]-o)*f
            o+=delta
            for a,b,c,d,z in samples[:19]:
                p=o+r*np.float32([a-.5,b-.5])
                cv.line(ink,tuple(np.int32(p)),tuple(np.int32(p-delta*z*.77)),(37,120,197),max(1,h//330),cv.LINE_AA)
        r=max(1.,r*(1+.042*math.sin(clock*18)))
        # Soft edge light on sleeve and palm. The shell has a luminous rim,
        # caustics travelling through the volume and a translucent centre.
        x,y=np.meshgrid(np.arange(max(1,w//5),dtype='f')*5-o[0],
                        np.arange(max(1,h//5),dtype='f')*5-o[1])
        field=cv.resize(np.exp(-(x*x+y*y)/(r*r*4.7)),(w,h))[:,:,None]
        img[:]=np.uint8(np.clip(img+field*color*(.23*gain)*(1-img/np.float32(255)),0,255))
        x0,y0=np.maximum(0,np.int32(o-r*1.13))
        x1,y1=np.minimum([w,h],np.int32(o+r*1.13)+1)
        if x1>x0 and y1>y0:
            Y,X=np.ogrid[y0:y1,x0:x1]
            X=(X.astype('f')-o[0])/r
            Y=(Y.astype('f')-o[1])/r
            rho=np.hypot(X,Y)
            z=np.sqrt(np.maximum(0,1-rho*rho))
            wave=.5+.5*np.sin(4*np.arctan2(Y,X)+13*z-14*clock+np.sin(16*X+9*clock))
            heat=(.16+.27*wave+.36*np.exp(-((rho-.87)*14)**2)+.55*np.exp(-rho*rho*10))
            heat*=np.clip((1-rho)*9,0,1)
            ink[y0:y1,x0:x1]=np.uint8(np.clip(heat[:,:,None]*color+np.maximum(0,heat-.51)[:,:,None]*202,0,255))
            # Purely additive blue on skin or sky rapidly turns white.
            interior=np.clip((1-rho)*6,0,1)*(.41+.17*wave)*min(gain,1)
        if kind in ('vento_cortante','projecao'):
            _vent(ink,o,r,clock,color,ramp(u*1.8) if kind=='vento_cortante' else 1.)
        _filamentos(ink,o,r,clock,samples,color)
        for a,b,c,d,f in samples[:54]:
            q=(b-clock*(.61+d*.44))%1
            phi=a*TAU+q*3+clock
            radius=r*(.79+q*(1.98-charge*.65))
            p=o+radius*np.float32([math.cos(phi),math.sin(phi)*.79])
            cv.circle(ink,tuple(np.int32(p)),max(1,round(r*.027*f)),tuple((color*(1-q)).tolist()),-1,cv.LINE_AA)
    small=cv.resize(ink,(max(1,w//3),max(1,h//3)),interpolation=cv.INTER_AREA)
    bloom=cv.resize(cv.GaussianBlur(small,(0,0),max(1,h/165)),(w,h))
    weight=np.full((h,w),gain,'f')
    # A nearer curled finger eclipses the shell. Keep actor faces legible.
    for st in maps.values():
        if st is None:continue
        for anchor,ratio in (('cabeca',.097),('frente_dedo',.053),('frente_polegar',.065)):
            if anchor not in st.anchors:continue
            point=st.ponto(anchor)
            radius=st.altura*h*ratio
            cv.circle(weight,tuple(np.int32(point)),max(1,round(radius)),0.,-1)
    if maps:
        weight=cv.GaussianBlur(weight,(0,0),max(1,h/175))
    if kind in ('condensacao','nucleo','vento_cortante','projecao') and x1>x0 and y1>y0:
        opacity=(interior*np.clip(weight[y0:y1,x0:x1]/max(.001,gain),0,1))[:,:,None]
        dst=img[y0:y1,x0:x1]
        dst[:]=np.uint8(dst*(1-opacity)+opacity*(color*.53))
    screen=(ink.astype('f')+.51*bloom)*weight[:,:,None]
    img[:]=np.uint8(np.clip(img+screen*(1-img/np.float32(255))+.14*screen,0,255))
