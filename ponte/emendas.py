"""Local triage for joins expected to be continuous. Skip intentional cuts at the caller."""
from __future__ import annotations

from math import hypot, isfinite
from pathlib import Path

import cv2 as cv
import numpy as np


def _check(cancelar):
    if cancelar():
        raise InterruptedError("Análise da emenda cancelada.")


def _frames(path, tail, cancelar):
    _check(cancelar)
    p=Path(path).absolute()
    if (p.suffix.lower() not in (".mp4",".mov",".webm",".mkv",".avi")
            or not p.is_file() or p.resolve()!=p or p.stat().st_nlink!=1):
        raise ValueError("EMENDA_ARQUIVO: use um clipe local regular.")
    cap=cv.VideoCapture(str(p),cv.CAP_FFMPEG)
    try:
        w,h,n=[cap.get(k) for k in (cv.CAP_PROP_FRAME_WIDTH,cv.CAP_PROP_FRAME_HEIGHT,
                                    cv.CAP_PROP_FRAME_COUNT)]
        if (not cap.isOpened() or not all(map(isfinite,(w,h,n))) or min(w,h)<16
                or max(w,h)>8192 or w*h>8192*4320 or not 1<=n<=86400*240):
            raise ValueError("EMENDA_FORMATO: vídeo ilegível ou dimensões inválidas.")
        count=min(6,int(n))
        start=int(n)-count if tail else 0
        if start and (not cap.set(cv.CAP_PROP_POS_FRAMES,start)
                      or abs(cap.get(cv.CAP_PROP_POS_FRAMES)-start)>.5):
            raise ValueError("EMENDA_BUSCA: não foi possível localizar o fim do clipe.")
        scale=min(1.,288/max(w,h))
        size=tuple(max(16,round(d*scale)) for d in (w,h))
        frames=[]
        for _ in range(count):
            _check(cancelar)
            ok,frame=cap.read()
            if not ok or frame.shape[:2]!=(int(h),int(w)):
                raise ValueError("EMENDA_LEITURA: clipe incompleto ou de dimensão variável.")
            small=cv.resize(frame,size,interpolation=cv.INTER_AREA)
            frames.append(cv.cvtColor(small,cv.COLOR_BGR2YCrCb))
        return frames
    finally:
        cap.release()


def _overlap(shape,vector):
    h,w=shape
    x,y=map(round,vector)
    return (np.s_[max(-y,0):h-max(y,0),max(-x,0):w-max(x,0)],
            np.s_[max(y,0):h-max(-y,0),max(x,0):w-max(-x,0)])


def _background(a,b,window):
    """Peripheral phase correlation, checked against the translated overlap."""
    # A sharp central foreground can otherwise dominate the translation estimate.
    high_a=a-cv.GaussianBlur(a,(0,0),2.)
    high_b=b-cv.GaussianBlur(b,(0,0),2.)
    if min(float(high_a.std()),float(high_b.std()))<1.5:
        return None
    (dx,dy),strength=cv.phaseCorrelate(high_a*window,high_b*window)
    h,w=a.shape
    if not (strength>.22 and abs(dx)<w*.42 and abs(dy)<h*.42):
        return None
    before,after=_overlap(a.shape,(dx,dy))
    valid=(window[before]>.25)&(window[after]>.25)
    if np.count_nonzero(valid)<.08*w*h:
        return None
    left,right=high_a[before][valid],high_b[after][valid]
    norm=float(np.linalg.norm(left)*np.linalg.norm(right))
    if norm<1 or float(left@right)/norm<.65:
        return None
    return (dx,dy)


def _measure(prev,now,window,cancelar):
    _check(cancelar)
    before,after=prev.astype(np.float32),now.astype(np.float32)
    v=_background(before[:,:,0],after[:,:,0],window)
    if v is not None:
        # A small pan over detailed scenery can change nearly every pixel.
        # Compare only corresponding areas, then test the actual motion separately.
        source,target=_overlap(window.shape,v)
        before,after=before[source],after[target]
    d=after-before
    offset=d.mean(axis=(0,1),dtype=np.float64)
    # Remove global light/color offset to separate structural disagreement.
    structural=np.abs(d-offset).max(axis=2)
    return dict(luz=abs(float(offset[0])),cor=hypot(*offset[1:]),
                conteudo=float(structural.mean()),area_pct=float(np.mean(structural>36)*100),
                fundo_px=hypot(*v) if v is not None else None,vetor_px=v)


def _report(left,right,cancelar):
    h,w=left[0].shape[:2]
    base=dict(quadros=[len(left),len(right)],base_px=[w,h])
    if min(len(left),len(right))<3 or right[0].shape!=left[0].shape:
        return dict(revisar=False,estado="inconclusivo",motivo="Amostras curtas ou formatos incompatíveis.",
                    metricas=base)
    window=np.ones((h,w),np.float32)
    window[h//4:h-h//4,w//4:w-w//4]=0
    window=cv.GaussianBlur(window,(0,0),max(1.,min(w,h)/40))
    neighbors=[_measure(a,b,window,cancelar) for seq in (left,right) for a,b in zip(seq,seq[1:])]
    # Compare the seam and up to three further pairs straddling it. A single
    # flash at either edge cannot activate the persistent discontinuity gate.
    across=[_measure(a,b,window,cancelar) for a,b in zip(left[::-1][:4],right[:4])]
    seam=across[0]
    p80={}
    sustained={}
    for k in ("luz","cor","conteudo","area_pct","fundo_px"):
        local=[r[k] for r in neighbors if r[k] is not None]
        beyond=[r[k] for r in across[1:] if r[k] is not None]
        p80[k]=float(np.percentile(local,80)) if len(local)>=len(neighbors)*.6 else None
        sustained[k]=(min(seam[k],float(np.median(beyond))) if seam[k] is not None
                      and len(beyond)>=2 else None)
    def jump(k,minimum,ratio,pad):
        return (sustained[k] is not None and p80[k] is not None
                and sustained[k]>max(minimum,p80[k]*ratio+pad))
    reasons=[]
    if jump("luz",68,3.,18):
        reasons.append("luz")
    if jump("cor",58,3.,15):
        reasons.append("cor")
    if jump("conteudo",51,2.8,13) and sustained["area_pct"]>48:
        reasons.append("conteúdo")
    diagonal=hypot(w,h)
    if jump("fundo_px",diagonal*.085,4.,diagonal*.02):
        # The same direction must be visible in the other frame pairs.
        x,y=seam["vetor_px"]
        agrees=sum(x*a+y*b > .8*hypot(x,y)*hypot(a,b)
                   for a,b in (r["vetor_px"] for r in across[1:] if r["vetor_px"] is not None))
        if agrees>=2:
            reasons.append("deslocamento do fundo")
    def rounded(values):
        return {k:round(v,3) if v is not None else None for k,v in values.items() if k!="vetor_px"}
    base.update(fronteira=rounded(seam),vizinhos_p80=rounded(p80),persistente=rounded(sustained),
                vetor_fundo_px=[round(v,3) for v in seam["vetor_px"]] if seam["vetor_px"] else None,
                pares_fundo_validos=sum(r["fundo_px"] is not None for r in neighbors))
    _check(cancelar)
    return dict(revisar=bool(reasons),estado="revisar" if reasons else "medido",
                motivo=("Salto extremo e persistente de "+", ".join(reasons)+".") if reasons else
                       "Sem evidência suficiente de salto extremo persistente.",
                metricas=base,
                leitura="Y e distância CrCb na escala de 8 bits. Conteúdo mede variação espacial "
                        "após compensar a translação confiável. "
                        "Fundo em pixels da base reduzida, nulo se não confiável. Não avalia identidade.")


def avaliar(anterior:Path, atual:Path, cancelar=lambda:False)->dict:
    """Compare up to six frames per side of a continuous join. Never use on planned cuts.

    The caller authorizes both paths. The result is JSON-safe and carries no local paths.
    """
    try:
        left=_frames(anterior,True,cancelar)
        right=_frames(atual,False,cancelar)
        return _report(left,right,cancelar)
    except cv.error as exc:
        raise ValueError("EMENDA_LEITURA: falha na análise dos quadros.") from exc
