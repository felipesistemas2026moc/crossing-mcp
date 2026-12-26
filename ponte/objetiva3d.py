"""Perspective, cuts, camera moves and a memory-bounded triangle Z-buffer."""
import math
import numpy as np
import cv2 as cv
from figurino3d import UP, X, Z, cross, unit


def _look(cam,actors):
    aim=cam['alvo']
    if aim=='mundo':return np.array(cam['centro'],float)
    if aim=='dupla':
        return np.mean([p['chest']*.32+p['pelvis']*.68 for p in actors],0)
    if cam['ator']>=len(actors):raise ValueError('Ator da câmera ausente neste plano.')
    return actors[cam['ator']][aim]


def _at(cam,actors):
    target=_look(cam,actors)
    a,b,c=[math.radians(cam[s]) for s in ('azimute','elevacao','giro')]
    return np.r_[target,cam['distancia'],a,b,c,cam['lente']]


def camera(w,h,t,actors,keys):
    before=after=keys[0]
    for k in keys:
        if k['segundo']<=t:before=after=k
        else:
            if not k['corte']:after=k
            break
    a=_at(before,actors)
    if after is not before and t>=before['segundo']:
        b=_at(after,actors)
        u=(t-before['segundo'])/(after['segundo']-before['segundo'])
        b[4:7]=a[4:7]+(b[4:7]-a[4:7]+np.pi)%(2*np.pi)-np.pi
        a+=u*u*(3.-2.*u)*(b-a)
    return Camera(w,h,a[:3],*a[3:])


class Camera:
    def __init__(self,w,h,target,dist,az,elev,roll,lens):
        self.w,self.h=w,h
        self.focal=w*lens/36
        off=np.array([math.sin(az)*math.cos(elev),math.sin(elev),math.cos(az)*math.cos(elev)])
        self.eye=target+dist*off
        right=unit(cross(UP,off),X)
        up=cross(off,right)
        self.basis=np.array([right*math.cos(roll)+up*math.sin(roll),
                             right*math.sin(roll)-up*math.cos(roll),-off],np.float32)
        self.offset=np.array([w*.5,h*.5],np.float32)
    def project(self,v):
        q=(np.asarray(v,np.float32)-self.eye.astype(np.float32))@self.basis.T
        q[...,:2]=self.offset+q[...,:2]*(self.focal/np.maximum(q[...,2:],.035))
        return q


def raster(cam,objects):
    """Hidden surface removal in inverse depth. Work on bounded chunks even at 4K."""
    w,h=cam.w,cam.h
    depth=np.zeros(h*w,np.float32)
    face_id=np.zeros(h*w,np.int32)
    indices=[]
    lighting=[]
    ids=[]
    for person,(vertices,tri,color) in enumerate(objects):
        pts=vertices[tri]
        normal=np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0])
        normal/=np.maximum(.000001,np.linalg.norm(normal,axis=1,keepdims=True))
        eye=cam.eye-pts.mean(1)
        eye/=np.maximum(.00001,np.linalg.norm(eye,axis=1,keepdims=True))
        ndv=(normal*eye).sum(1)
        normal[ndv<0]*=-1
        # Stepped diffuse, secondary cool bounce and a narrow, warm backlight.
        key=normal@np.array([-.54,.74,.40],np.float32)
        rim=(normal@np.array([.6,.47,-.65],np.float32)>.35)&(abs(ndv)<.52)
        rgb=((color[:,None]>>np.array([16,8,0],np.uint32))&255).astype(np.float32)
        bands=np.where(key>.48,1.14,np.where(key>-.17,.96,.64))
        rgb=rgb*bands[:,None]+np.maximum(0,.28-key[:,None])*[1,5,15]
        rgb[rim]=rgb[rim]*.67+[112,72,42]
        lighting.append(np.clip(rgb,0,255).astype(np.uint8))
        ids.append(np.full(len(rgb),person+1,np.uint8))
        indices.append(cam.project(vertices)[tri])
    triangles=np.concatenate(indices)
    table=np.vstack([np.zeros((1,3),np.uint8),*lighting])
    labels=np.concatenate([np.zeros(1,np.uint8),*ids])
    left=np.maximum(0,np.ceil(triangles[:,:,0].min(1))).astype(np.int64)
    top=np.maximum(0,np.ceil(triangles[:,:,1].min(1))).astype(np.int64)
    dx=np.minimum(w-1,np.floor(triangles[:,:,0].max(1))).astype(np.int64)-left+1
    dy=np.minimum(h-1,np.floor(triangles[:,:,1].max(1))).astype(np.int64)-top+1
    front=(triangles[:,:,2].min(1)>.045)&(dx>0)&(dy>0)
    aa,bb,cc=triangles.transpose(1,0,2)
    ux,uy=(bb-aa)[:,:2].T
    vx,vy=(cc-aa)[:,:2].T
    det=ux*vy-uy*vx
    valid=np.flatnonzero(front&(np.abs(det)>.0001))
    if len(valid):
        count=dx[valid]*dy[valid]
        end=count.cumsum()
        inv=1/np.maximum(triangles[:,:,2],.045)
        # Each sample maps to exactly one triangle and one integer pixel.
        for start in range(0,int(end[-1]),240000):
            k=np.arange(start,min(start+240000,int(end[-1])))
            j=np.searchsorted(end,k,side='right')
            i=valid[j]
            local=k-(end[j]-count[j])
            x=left[i]+local%dx[i]
            y=top[i]+local//dx[i]
            rx=x.astype(np.float32)-aa[i,0]
            ry=y.astype(np.float32)-aa[i,1]
            u=(rx*vy[i]-ry*vx[i])/det[i]
            v=(ry*ux[i]-rx*uy[i])/det[i]
            ok=(u>=-1e-6)&(v>=-1e-6)&(u+v<=1.000001)
            if not ok.any():continue
            xy=(x+y*w)[ok]
            i,u,v=i[ok],u[ok],v[ok]
            z=(1-u-v)*inv[i,0]+u*inv[i,1]+v*inv[i,2]
            np.maximum.at(depth,xy,z)
            win=depth[xy]==z
            face_id[xy[win]]=i[win].astype(np.int32)+1
    face_id=face_id.reshape(h,w)
    return table[face_id],depth.reshape(h,w),labels[face_id]


def ink(color,z,mask):
    # Draw discontinuities in metric space. Ignore tiny facet steps on curved skin.
    kernel=cv.getStructuringElement(cv.MORPH_ELLIPSE,(3,3))
    low=cv.erode(z,kernel)
    edges=(z-low)>.069*z*z
    color[edges& (mask!=0)]=(18,19,39)
    return color


def compose(cam,meshes,stage,t,actors,props,events,ss,cancel):
    """Keep the requested sampling rate at UHD without allocating a 16K G-buffer."""
    import copy
    w,h=cam.w,cam.h
    seen=np.zeros(len(actors),dtype=bool)
    if w*h<=4800000:
        color,z,labels=raster(cam,meshes)
        img=stage.draw(cam,t,actors,props)
        if getattr(stage,'depth',None) is not None:
            labels[z<=stage.depth]=0
            np.maximum(stage.depth,z,out=stage.depth)
        cv.copyTo(ink(color,z,labels),labels,img)
        for j in range(len(actors)):seen[j]=np.any(labels==j+1)
        stage.finish(img,cam,t,events)
        if ss>1:img=cv.resize(img,(w//ss,h//ss),interpolation=cv.INTER_AREA)
        return img,seen
    out=copy.copy(cam)
    out.w,out.h=w//ss,h//ss
    out.focal=cam.focal/ss
    out.offset=cam.offset/ss
    img=stage.draw(out,t,actors,props)
    block=(1536//ss)*ss
    for y in range(0,h,block):
        for x in range(0,w,block):
            if cancel():raise InterruptedError()
            tw,th=min(w-x,block),min(h-y,block)
            tile=copy.copy(cam)
            tile.w,tile.h=tw+2,th+2
            tile.offset=cam.offset-np.array([x-1,y-1],np.float32)
            color,z,labels=raster(tile,meshes)
            if not labels.any():continue
            if getattr(stage,'depth',None) is not None:
                foreground=stage.depth[y//ss:(y+th)//ss,x//ss:(x+tw)//ss]
                region=z[1:-1,1:-1]
                visible=region>cv.resize(foreground,(tw,th),interpolation=cv.INTER_NEAREST)
                labels[1:-1,1:-1][~visible]=0
                nearest=region.reshape(th//ss,ss,tw//ss,ss).max(axis=(1,3))
                np.maximum(foreground,nearest,out=foreground)
            for j in range(len(actors)):seen[j]|=np.any(labels[1:-1,1:-1]==j+1)
            area=img[y//ss:(y+th)//ss,x//ss:(x+tw)//ss]
            buf=cv.resize(area,(tw,th),interpolation=cv.INTER_NEAREST)
            cv.copyTo(ink(color,z,labels)[1:-1,1:-1],labels[1:-1,1:-1],buf)
            area[:]=cv.resize(buf,(tw//ss,th//ss),interpolation=cv.INTER_AREA)
    return stage.finish(img,out,t,events),seen
