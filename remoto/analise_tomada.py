"""Evidence for a private shot review. Operates on an already authorized local MP4.

No file names or image data enter the report. Visual estimates are triage, not
body tracking. The caller resolves the grant and checks its library boundary.
"""
from contextlib import contextmanager
import math
from pathlib import Path
import subprocess

import cv2 as cv
import numpy as np


def _require(ok, issue):
    if not ok:
        raise ValueError("TOMADA_" + issue)


def _times(raw, events=False):
    if raw is None:
        return []
    _require(isinstance(raw, (tuple, list)) and len(raw) <= 12, "MARCAS: até 12 instantes.")
    values = []
    for item in raw:
        if events and isinstance(item, dict):
            item = next((item[k] for k in ("segundo", "instante", "inicio", "tempo_s") if k in item), None)
        _require(type(item) in (float, int) and 0 <= item < 86400, "TEMPO: use segundos positivos ou zero.")
        values.append(float(item))
    return sorted(set(values))


@contextmanager
def _reader(path, start):
    cap = cv.VideoCapture(str(path), cv.CAP_FFMPEG)
    try:
        _require(cap.isOpened(), "VIDEO: contêiner ou codec indisponível.")
        if start:
            _require(cap.set(cv.CAP_PROP_POS_FRAMES, start), "JANELA: falha ao localizar o quadro.")
        yield cap
    finally:
        cap.release()


def _probe(path, seconds, foco=True):
    _require(path.suffix.lower()==".mp4" and path.resolve()==path and path.is_file(), "ARQUIVO")
    st = path.stat()
    _require(st.st_nlink==1 and 12 <= st.st_size <= 1024**3, "ARQUIVO: até 1 GiB sem links.")
    with path.open("rb") as f:
        _require(f.read(12)[4:8]==b"ftyp", "MP4")
    with _reader(path, 0) as cap:
        fps = cap.get(cv.CAP_PROP_FPS)
        width, height, total = [int(cap.get(k)) for k in
                                (cv.CAP_PROP_FRAME_WIDTH, cv.CAP_PROP_FRAME_HEIGHT, cv.CAP_PROP_FRAME_COUNT)]
    _require(1 <= fps <= 240 and 2 <= total < 86400*fps and 32 <= min(width,height)
             and max(width,height) <= 4096 and width*height <= 4096*2160, "FORMATO")
    budget = min(int(30*fps), 1800, 5400000000//(width*height), total)
    first, stop = 0, budget
    if seconds:
        _require(seconds[-1] < total/fps, "MARCA_FORA_DO_VIDEO")
        if not foco and total<=budget:
            return width, height, total, fps, first, stop
        low = int(seconds[0]*fps)
        high = min(total-1, round(seconds[-1]*fps))
        _require(high-low < budget, "JANELA: aproxime os instantes marcados.")
        first = max(0, low-min(round(.6*fps), (budget-high+low-1)//2))
        stop = min(total, first+budget, max(first+24, high+1+round(.6*fps)))
        first = max(0, min(first, stop-min(24,budget)))
    return width, height, total, fps, first, stop


def _tracks(a, b, mask):
    # Balance feature density in the center and border of the shot.
    groups = [cv.goodFeaturesToTrack(a, 70, .015, 5, mask=m) for m in (mask, 255-mask)]
    if any(x is None or len(x)<6 for x in groups):
        return None
    points = np.concatenate(groups)
    kw = dict(winSize=(15,15), maxLevel=2, criteria=(cv.TERM_CRITERIA_COUNT|cv.TERM_CRITERIA_EPS,12,.03))
    moved, ok, err = cv.calcOpticalFlowPyrLK(a,b,points,None,**kw)
    back, ok_back, _ = cv.calcOpticalFlowPyrLK(b,a,moved,None,**kw)
    valid = ((ok==1) & (ok_back==1) & (err<23)).ravel()
    valid &= np.linalg.norm((points-back)[:,0,:],axis=1) < 1.5
    edge = np.arange(len(points)) < len(groups[0])
    border, center = valid & edge, valid & ~edge
    if border.sum()<6 or center.sum()<5:
        return None
    # The median flow on the periphery estimates a background translation.
    # Quantify residual motion after compensating for camera pan/zoom/rotation.
    transform, inliers = cv.estimateAffinePartial2D(points[border],moved[border],
                                                    ransacReprojThreshold=1.8,maxIters=80)
    if transform is None or inliers.sum()<max(5,.55*border.sum()) or not np.isfinite(transform).all():
        return None
    model = cv.transform(points,transform)
    camera = np.linalg.norm((model-points)[:,0,:],axis=1)
    residual = np.linalg.norm((model-moved)[:,0,:],axis=1)
    return (float(np.median(camera[border])),float(np.percentile(residual[center],90)),
            float(np.percentile(residual[border],75)),float(np.hypot(*transform[0,:2])))


def _hist(bgr):
    hist = cv.calcHist([bgr],[0,1,2],None,[8,8,8],[0,256,0,256,0,256])
    return hist/(bgr.shape[0]*bgr.shape[1])


def _visual(path, dims):
    width,height,total,fps,first,stop = dims
    size = tuple(max(12,round(x*min(1.,320/max(width,height)))) for x in (width,height))
    w,h = size
    edge = np.full((h,w),255,np.uint8)
    mid = np.s_[h//7:h-h//7,w//7:w-w//7]
    edge[mid] = 0
    cuts, changes, spans, markers, flows, clock = [], [], [], [], [], []
    prev = anchor = None
    begin = 0
    with _reader(path,first) as cap:
        for i in range(stop-first):
            ok, image = cap.read()
            if not ok:
                break
            _require(image.shape[:2]==(height,width), "DIMENSOES_VARIAVEIS")
            clock.append(cap.get(cv.CAP_PROP_POS_MSEC)/1000)
            tiny = cv.resize(image,size,interpolation=cv.INTER_AREA)
            gray = cv.cvtColor(tiny,cv.COLOR_BGR2GRAY)
            if prev is not None:
                diff = float(cv.absdiff(prev,tiny).mean())
                changes.append(diff)
                if diff<=.5 and cv.absdiff(anchor,tiny).mean()<=.75:
                    prev, last = tiny,gray
                    continue
                spans.append((begin,i))
                begin = i
                flow = _tracks(last,gray,edge)
                # Separate hard cuts from very fast changes within a stable background.
                border = cv.mean(cv.absdiff(last,gray),mask=edge)[0]
                if diff>24 and border>19 and (flow is None or diff>50) and (
                        cv.compareHist(_hist(prev),_hist(tiny),cv.HISTCMP_BHATTACHARYYA)>.44 or diff>55):
                    cuts.append(i)
                else:
                    if flow is not None:
                        flows.append((i,*flow))
                        if abs(flow[3]-1)>.075:
                            markers.append((i,"conferir escala ou mudança de lente"))
                    if diff>4 and border<.75*diff and cv.compareHist(
                            _hist(prev[mid]),_hist(tiny[mid]),cv.HISTCMP_BHATTACHARYYA)>.25:
                        markers.append((i,"conferir aparência e figurino"))
            prev = anchor = tiny
            last = gray
    n=len(clock)
    _require(n>=2,"QUADROS")
    spans.append((begin,n))
    t=np.array(clock,dtype=float)
    pts = bool(np.isfinite(t).all() and np.all(np.diff(t)>0) and abs(t[0]-first/fps)<=.25)
    if not pts:
        t=(first+np.arange(n))/fps
    end=float(t[-1]+1/fps)
    _require(0 < end-t[0] <= 31,"JANELA: duração de apresentação fora dos limites.")
    stamp=lambda index:round(float(t[index] if index<n else end),4)
    holds = sorted([(a,b) for a,b in spans if b-a>=3 and stamp(b)-stamp(a)>=.2],
                   key=lambda ab:ab[0]-ab[1])
    moving = np.array(flows,dtype=float)
    movement = dict(base_px=list(size),pares_estimados=len(flows),pares_distintos=len(spans)-1,
                    referencia="Centro e borda são aproximações. Não identificam personagens nem pés.")
    if flows:
        # Each row describes a pair, in the reduced coordinate system.
        cam,body,drift = moving[:,1],moving[:,2],moving[:,3]
        movement.update(camera_p90_px=round(float(np.percentile(cam,90)),2),
                        centro_relativo_p90_px=round(float(np.percentile(body,90)),2),
                        deriva_borda_p75_px=round(float(np.percentile(drift,75)),2))
        rigid=(cam>1) & (body<.45)
        movement["pares_movimento_global"]=int(rigid.sum())
        if rigid.sum()>=4:
            markers.append((flows[int(np.flatnonzero(rigid)[0])][0],"conferir câmera movendo a imagem inteira"))
        if np.count_nonzero(drift>1.7)>=3:
            markers.append((flows[int(np.argmax(drift))][0],"conferir estabilidade do cenário"))
    # Prioritize a range of different concerns over repeated alarms of one kind.
    alerts = {}
    for i, note in markers:
        alerts.setdefault(note,[]).append(stamp(i))
    seq=np.array([b-a for a,b in spans])
    peak = sorted((i+1 for i in range(len(changes)) if i+1 not in cuts),
                  key=lambda i:-changes[i-1])[:4]
    report=dict(fps=round(fps,4),resolucao=[width,height],quadros=n,quadros_total=total,
                duracao_s=round(total/fps,4),inicio_s=stamp(0),fim_s=stamp(n),parcial=first>0 or n<total,
                relogio="PTS" if pts else "FPS nominal",cortes_s=[stamp(i) for i in cuts[:14]],
                possiveis_cortes=len(cuts),movimento=movement,
                diferenca_media_255=round(float(np.mean(changes)),2),
                mudancas_fortes_s=[stamp(i) for i in peak],
                exposicoes=dict(um=int(sum(seq==1)),dois=int(sum(seq==2)),tres_ou_mais=int(sum(seq>2)),
                                 pausas_s=[[stamp(a),stamp(b)] for a,b in holds[:5]]),
                alertas=[dict(rever=note,instantes_s=times[:4],total=len(times)) for note,times in alerts.items()])
    preferred=[i for i,_ in markers[:3]] + [a for a,_ in holds[:2]] + peak
    return report,t,cuts,preferred,[a for a,_ in spans]


def _audio(path, first, end, events, fps):
    import hashlib
    try:
        import imageio_ffmpeg
        cmd=[imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-protocol_whitelist","file,pipe",
             "-f","mov","-ss",str(first),"-i",str(path),"-map","0:a:0?","-vn","-sn","-dn",
             "-t",str(end-first),"-af","aresample=16000:async=1:first_pts=0",
             "-ac","1","-ar","16000","-f","f32le","pipe:1"]
        p=subprocess.run(cmd,capture_output=True,timeout=22,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except (ImportError,OSError,RuntimeError,subprocess.TimeoutExpired):
        return {"estado":"decodificador indisponível"}
    if p.returncode:
        missing=b"does not contain any stream" in p.stderr or b"matches no streams" in p.stderr
        return {"estado":"sem faixa" if missing else "erro de leitura"}
    signal = np.frombuffer(p.stdout,dtype="<f4")
    if not len(signal) or not np.isfinite(signal).all():
        return {"estado":"sem amostras na janela"}
    # 10 ms attack envelope. Peak rises are candidates, not semantic labels.
    rms=np.sqrt(np.mean(np.square(np.pad(signal,(0,(-len(signal))%160)).reshape(-1,160),
                                  dtype=np.float64),axis=1))
    db=lambda x:round(20*math.log10(max(1e-6,float(x))),1)
    delta=np.diff(rms,prepend=0)
    threshold=max(.005,.035*float(rms.max()),float(np.median(np.abs(delta)))*6)
    hits=[]
    for i in np.flatnonzero(delta>threshold):
        if i==0 and first>.01:
            continue
        if not hits or i-hits[-1]>=7:
            hits.append(i)
        elif delta[i]>delta[hits[-1]]:
            hits[-1]=i
    stamp=lambda i:round(float(first+i*.01),3)
    ranked=sorted(hits,key=lambda i:-delta[i])[:16]
    sync=[]
    for mark in events:
        row={"evento_s":mark}
        if not first<=mark<end:
            row["estado"]="fora da janela"
        else:
            near=min((stamp(x) for x in hits),key=lambda s:abs(s-mark),default=None)
            if near is None or abs(near-mark)>.4:
                row["estado"]="sem ataque próximo"
            else:
                row.update(ataque_s=near,desvio_ms=round(1000*(near-mark)),
                           estado="rever" if abs(near-mark)>max(.06,2/fps) else "próximo")
        sync.append(row)
    return dict(estado="silêncio" if rms.max()<.001 else "medido",
                sha256_pcm=hashlib.sha256(p.stdout).hexdigest(),formato_pcm="mono/16000/f32le",
                duracao_analisada_s=round(len(signal)/16000,3),pico_dbfs=db(np.abs(signal).max()),
                envelope_dbfs=[db(part.max()) for part in np.array_split(rms,min(16,len(rms)))],
                transientes_s=[stamp(x) for x in sorted(ranked)],sincronia=sync,
                referencia="Mono. Máximo RMS por segmento igual. Desvio positivo indica atraso. Confirme a origem do som.")


def _evidence(path,dims,t,marks,cuts,preferred,starts):
    width,height,_,_,first,_=dims
    # Keep requested frames, a spread across the full window and neighboring frames around changes.
    count=min(24,len(t))
    slots=set()
    def add(index):
        if 0<=index<len(t) and len(slots)<count:
            slots.add(int(index))
    requested=[int(np.argmin(abs(t-second))) for second in marks if t[0]-.05<=second<=t[-1]+.05]
    # Include the first and last frame. Use neighbouring drawings rather
    # than several identical exposures of the current drawing for a hit.
    add(0)
    add(len(t)-1)
    for i in requested:
        add(i)
    taken={int(np.searchsorted(starts,i,side="right"))-1 for i in slots}
    def distinct(j):
        if 0<=j<len(starts) and j not in taken:
            add(starts[j])
            taken.add(j)
    for j in np.linspace(0,len(starts)-1,7,dtype=int):
        distinct(j)
    for i in requested+cuts[:4]+preferred:
        j=int(np.searchsorted(starts,i,side="right"))-1
        for k in (j,j-1,j+1):
            distinct(k)
    while len(slots)<count and len(taken)<len(starts):
        distinct(max((j for j in range(len(starts)) if j not in taken),
                     key=lambda j:min(abs(starts[j]-s) for s in slots)))
    while len(slots)<count:
        ordered=sorted(slots)
        a,b=max(zip(ordered,ordered[1:]),key=lambda ab:ab[1]-ab[0])
        add((a+b)//2)
    landscape=width>=height
    cols=2 if landscape else 3
    scale=(448 if landscape else 424)/max(width,height)
    w,h=max(8,round(width*scale)),max(8,round(height*scale))
    cell_w,cell_h=max(w,214)+4,h+36
    thumbs=[]
    with _reader(path,first) as cap:
        for i in range(max(slots)+1):
            _require(cap.grab(),"AMOSTRA")
            if i in slots:
                ok,frame=cap.retrieve()
                _require(ok and frame.shape[:2]==(height,width),"AMOSTRA")
                tile=np.full((cell_h,cell_w,3),18,np.uint8)
                x=(cell_w-w)//2
                tile[32:32+h,x:x+w]=cv.resize(frame,(w,h),interpolation=cv.INTER_AREA)
                label=f"#{first+i+1}   {t[i]:.3f} s"
                cv.putText(tile,label,(8,23),cv.FONT_HERSHEY_SIMPLEX,.59,(232,245,249),1,cv.LINE_AA)
                thumbs.append(tile)
    images=[]
    for i in range(0,len(thumbs),6):
        batch=thumbs[i:i+6]
        batch.extend(np.zeros_like(thumbs[0]) for _ in range((-len(batch))%cols))
        sheet=np.vstack([np.hstack(batch[j:j+cols]) for j in range(0,len(batch),cols)])
        ok,data=cv.imencode(".jpg",sheet,[cv.IMWRITE_JPEG_QUALITY,88])
        _require(ok,"JPEG")
        images.append(data.tobytes())
    return [round(float(t[i]),4) for i in sorted(slots)],images


def analisar(path:Path, *, eventos=None, segundos=None, foco=True):
    """Return (JSON report, up to four JPEG sheets). Times in seconds on the MP4 timeline.

    segundos selects up to 12 instants inside one review window. By default,
    review from zero for at most 30 s, 1,800 frames and 5.4 billion pixels.
    eventos accepts up to 12 sound cue times or records with segundo, instante,
    inicio or tempo_s. Set segundos too when targeting a later cue.
    """
    marks=_times(segundos)
    events=_times(eventos,True)
    path=Path(path).absolute()
    dims=_probe(path,marks,foco)
    report,t,cuts,preferred,starts=_visual(path,dims)
    report["audio"]=_audio(path,report["inicio_s"],report["fim_s"],events,dims[3])
    samples,images=_evidence(path,dims,t,marks+events,cuts,preferred,starts)
    report["amostras_s"]=samples
    report["exposicoes_amostradas"]=len({int(np.searchsorted(starts,int(np.argmin(abs(t-s))),side="right")) for s in samples})
    report["leitura"]="Triagem. Pausas e cortes podem ser intencionais. Não avalia identidade nem anatomia."
    return report,images
