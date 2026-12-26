"""One continuous camera flight through a seeded, spherical volcanic world.

Distances are in planet radii. The terrain is a radial height field. Atmospheric
shells are integrated along the viewing ray, with a separate local ash volume.
"""
from math import cos, sin, radians, tan

import cv2 as cv
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator


class ChavePlaneta(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    progresso:float=Field(ge=0,le=1,description='Fração da duração do plano.')
    altitude:float=Field(ge=.011,le=12,description='Distância acima da esfera em raios planetários.')
    latitude:float=Field(ge=-80,le=80,description='Posição em graus no meridiano do vulcão, centrado em zero.')
    mergulho:float=Field(ge=-20,le=90,description='Graus abaixo do horizonte local. 90 aponta ao centro.')
    inclinacao:float=Field(default=0,ge=-85,le=85)
    campo_visual:float=Field(default=44,ge=16,le=95,description='Campo de visão vertical em graus.')


def _voo():
    return [ChavePlaneta(progresso=t,altitude=h,latitude=a,mergulho=p,inclinacao=b)
            for t,h,a,p,b in [(0,3.0,-33,87,0),(.28,.47,-15,69,-6),
              (.52,.080,-6.3,49,5),(.72,.026,-3.4,24,-4),(1,.0116,-1.58,12,0)]]


class TrajetoPlaneta(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    chaves:list[ChavePlaneta]=Field(default_factory=_voo,min_length=2,max_length=48)
    vento:float=Field(default=1,ge=-4,le=4,description='Velocidade longitudinal das nuvens.')
    nuvens:float=Field(default=1,ge=.05,le=3,description='Densidade óptica relativa.')
    lava:float=Field(default=1,ge=.05,le=4,description='Emissão dos canais e da cratera.')
    exposicao:float=Field(default=1,ge=.1,le=4)

    @model_validator(mode='after')
    def ordem(self):
        ts=[c.progresso for c in self.chaves]
        if ts[0]!=0 or ts[-1]!=1 or any(b-a<1e-5 for a,b in zip(ts,ts[1:])):
            raise ValueError('PLANO_TRAJETO: use chaves crescentes de 0 a 1.')
        return self


class Caminho:
    """Monotone cubic Hermite interpolation, log altitude and no overshoot."""
    def __init__(self,keys):
        self.t=np.array([k.progresso for k in keys])
        self.v=np.array([[np.log(k.altitude),k.latitude,k.mergulho,
                          k.inclinacao,k.campo_visual] for k in keys])
        h=np.diff(self.t)[:,None]
        slopes=np.diff(self.v,axis=0)/h
        a,b=slopes[:-1],slopes[1:]
        w,v=2*h[1:]+h[:-1],h[1:]+2*h[:-1]
        middle=np.zeros_like(a)
        np.divide((w+v)*a*b,w*b+v*a,out=middle,where=a*b>0)
        self.d=np.vstack([slopes[0],middle,slopes[-1]])

    def sample(self,t):
        i=int(np.clip(self.t.searchsorted(t)-1,0,len(self.t)-2))
        dt=self.t[i+1]-self.t[i]
        k=float(np.clip((t-self.t[i])/dt,0,1))
        v=self.v[i]+k*k*(3-2*k)*(self.v[i+1]-self.v[i])
        v+=dt*k*(1-k)*((1-k)*self.d[i]-k*self.d[i+1])
        return (float(np.exp(v[0])),*map(float,v[1:]))

def sat(x):
    return np.clip(x,0,1)


def sample(image,x,y,wrap=True):
    return cv.remap(image,x.astype('f',copy=False),y.astype('f',copy=False),
                    cv.INTER_LINEAR,borderMode=cv.BORDER_WRAP if wrap else cv.BORDER_CONSTANT)


def smooth(x):
    q=sat(x)
    return q*q*(3-2*q)


def fbm(rng,size,initial,decay):
    # Periodic padding eliminates straight seams across octave boundaries.
    a=np.zeros((size,size),'f')
    grid=np.arange(size,dtype='f')/size
    level,gain=initial,1.
    while level<=size:
        noise=rng.standard_normal((level,level),dtype=np.float32)
        x,y=np.meshgrid(grid*level,grid*level)
        a+=gain*cv.remap(noise,x,y,cv.INTER_CUBIC,borderMode=cv.BORDER_WRAP)
        level*=2
        gain*=decay
    return (a-a.mean())/max(1e-6,a.std())


def landscape(noise,rock):
    # The crater is fixed at world (0,0,1). Channels follow the local downhill
    # radial direction, pinched and bent by the same field that cuts the ridges.
    n=noise.shape[0]
    step=.16/n
    axis=(np.arange(n,dtype='f')-n*.5)*step
    x,y=np.meshgrid(axis,axis)
    a,b=np.arctan2(y,x),np.hypot(x,y)
    phase=6*a+1.56*noise+.33*rock+285*b
    r=b*(1+.076*np.cos(5*a)+.09*noise)
    rim=.0049
    cone=np.maximum(0,1-(r-rim)/.027)**2
    cone=np.where(r<rim,.60+.4*(r/rim)**3,cone)
    ridges=sat(1-np.abs(np.sin(phase)*.8+.23*rock))
    ground=.00064*(1+.38*rock+.67*noise)+.00023*np.abs(np.sin(phase))
    terrain=ground+cone*(.0077+.0011*ridges)
    field=np.sin(5*a+.99*noise+.08*rock+139*b)+.28*np.sin(phase)
    river=sat(1.16-np.abs(field)*(3.7+95*b))*smooth((.064-r)*38)
    cracks=sat(1-np.abs(rock+noise*.5)*10)*smooth(1.4-1.5*noise)
    lava=np.maximum.reduce((river,.55*cracks,smooth((rim-r)*760)))
    terrain-=river*.00028
    edge=smooth((.079-np.maximum(np.abs(x),np.abs(y)))*55)
    terrain=cv.GaussianBlur(np.clip(terrain,0,.0103)*edge,(0,0),2.85)
    nx=-cv.Sobel(terrain,cv.CV_32F,1,0,ksize=3,scale=1/(8*step))
    ny=-cv.Sobel(terrain,cv.CV_32F,0,1,ksize=3,scale=1/(8*step))
    return terrain,np.dstack([nx,ny,cv.GaussianBlur(lava*edge,(3,3),.61),edge])


class Planeta:
    def __init__(self,p,w,h):
        self.p,self.w,self.h=p,w,h
        self.cfg=p.planeta or TrajetoPlaneta()
        self.path=Caminho(self.cfg.chaves)
        rng=np.random.default_rng(p.semente)
        self.noise=fbm(rng,1024,8,.67)
        self.rock=fbm(rng,1024,32,.75)
        self.height,self.surface=landscape(self.noise,self.rock)
        self.stars=np.zeros((1024,1024),'f')
        self.stars.flat[rng.integers(0,self.stars.size,8200)]=rng.power(.3,8200)*2.4
        self.stars+=.5*cv.GaussianBlur(self.stars,(0,0),1.2)
        self.embers=rng.random((100,5)).tolist()
        self.axis=(np.arange(w,dtype='f')[None,:]+.5-w/2)/h
        self.lines=(h/2-.5-np.arange(h,dtype='f')[:,None])/h

    def _relief(self,x,y,z,oy,oz,b,rho):
        # March the short interval between a bounding shell and the bare sphere.
        # The first sign change gives the visible surface, even above the limb.
        far=-b-np.sqrt(np.maximum(0,1-rho))
        near=-b-np.sqrt(np.maximum(0,1.0104**2-rho))
        valid=(b<0)&(rho<1.0104**2)
        inside=(b<0)&(rho<1)
        depth=np.where(inside,far,25.)
        local=valid&(np.abs(near*x)<.082)&(oz+near*z>.96)
        y0=oy+near*y
        y1=oy+far*y
        local&=(np.minimum(y0,y1)<.081)&(np.maximum(y0,y1)>-.081)
        if not np.any(local):return depth
        xn,yn=x[local],y[local]
        dot=b[local]
        c=oy*oy+oz*oz-1
        start,end=near[local],far[local]
        def above(d,idx):
            # cv.remap dimensions are limited to 32766. Pad narrow batches to rows.
            u=d*xn[idx]*6400+512
            v=(oy+d*yn[idx])*6400+512
            pad=(-u.size)%512
            uv=lambda a:np.pad(a,(0,pad)).reshape(-1,512)
            h=sample(self.height,uv(u),uv(v),False).ravel()[:len(d)]
            return d*(d+2*dot[idx])+c>h*(2+h)
        # March more finely along near-horizontal rays. A fixed number of
        # shells skips the summit and can leave apparently floating peaks.
        stride=np.minimum(.00043,(end-start)/18)
        a=start.copy()
        k=end.copy()
        found=np.zeros_like(a,bool)
        active=np.arange(len(a))
        for _ in range(340):
            dist=np.minimum(a[active]+stride[active],end[active])
            high=above(dist,active)
            crossed=active[~high]
            k[crossed]=dist[~high]
            found[crossed]=True
            a[active]=dist
            active=active[high&(dist<end[active])]
            if len(active)==0:break
        ids=np.nonzero(found)[0]
        if ids.size:
            for _ in range(5):
                middle=(a[ids]+k[ids])*.5
                high=above(middle,ids)
                a[ids[high]]=middle[high]
                k[ids[~high]]=middle[~high]
        depth[local]=np.where(found,k,depth[local])
        return depth

    def _ground(self,x,y,z,t):
        # Terrain shading and an animated emissive field move independently of camera.
        u=x*6400+512
        v=y*6400+512
        data=sample(self.surface,u,v,False)
        nx,ny,mask,weight=cv.split(data)
        base=sample(self.noise,x*670+z*260,y*670-z*190)
        stone=sample(self.rock,u*.62+411,v*.62+208)
        mineral=sample(self.rock,u*4.7,v*4.7+50)
        albedo=np.maximum(.014,.115+.044*base+.034*stone+.025*mineral)
        nx+=x+.13*base
        ny+=y+.13*stone
        sun=sat((.72*nx+.52*ny+.41*z)/np.sqrt(nx*nx+ny*ny+z*z+1e-5))
        distance=np.hypot(x,y)
        hot=sample(self.rock,u*.32+19*t,v*.32-11*t)
        flow=.82+.32*np.sin(distance*1550-4.7*t+.68*hot)+.17*hot+.055*mineral
        emit=mask*np.maximum(.14,flow)**2*self.cfg.lava
        dark=albedo*(.26+1.7*sun)*(1-.2*weight)
        return np.dstack([dark*1.21+emit*4,dark*.78+emit**1.23*.88,dark*.58+emit*.084])


    def _clouds(self,img,x,y,z,oy,oz,b,rho,limit,t):
        # Integrate both intersections of the cloud bank, clipping to the eye
        # and terrain. The traversal also works while flying inside the bank.
        outer=np.sqrt(np.maximum(0,1.064**2-rho))
        inner=np.sqrt(np.maximum(0,1.029**2-rho))
        wind=t*self.cfg.vento
        for lo,hi in ((inner,outer),(-outer,-inner)):
            begin=np.maximum(0,lo-b)
            end=np.minimum(limit,hi-b)
            step=np.maximum(0,end-begin)/6
            if not np.any(step):continue
            for i in range(6):
                depth=begin+step*(5.5-i)
                xx=x*depth
                yy=oy+y*depth
                zz=oz+z*depth
                radius=np.sqrt(xx*xx+yy*yy+zz*zz)
                alt=(radius-1.029)/.035
                # Equal-area mapping avoids stretched streaks where a planar
                # projection would be tangent to a visible cloud layer.
                mapping=np.sqrt(2/np.maximum(.001,radius*(radius+zz)))
                a=xx*mapping*600+wind*7
                q=yy*mapping*750
                curls=sample(self.noise,a*1.34+11*alt,1.6*q-.4*wind)
                front=sample(self.noise,a+9*curls,q+19*np.sin(.017*a+yy*6)+17*curls)
                detail=sample(self.rock,a*4.7+55*alt+wind*15,q*5+12*curls)
                cover=sat(.49+.32*front+.17*detail+.26*curls)
                density=cover*sat(alt*(1-alt)*4)*self.cfg.nuvens
                opacity=1-np.exp(-density*step*144)
                insolation=sat(.68*xx+.48*yy+.37*zz)
                light=(.045+1.65*insolation)*(.18+.90*cover+.17*detail)*(.33+.88*sat(alt))
                warm=sat(.46+.55*front)
                cloud=np.dstack([1.43*light+.022,.81*light+.24*light*warm+.019,
                                 .31*light+.38*light*warm+.022])
                img+=(cloud-img)*opacity[:,:,None]

    def _plume(self,img,x,y,z,oy,oz,limit,t):
        # Ash rising above the vent. Each stratum samples a different height
        # and advects upwards, so the plume can occlude both ground and sky.
        r2=x*x+y*y+1e-7
        mid=-oy*y/r2
        extent=np.sqrt(np.maximum(0,.010**2-(oy*x)**2/r2)/r2)
        start=np.maximum(0,mid-extent)
        end=np.minimum(limit,mid+extent)
        step=np.maximum(0,end-start)/12
        if not np.any(step):return
        for i in range(12):
            d=start+(11.5-i)*step
            h=(oz+z*d-1.0068)*100
            px=x*d*100-.15*h*h*self.cfg.vento
            py=(oy+y*d)*100
            density=sample(self.noise,520+px*430+py*71,570+h*315-66*t+py*380)
            width=np.maximum(.06,.10+.33*h+.047*density)
            core=sat(1-(px*px+py*py)/(width*width))
            smoke=core*smooth((1.8-h)*.86)*smooth(h*15)*sat(.63+.32*density)
            opacity=1-np.exp(-step*570*smoke)
            glow=np.exp(-np.maximum(0,h)*11)*self.cfg.lava*(1.4+.6*sin(6*t))
            shade=np.maximum(0,.059+.063*density+.20*sat(h))
            color=np.dstack((shade+glow*3,.81*shade+glow*.87,.72*shade+glow*.11))
            img+=(color-img)*opacity[:,:,None]

    def _ejecta(self,rgb,depth,pose,t):
        # Project ballistic incandescent droplets. Surface and crater walls
        # occlude them via the same per-pixel distance used by atmospheric rays.
        h,lat,pitch,roll,fov=pose
        if h>.042:return
        lat,pitch,roll=map(radians,(lat,pitch,roll))
        focal=self.h/(2*tan(radians(fov)*.5))
        visibility=float(smooth((.042-h)*72))
        for a,b,c,d,e in self.embers:
            k=(t*(.61+.59*b)+a)%1
            span=.001+.0029*d
            x=k*span*cos(6.283*c)
            y=k*span*sin(6.283*c)
            z=1.0072+k*(1-k)*(.004+.008*e)
            tangent=y*cos(lat)-z*sin(lat)
            radial=y*sin(lat)+z*cos(lat)-1-h
            forward=tangent*cos(pitch)-radial*sin(pitch)
            if forward<.001:continue
            vertical=tangent*sin(pitch)+radial*cos(pitch)
            dx=(x*cos(roll)+vertical*sin(roll))*focal/forward
            dy=(vertical*cos(roll)-x*sin(roll))*focal/forward
            sx,sy=self.w*.5+dx-.5,self.h*.5-dy-.5
            distance=(forward**2+vertical**2+x*x)**.5
            if not (0<=sx<self.w-1 and 0<=sy<self.h-1):continue
            gain=visibility*self.cfg.lava*(1-k)*min(7,focal*.0003/distance)
            for i in (int(sx),int(sx)+1):
                for j in (int(sy),int(sy)+1):
                    if distance<depth[j,i]:
                        rgb[j,i]+=np.array([4.,1.3,.24],'f')*gain*(1-abs(i-sx))*(1-abs(j-sy))

    def _strip(self,rows,pose,t):
        h,lat,pitch,roll,fov=pose
        lat,pitch,roll=map(radians,(lat,pitch,roll))
        scale=2*tan(radians(fov)*.5)
        sx=self.axis*scale
        sy=self.lines[rows]*scale
        lens=1/np.sqrt(1+sx*sx+sy*sy)
        x=(sx*cos(roll)-sy*sin(roll))*lens
        vertical=sx*sin(roll)+sy*cos(roll)
        yf=(cos(pitch)+vertical*sin(pitch))*lens
        radial=(-sin(pitch)+vertical*cos(pitch))*lens
        y=yf*cos(lat)+radial*sin(lat)
        z=-yf*sin(lat)+radial*cos(lat)
        oy,oz=(1+h)*sin(lat),(1+h)*cos(lat)
        b=(1+h)*radial
        rho=(1+h)**2-b*b
        limit=self._relief(x,y,z,oy,oz,b,rho)
        hit=limit<25
        star=sample(self.stars,np.arctan2(x,-z)*(2048/np.pi),1430*y)
        rgb=np.dstack((star*.74+.0008,star*.82+.0014,star+.004))
        if np.any(hit):
            surface=self._ground(x*limit,oy+y*limit,oz+z*limit,t)
            rgb[hit]=surface[hit]
        # Dense lower haze below the clouds and blue-gold scattering at the limb.
        if h<.15:
            fog=(1-np.exp(-np.minimum(limit,.48)*5.4))*float(smooth((.15-h)*11))
            rgb+=(np.array([.76,.34,.117],'f')-rgb)*fog[:,:,None]
        self._clouds(rgb,x,y,z,oy,oz,b,rho,limit,t)
        ds=np.sqrt(np.maximum(0,1.098**2-rho))
        first=np.maximum(0,-b-ds)
        length=np.maximum(0,np.minimum(limit,-b+ds)-first)
        shade=sat(.47+1.21*(.69*x*first+.49*(oy+first*y)+.38*(oz+first*z)))
        rim=(1-np.exp(-length*2.25))*shade*sat(ds*6)
        rgb+=rim[:,:,None]*np.array([.31,.3,.24],'f')
        if h<.042:
            low=rgb.copy()
            self._plume(low,x,y,z,oy,oz,limit,t)
            rgb+=(low-rgb)*float(smooth((.042-h)*72))
        return rgb,limit

    def quadro(self,t):
        from astrofisica import glow
        pose=self.path.sample(t/self.p.duracao)
        result=np.empty((self.h,self.w,3),'f')
        depth=np.empty((self.h,self.w),'f')
        step=max(1,220000//self.w)
        for i in range(0,self.h,step):
            rows=slice(i,min(i+step,self.h))
            result[rows],depth[rows]=self._strip(rows,pose,t*self.p.velocidade)
        self._ejecta(result,depth,pose,t*self.p.velocidade)
        return glow(result*self.cfg.exposicao,self.h)
