"""World-anchored scenery, contact shadows, shallow water and dynamic props."""
from math import sin,cos,exp,pi
import numpy as np
import cv2 as cv
from figurino3d import Surface, UP, X, Z, unit


class Props:
    def __init__(self,items):
        self.items=items
        self.p=np.array([i['centro'] for i in items],float)
        self.v=np.array([i['velocidade'] for i in items],float)
        self.r=np.array([i['raio'] for i in items])
        self.m=np.array([i['massa'] for i in items])
        self.last=None
        self.hits=[]

    def step(self,actors,dt,t):
        if not self.items:return
        body=np.array([a[part+s] for a in actors for s in ('_l','_r')
                       for part in ('wrist','ankle','knee','elbow','toe')])
        old=body if self.last is None else self.last
        self.last=body
        steps=max(1,int(np.ceil(dt*180)))
        h=dt/steps
        touched=set()
        for k in range(steps):
            self.v[:,1]-=9.81*h
            self.p+=self.v*h
            centers=old+(body-old)*((k+1)/steps)
            for i,(p,v,r) in enumerate(zip(self.p,self.v,self.r)):
                for j in range(i):
                    diff=p-self.p[j]
                    gap=self.r[j]+r-float(diff@diff)**.5
                    if gap<=0:continue
                    norm=unit(diff)
                    a=self.m[j]/(self.m[i]+self.m[j])
                    push=-min(0,(v-self.v[j])@norm)*1.55
                    p+=a*gap*norm
                    self.p[j]-=(1-a)*gap*norm
                    v+=a*push*norm
                    self.v[j]-=(1-a)*push*norm
                diff=p-centers
                ds=np.sqrt((diff*diff).sum(1))
                for j in np.flatnonzero(ds<r+.064):
                    norm=unit(p-centers[j])
                    p[:]=centers[j]+(r+.064)*norm
                    speed=max(0,((body[j]-old[j])/dt-v)@norm)
                    if speed>.12 and (i,j) not in touched and len(self.hits)<256:
                        self.hits.append(dict(segundo=round(t,4),objeto=i,ator=int(j//10)))
                        touched.add((i,j))
                    v+=norm*min(19.,speed*1.57*4./(4.+self.m[i]))
                if p[1]<r:
                    p[1]=r
                    v[1]=abs(v[1])*.56 if abs(v[1])>.25 else 0
                    v[::2]*=exp(-h*2)
                for ax in (0,2):
                    if abs(p[ax])>4-r:
                        p[ax]=np.sign(p[ax])*(4-r)
                        v[ax]*=-.65
        surface=Surface()
        for item,p,r in zip(self.items,self.p,self.r):
            surface.oval(p,(r,r,r),int(item['cor'][1:],16),16)
            surface.rod(p-UP*r*.086,p+UP*r*.086,1.005*r,0xffd686,16)
        return surface.export()


def _pixel(cam,p):
    x,y,z=cam.project(p)
    if z<.2:return None
    return int(x),int(y)


def _line(im,cam,a,b,col,d=1):
    q=cam.project([a,b])
    if q[:,2].min()>.18:cv.line(im,tuple(q[0,:2].astype(int)),tuple(q[1,:2].astype(int)),col,d,cv.LINE_AA)


class Stage:
    def __init__(self,kind):
        self.kind=kind
        self.rings=[]
        self.prev={}
        self.cache=None
        rng=np.random.default_rng(245)
        self.skyline=[]
        for radius,height,color in [(46,5,(123,76,113)),(32,4,(76,56,96)),(18,2.4,(38,39,73))]:
            for a in np.arange(0,2*pi,1.6/radius):
                x,z=sin(a)*radius,cos(a)*radius
                w=rng.uniform(.61,1.78)
                p=np.array([x,0,z])
                right=np.array([cos(a),0,-sin(a)])*w
                h=rng.uniform(.12,height)**1.2
                t=p+UP*h
                self.skyline.append(([p-right,p+right,t+right,t-right],color,rng.random()))
        self.stars=rng.uniform([-64,4,-64],[64,52,64],(650,3))
        self.stars[:,2]-=8
        self.leaves=rng.uniform([-6,0,-5],[6,4,2],(108,3))

    def _world(self,c):
        w,h=c.w,c.h
        dark=self.kind=='lago'
        small=(max(1,w//4),max(1,h//4))
        iy,ix=np.indices(small[::-1],np.float32)
        rays=np.stack([(ix*4-w*.5)/c.focal,(iy*4-h*.5)/c.focal,np.ones_like(ix)],2)@c.basis
        alt=rays[:,:,1]
        warm=np.array([255,159,104]) if not dark else np.array([122,156,200])
        top=np.array([48,43,108]) if not dark else np.array([12,22,58])
        sky=warm+(top-warm)*np.clip(alt*4,0,1)[:,:,None]**.66
        sun=unit(np.array([-.34,.15,-1.]))
        angle=np.sqrt(np.maximum(0,2-2*(rays@sun)/np.linalg.norm(rays,axis=2)))
        sky+=np.exp(-angle[:,:,None]*8)*([79,58,46] if dark else [104,84,38])
        sky[angle<.057]=(220,242,255) if dark else (255,249,190)
        ground=c.eye[1]/np.maximum(-alt,.0005)
        gx=c.eye[0]+rays[:,:,0]*ground
        gz=c.eye[2]+rays[:,:,2]*ground
        ripples=1.+.1*np.sin(52*gz+np.sin(7*gx))+.07*np.sin(29*gx-14*gz)
        glow=np.exp(-np.abs(gx+.34*(c.eye[2]-gz))*.95)*np.clip(ground/12,0,1)
        floor=np.array([22,33,53])+np.clip(ground/26,0,1)[:,:,None]**.7*[49,42,52]
        floor+=glow[:,:,None]*ripples[:,:,None]*([63,96,130] if dark else [207,105,51])
        if self.kind=='estudio':
            sky[:]=[57,68,85]
            floor[:]=[69,81,99]
        else:
            # Thin streaks of atmospheric haze seen through the sun.
            sky+=np.clip(np.sin(154*alt+np.sin(rays[:,:,0]*8))*1.8-1.2,0,1)[:,:,None]*[25,13,28]
        base=cv.resize(np.clip(sky,0,255).astype(np.uint8),(w,h),interpolation=cv.INTER_CUBIC)
        if self.kind!='estudio':
            for x,y,z in c.project(self.stars):
                if z>2 and 0<=x<w and 0<=y<h:cv.circle(base,(int(x),int(y)),1,(245,220,191),-1,cv.LINE_AA)
            scene=c.project(np.asarray([s[0] for s in self.skyline]))
            for points,(_,color,r) in zip(scene,self.skyline):
                if points[:,2].min()<1 or points[:,0].max()<0 or points[:,0].min()>w:continue
                pp=points[:,:2].astype(np.int32)
                cv.fillConvexPoly(base,pp,color,cv.LINE_AA)
                if r>.16:
                    for j in range(1,9,2):
                        a=pp[3]+(pp[0]-pp[3])*j*.084
                        sh=(pp[2]-pp[3])*.14
                        for k in (1,3,5):
                            if (r*43+j*k)%3>1.1:continue
                            cv.line(base,tuple((a+sh*k).astype(int)),tuple((a+sh*(k+.7)).astype(int)),(245,177,103),1,cv.LINE_AA)
            # Architectural pillars and roof beams stand outside the acting area.
            for zz in (-10.,-7.):
                col=(44,32,60) if zz==-7 else (67,49,80)
                for xx in [-8,-5,5,8]:
                    q=c.project([[xx-.2,0,zz],[xx+.2,0,zz],[xx+.154,5,zz],[xx-.154,5,zz]])
                    if q[:,2].min()<.2:continue
                    cv.fillConvexPoly(base,q[:,:2].astype(np.int32),col,cv.LINE_AA)
                    _line(base,c,(xx-.12,.02,zz),(xx-.12,4.38,zz),(173,77,62),2)
                    for y in [.34,3.54,3.7]:
                        _line(base,c,(xx-.24,y,zz),(xx+.24,y,zz),(219,137,81),3)
                for y in (3.63,4.31,4.5):
                    _line(base,c,(-10,y,zz),(10,y,zz),col,max(1,int(c.focal*.20/abs(zz-4))))
                for xx in np.arange(-9,10,2.):
                    a=_pixel(c,(xx,3.05,zz))
                    if a is None:continue
                    _line(base,c,(xx,3.63,zz),(xx,3.,zz),col,1)
                    r=max(3,int(c.focal*.094/max(1,abs(zz-4))))
                    cv.ellipse(base,a,(r,2*r),0,0,360,(250,98,59),-1,cv.LINE_AA)
                    cv.ellipse(base,a,(r//2,r+1),0,0,360,(255,213,126),-1,cv.LINE_AA)
        fg=cv.resize(np.clip(floor,0,255).astype(np.uint8),(w,h))
        distance=cv.resize(ground,(w,h))
        base=np.where(((distance<28)&(cv.resize(alt,(w,h))<0))[:,:,None],fg,base)
        if self.kind!='lago':
            for x in range(-8,9):
                for z in range(-8,8):
                    _line(base,c,(x,0,z),(x,0,z+1),(69,78,100))
                    _line(base,c,(z,0,x),(z+1,0,x),(69,78,100))
        return base

    def draw(self,cam,t,actors,props):
        key=(cam.eye.tobytes(),cam.basis.tobytes(),cam.focal)
        if self.cache is None or key!=self.cache[0]:
            self.cache=key,self._world(cam)
        out=self.cache[1].copy()
        h,w=out.shape[:2]
        if self.kind!='estudio':
            for x,y,z in self.leaves:
                q=_pixel(cam,((x+t*.8)%12-6,(y-t*.68+.16*sin(t*4+x))%4,z))
                if q and 0<=q[0]<w and 0<=q[1]<h:
                    cv.ellipse(out,q,(max(1,w//310),max(1,w//850)),(x+t*3)*72,0,360,(238,137,97),-1,cv.LINE_AA)
        shade=np.zeros((h,w),np.uint8)
        for j,p in enumerate(actors):
            for name in ('ankle_l','ankle_r','pelvis'):
                x,y,z=p[name]
                foot=name!='pelvis'
                if foot and self.kind!='estudio':
                    k=(j,name)
                    if self.prev.get(k,0)>.122>=y:self.rings.append((t,x,z))
                    self.prev[k]=y
                center=_pixel(cam,(x,0,z))
                if not center:continue
                length=max(1,int(cam.focal*(.19 if foot else .52)/max(.4,cam.project([x,0,z])[2])))
                cv.ellipse(shade,center,(length,max(2,int(.164*length))),0,0,360,
                           max(0,176-int(y*330)) if foot else 62,-1,cv.LINE_AA)
        self.rings=[r for r in self.rings if t-r[0]<.59]
        for then,x,z in self.rings:
            age=t-then
            for s in (.7,1.):
                radius=(.11+.75*age)*s
                pts=cam.project([[x+cos(a)*radius,.006,z+sin(a)*radius] for a in np.arange(0,2*pi,.11)])
                if pts[:,2].min()>.09:
                    cv.polylines(out,[pts[:,:2].astype(np.int32)],True,(65,115,151) if age<.32 else (55,77,103),1,cv.LINE_AA)
        shade=cv.GaussianBlur(shade,(0,0),max(1.25,h/227))
        out=cv.multiply(out,cv.cvtColor(255-shade,cv.COLOR_GRAY2RGB),scale=1/255)
        if self.kind!='estudio':
            out=cv.GaussianBlur(out,(0,0),max(.57,h/645.))
            glow=cv.resize(out,(w//4,h//4),interpolation=cv.INTER_AREA)
            glow=cv.GaussianBlur(cv.subtract(glow,(119,97,96,0)),(0,0),h/153.)
            cv.addWeighted(out,1.,cv.resize(glow,(w,h)),.68,0.,dst=out)
        return out

    def finish(self,img,cam,t,events):
        if self.kind=='estudio':return img
        h,w=img.shape[:2]
        light=np.zeros_like(img)
        for i,event in enumerate(events):
            age=t-event['segundo']
            if not event.get('contato') or not 0<=age<.29:continue
            try:
                p=np.asarray(event.get('ponto'),float)
            except (TypeError,ValueError):continue
            if p.shape!=(3,) or not np.isfinite(p).all() or abs(p).max()>1000:continue
            rng=np.random.default_rng(i+678)
            # Short trails start at the actual 3D contact and follow ballistic arcs.
            v=rng.uniform([-5,-2,-3],[5,4,3],size=(27,3))
            start=max(0,age-.028)
            q=cam.project(p+v*start-4.905*start**2*UP)
            r=cam.project(p+v*(age+.008)-4.905*age**2*UP)
            for j,(a,b) in enumerate(zip(q,r)):
                if min(a[2],b[2])<.2:continue
                color=(255,174,67) if j%3 else (255,249,209)
                cv.line(light,tuple(a[:2].astype(int)),tuple(b[:2].astype(int)),
                        tuple(round(x*(1-age/.29)) for x in color),max(1,h//470),cv.LINE_AA)
        if light.any():
            cv.add(img,light,dst=img)
            cv.addWeighted(img,1.,cv.GaussianBlur(light,(0,0),h/138.),1.25,0.,dst=img)
        return img
