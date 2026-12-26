"""Procedural hand-drawn accents. Deterministic without reusing earlier frames."""
from math import pi,cos,sin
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
        delta=(d-o) if e.destino else np.array([-w,0])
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
            if e.destino and not j:v=d-o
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
