"""Index private Crossing clips. Frame analysis only. No network and no generation."""
import os,sys,json,hashlib,subprocess
from pathlib import Path
import numpy as np
import cv2 as cv
import imageio_ffmpeg
cv.setNumThreads(1)
def medir(a,b):
    if a is None:return [0]*7
    diff=cv.absdiff(a,b)
    delta=float(diff.mean())
    luz=float(b.mean()-a.mean())
    if delta<1.3:return [round(delta,2),round(luz,1),0,0,0,0,0]
    p=cv.goodFeaturesToTrack(a,105,.012,5)
    cut=bool(delta>45)
    if p is None:return [round(delta,2),round(luz,1),int(cut),0,0,0,0]
    q,s,e=cv.calcOpticalFlowPyrLK(a,b,p,None,winSize=(15,15),maxLevel=2,criteria=(3,12,.04))
    ok=((s!=0)&(e<19)).ravel()
    if ok.sum()<7:return [round(delta,2),round(luz,1),int(cut or delta>23 and len(p)>25),0,0,0,0]
    v=(q-p).reshape(-1,2)[ok]
    x,y=np.median(v,axis=0)
    rel=np.linalg.norm(v-[x,y],axis=1)
    cut=ok.mean()<.36 and delta>23 or delta>50 and ok.mean()<.53
    return [round(delta,2),round(luz,1),int(cut),round(float(x),2),round(float(y),2),round(float(np.percentile(rel,85)),2),int(ok.sum())]
def extrair(src,v):
    with src.open('rb',buffering=0) as arq:
        assert hashlib.file_digest(arq,'sha256').hexdigest()==v['sha256']
        arq.seek(0)
        w,h=(224,126) if v['largura']>v['altura']*1.5 else (192,144) if v['largura']>v['altura'] else (126,224)
        args=[imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-loglevel','error','-xerror','-max_pixels','8847360','-protocol_whitelist','fd','-f','mov','-enable_drefs','0','-use_absolute_path','0','-threads','2','-i','fd:','-map','0:v:0','-an','-sn','-dn','-vf',f'scale={w}:{h}:flags=fast_bilinear,format=gray','-fps_mode','passthrough','-threads','1','-f','rawvideo','pipe:1']
        out=[]
        with subprocess.Popen(args,stdin=arq,stdout=subprocess.PIPE) as proc:
            a=None
            while True:
                raw=proc.stdout.read(w*h)
                if not raw:break
                b=np.frombuffer(raw,np.uint8).reshape(h,w)
                if h>w:b=b[h//5:h*4//5]
                out.append(medir(a,b))
                a=b
            if proc.wait()!=0:raise ValueError(src)
        if len(out)!=v['quadros']:raise ValueError((len(out),v['quadros']))
    return dict(sha=v['sha256'],largura=w,altura=len(a),dados=out)
def run(base,cache):
    os.umask(0o077)
    for p in sorted((base/'midia').glob('lote-??-anime.json')):
        assert p.resolve()==p
        for v in json.loads(p.read_bytes())['videos']:
            src=base/v['video']
            assert src.is_relative_to(base) and src.resolve()==src and src.suffix=='.mp4'
            dest=cache/(v["sha256"]+'.json')
            if not dest.exists():
                data=extrair(src,v)
                with dest.open('x') as f:json.dump(data,f,separators=(',',':'))
                print(v['id_origem'],len(data['dados']),flush=True)
if __name__=='__main__':run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
