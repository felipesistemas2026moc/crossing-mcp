"""Track user-labelled patches within shots. No identity inference or automatic reacquisition."""
from math import ceil, isfinite
from typing import Annotated

import cv2 as cv
import numpy as np
from pydantic import Field, model_validator

import filme as f


class Faixa(f.Dados):
    nome: str = Field(min_length=1,max_length=64,description="Rótulo fornecido pelo diretor.")
    caixa: tuple[f.Ponto,f.Ponto,f.Ponto,f.Ponto] = Field(
        description="[x,y,largura,altura] em frações do quadro inicial. Origem superior esquerda.")
    inicio: int = Field(ge=1,strict=True,description="Primeiro quadro, a partir de 1.")
    fim: int = Field(ge=2,strict=True,description="Último quadro, inclusive. Use outra faixa após um corte.")

    @model_validator(mode="after")
    def bounds(self):
        x,y,w,h=self.caixa
        if not (w>0 and h>0 and x+w<=1+1e-10 and y+h<=1+1e-10):
            raise ValueError("RASTREIO_CAIXA: use uma área positiva contida na imagem.")
        if self.inicio>=self.fim:
            raise ValueError("RASTREIO_INTERVALO: indique ao menos dois quadros em ordem.")
        return self


def _points(gray,mask,n,spacing):
    p=cv.goodFeaturesToTrack(gray,n,.012,spacing,mask=mask,blockSize=5)
    if p is None:
        return np.empty((0,2),np.float32)
    # The relative quality threshold alone can select codec noise on flat cels.
    x,y=p[:,0].astype(int).T
    padded=cv.copyMakeBorder(gray,3,3,3,3,cv.BORDER_REFLECT_101)
    patches=padded[y[:,None,None]+np.arange(7)[:,None],x[:,None,None]+np.arange(7)]
    return p[patches.std(axis=(1,2))>=4,0]


def _flow(prev,now,p):
    """Forward-backward consistency removes many occlusions and false correspondences."""
    params=dict(winSize=(17,17),maxLevel=3,
                criteria=(cv.TERM_CRITERIA_COUNT|cv.TERM_CRITERIA_EPS,20,.02))
    q,ok,error=cv.calcOpticalFlowPyrLK(prev,now,p,None,**params)
    back,rev,_=cv.calcOpticalFlowPyrLK(now,prev,q,None,**params)
    good=((ok==1)&(rev==1)&(error<24)).ravel()
    good &= np.linalg.norm(back.reshape(-1,2)-p,axis=1)<1.25
    q=q.reshape(-1,2)
    good &= np.all((q>=0)&(q<now.shape[::-1]),axis=1)
    return q,good


def _camera(p,q,size):
    if len(p)<10:
        return None
    affine,mask=cv.estimateAffinePartial2D(p,q,ransacReprojThreshold=1.7,maxIters=150,confidence=.995)
    if affine is None or not np.isfinite(affine).all() or mask.sum()<max(9,.6*len(p)):
        return None
    keep=mask.ravel()==1
    # Reject a local cluster mistaken for the whole background.
    if np.any(np.ptp(p[keep],axis=0)/size<.35) or not .8<=np.linalg.norm(affine[0,:2])<=1.25:
        return None
    residual=p[keep]@affine[:,:2].T+affine[:,2]-q[keep]
    noise=float(np.percentile(np.linalg.norm(residual,axis=1),75))
    if noise>.95:
        return None
    return affine,noise


class _Region:
    """Independent screen-space evidence. This never supplies or repairs an LK track."""
    def __init__(self,box,ring,total):
        self.box=box
        self.ring=ring
        self.total=total
        self.cut=None
        self.checked=0
        self.values={}

    def measure(self,frame,delta,background,distinct):
        self.checked+=1
        if not distinct:
            return
        inside=sum(cv.mean(delta[self.box])[:3])/3
        mask=background[self.ring]
        outside=None
        if cv.countNonZero(mask)>=max(24,.05*mask.size):
            outside=sum(cv.mean(delta[self.ring],mask=mask)[:3])/3
        self.values[frame]=(inside,outside)

    def report(self):
        n=len(self.values)
        out=dict(estado="corte" if self.cut else "medido" if n else "inconclusivo",
                 pares_examinados=self.checked,cobertura_pct=round(100*self.checked/self.total,1),
                 pares_distintos=n,exposicoes_semelhantes=self.checked-n)
        if self.cut:
            out["possivel_corte_quadro"]=self.cut
        if not n:
            out["motivo"]="Sem pares visualmente distintos no trecho."
            return out
        inside=[x for x,_ in self.values.values()]
        paired=[(x,y) for x,y in self.values.values() if y is not None]
        out.update(diferenca_caixa_255=round(float(np.mean(inside)),3),
                   pares_caixa_estavel_pct=round(100*sum(x<=1 for x in inside)/n,1),
                   picos_quadros=sorted(self.values,key=lambda i:-self.values[i][0])[:3],
                   cobertura_entorno_pct=round(100*len(paired)/n,1))
        if paired:
            a,b=np.mean(paired,axis=0)
            out.update(diferenca_entorno_255=round(float(b),3),
                       caixa_menos_entorno_255=round(float(a-b),3))
        else:
            out["entorno"]="Sem área livre suficiente para comparar."
        return out


class _Track:
    def __init__(self,source,size,original,fps):
        self.source,self.size,self.original,self.fps=source,size,original,fps
        x,y,w,h=source.caixa
        self.center=np.array([x+w/2,y+h/2])*size
        self.initial=self.center.copy()
        self.extent=np.array([w,h])*size
        self.points=None
        self.initial_count=0
        self.linear=np.eye(2)
        self.net=np.zeros(2)
        self.distance=0.
        self.pairs=[]
        self.stop=None
        self.region=_Region(self.rect(),self.rect(max(6,min(self.extent)*.35)),source.fim-source.inicio)

    def rect(self,pad=0):
        radius=self.extent/2+pad
        x,y=np.maximum(0,np.floor(self.center-radius)).astype(int)
        r,b=np.minimum(self.size,np.ceil(self.center+radius)).astype(int)
        return np.s_[y:b,x:r]

    def fail(self,frame,state,reason):
        self.stop=dict(estado=state,quadro_interrupcao=frame,motivo=reason)

    def begin(self,gray,frame):
        mask=np.zeros_like(gray)
        mask[self.rect()]=255
        self.points=_points(gray,mask,60,max(3.,min(self.extent)/18))
        self.initial_count=len(self.points)
        if self.initial_count<5 or np.any(np.ptp(self.points,axis=0)<.15*self.extent):
            self.fail(frame,"inconclusivo","Pouca textura distribuída na caixa inicial.")

    def step(self,frame,camera,q,good):
        if good.sum()<max(5,.35*self.initial_count,.5*len(self.points)):
            self.fail(frame,"perda","Pontos insuficientes após a verificação de ida e volta.")
            return
        p,q=self.points[good],q[good]
        affine,noise=camera
        a,b=affine[:,:2],affine[:,2]
        residual=q-(p@a.T+b)
        shift=np.median(residual,axis=0)
        center=a@self.center+b+shift
        extent=self.extent*np.linalg.norm(a[0])
        linear=a@self.linear
        if (np.any(center<0) or np.any(center>=self.size) or
                not .25<np.linalg.norm(linear[0])<4):
            self.fail(frame,"perda","Centro saiu da imagem ou a escala acumulada saiu da faixa confiável.")
            return
        inside=np.all(np.abs(q-center)<extent*.73,axis=1)
        if inside.sum()<max(5,.35*self.initial_count) or np.any(np.ptp(q[inside],axis=0)<.1*extent):
            self.fail(frame,"perda","Os pontos restantes se concentraram ou saíram da região acompanhada.")
            return
        self.points=q[inside]
        self.center,self.extent,self.linear=center,extent,linear
        # Express residuals in the first image's axes, including under camera zoom/roll.
        corrected=np.linalg.solve(linear,shift)/self.size
        self.net+=corrected
        self.distance+=float(np.linalg.norm(corrected*self.original))
        # A stable centroid can hide movement of the arms and legs.
        activity=float(np.percentile(np.linalg.norm(residual[inside],axis=1),85))
        self.pairs.append((frame,activity,activity<=max(.42,1.8*noise),len(self.points)))

    def report(self):
        src=self.source
        n=len(self.pairs)
        answer=dict(nome=src.nome,inicio=src.inicio,fim=src.fim,caixa=list(src.caixa),
                    pares_medidos=n,cobertura_pct=round(100*n/(src.fim-src.inicio),1),
                    pontos_iniciais=self.initial_count,regiao_fixa=self.region.report(),
                    **(self.stop or dict(estado="medido")))
        if not n:
            return answer
        quiet=[]
        start=None
        distinct=[pair for pair in self.pairs if pair[0] in self.region.values]
        for frame,_,still,_ in distinct+[(self.pairs[-1][0]+1,0,False,0)]:
            if still and start is None:
                start=frame-1
            if not still and start is not None:
                if frame-1-start>=max(3,ceil(.2*self.fps)):
                    quiet.append([start,frame-1])
                start=None
        quiet.sort(key=lambda r:r[0]-r[1])
        last=self.pairs[-1][0]
        answer.update(ultimo_medido=last,pontos_finais=self.pairs[-1][3],
            deslocamento_relativo_uv=self.net.round(5).tolist(),
            deslocamento_relativo_px=round(float(np.linalg.norm(self.net*self.original)),2),
            percurso_relativo_px=round(self.distance,2),
            deslocamento_tela_uv=((self.center-self.initial)/self.size).round(5).tolist(),
            pares_distintos_medidos=len(distinct),
            pares_imoveis_pct=round(100*sum(row[2] for row in distinct)/len(distinct),1) if distinct else None,
            pausas_quadros=quiet[:5],pico_quadro=max(distinct,key=lambda row:row[1])[0] if distinct else None)
        return answer


def _step(tracks,prev,now,frame,fixed):
    gray=cv.cvtColor(prev,cv.COLOR_BGR2GRAY)
    current=cv.cvtColor(now,cv.COLOR_BGR2GRAY)
    mask=np.full_like(gray,255)
    fixed_mask=mask.copy()
    # Blurring only for duplicate screening attenuates block noise around edges.
    diff=cv.absdiff(prev,now)
    softened=cv.absdiff(cv.GaussianBlur(prev,(3,3),.8),cv.GaussianBlur(now,(3,3),.8))
    change=cv.max(cv.max(softened[:,:,0],softened[:,:,1]),softened[:,:,2])
    distinct=(cv.countNonZero(cv.compare(change,12,cv.CMP_GT))>.0015*change.size
              or cv.countNonZero(cv.compare(change,22,cv.CMP_GT))>.0006*change.size
              or cv.mean(change)[0]>3.)
    large=sum(cv.mean(diff)[:3])/3>26 and np.mean(np.max(diff,axis=2)>22)>.58
    for track in tracks:
        fixed_mask[track.region.box]=0
        if not track.stop:
            mask[track.rect(5)]=0
        if track.points is None and not track.stop:
            track.begin(gray,frame-1)
    active=[t for t in tracks if not t.stop]
    camera=None
    if active or large:
        bg=_points(gray,mask,180,7)
        combined=np.concatenate([bg]+[t.points for t in active])
        offset=len(bg)
        if len(combined):
            q,valid=_flow(gray,current,combined)
            bg_valid=valid[:offset]
            camera=_camera(bg[bg_valid],q[:offset][bg_valid],tracks[0].size)
        if large and camera is None and (not len(combined) or valid.mean()<.32):
            for t in tracks:
                t.region.cut=frame
                if not t.stop:
                    t.fail(frame,"corte","Possível corte ou flash. Delimite outra faixa.")
            return
    for t in tracks:
        t.region.measure(frame,diff,fixed_mask,distinct)
    # The user may explicitly supply a locked camera. Keep the actor validity
    # and cut checks above/below identical even when there is no usable backdrop.
    if fixed:
        camera=(np.eye(2,3),0.)
    if camera is None:
        for t in active:
            t.fail(frame,"inconclusivo","Fundo insuficiente ou movimento de câmera ambíguo.")
        return
    for track in active:
        end=offset+len(track.points)
        track.step(frame,camera,q[offset:end],valid[offset:end])
        offset=end


def _windows(ranges):
    windows=[]
    latest={}
    for item in sorted(ranges,key=lambda r:r.inicio):
        key=item.nome.casefold()
        if item.inicio<=latest.get(key,0):
            raise ValueError("RASTREIO_NOME: faixas do mesmo ator não podem se sobrepor.")
        latest[key]=item.fim
        if windows and item.inicio<=windows[-1][1]:
            windows[-1][1]=max(item.fim,windows[-1][1])
        else:
            windows.append([item.inicio,item.fim])
    return windows


def rastrear_acao(video:f.Arquivo,faixas:Annotated[list[Faixa],Field(min_length=1,max_length=16)],
                  camera_fixa:Annotated[bool,Field(strict=True)]=False)->dict:
    """Meça o movimento relativo ao fundo em regiões de um MP4 privado. Marque caixas justas
    [x,y,largura,altura] em UV no primeiro quadro de cada faixa. Quadros a partir de 1, fim
    inclusivo. Só declare camera_fixa=true se a câmera for travada. Repita a marcação após cortes
    ou perdas. regiao_fixa mede variação de pixels na tela, sem identificar nem rastrear atores."""
    if type(camera_fixa) is not bool:
        raise ValueError("RASTREIO_CAMERA: declare true ou false.")
    if not 1<=len(faixas)<=16:
        raise ValueError("RASTREIO_FAIXAS: use de 1 a 16 faixas.")
    ranges=[Faixa.model_validate(x) for x in faixas]
    windows=_windows(ranges)
    path=f.recurso(video,(".mp4",))
    st=path.stat()
    if st.st_nlink!=1 or st.st_size>1024**3:
        raise ValueError("RASTREIO_ARQUIVO: MP4 de até 1 GiB sem links.")
    with path.open("rb") as stream:
        if stream.read(12)[4:8]!=b"ftyp":
            raise ValueError("RASTREIO_MP4: cabeçalho inválido.")
    cap=cv.VideoCapture(str(path),cv.CAP_FFMPEG)
    try:
        width,height,total,fps=[cap.get(k) for k in (cv.CAP_PROP_FRAME_WIDTH,cv.CAP_PROP_FRAME_HEIGHT,
                                                      cv.CAP_PROP_FRAME_COUNT,cv.CAP_PROP_FPS)]
        if (not cap.isOpened() or not all(map(isfinite,(width,height,total,fps)))
                or min(width,height)<32 or max(width,height)>4096 or width*height>4096*2160
                or not 1<=fps<=240 or not 2<=total<=86400*fps):
            raise ValueError("RASTREIO_FORMATO: MP4 legível até 4096×2160 e 240 fps.")
        count=sum(b-a+1 for a,b in windows)
        if windows[-1][1]>int(total):
            raise ValueError("RASTREIO_TEMPO: último quadro além do vídeo.")
        if count>min(1800,ceil(30*fps),5_400_000_000//(width*height)) or sum(x.fim-x.inicio for x in ranges)>7200:
            raise ValueError("RASTREIO_LIMITE: reduza os trechos, a resolução ou o número de atores.")
        original=np.array([int(width),int(height)])
        size=np.maximum(16,np.rint(original*min(1.,480/max(original))).astype(int))
        tracks=[_Track(s,size,original,fps) for s in ranges]
        for first,last in windows:
            if first>1 and (not cap.set(cv.CAP_PROP_POS_FRAMES,first-1) or
                            abs(cap.get(cv.CAP_PROP_POS_FRAMES)-(first-1))>.5):
                raise ValueError("RASTREIO_BUSCA: falha ao localizar o início.")
            for frame in range(first,last+1):
                ok,image=cap.read()
                if not ok or image.shape[:2]!=tuple(original[::-1]):
                    raise ValueError("RASTREIO_LEITURA: arquivo incompleto ou dimensão variável.")
                now=cv.resize(image,tuple(size),interpolation=cv.INTER_AREA)
                if frame>first:
                    active=[t for t in tracks if t.source.inicio<frame<=t.source.fim and not t.region.cut]
                    if active:
                        _step(active,prev,now,frame,camera_fixa)
                prev=now
    except cv.error as exc:
        raise ValueError("RASTREIO_LEITURA: imagem ou fluxo óptico inválido.") from exc
    finally:
        cap.release()
    return dict(fps=round(fps,4),quadros_total=int(total),quadros_lidos=count,base_px=size.tolist(),
                camera="fixa declarada" if camera_fixa else "estimada pelo fundo",
                faixas=[t.report() for t in tracks],
                leitura="LK ida e volta. Sem compensação se a câmera for declarada fixa. "
                        "Métricas até ultimo_medido, UV e pixels do quadro inicial. "
                        "Percentuais de imobilidade excluem exposições semelhantes. Rótulos não comprovam identidade.",
                leitura_regiao="regiao_fixa compara pixels na caixa inicial e no entorno livre das demais caixas. "
                               "Pode incluir câmera, efeitos e cenário redesenhado. Não mede deslocamento do ator.")
