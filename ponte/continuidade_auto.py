"""Bounded temporal evidence for adjacent Wan windows in one continuous shot."""
from collections import deque
import hashlib
from pathlib import Path

import cv2 as cv
import numpy as np

import entremeios


def _check(cancel):
    if cancel():
        raise InterruptedError('Preparação da continuidade cancelada.')


def _janela(anterior, cancel, esperado=None):
    """Decode through EOF to keep the endpoint, including after B-frame delay."""
    _check(cancel)
    if not anterior.is_file() or anterior.suffix.lower() != '.mp4':
        raise ValueError('CONTINUIDADE_ORIGEM: falta a tomada Wan anterior.')
    cap = cv.VideoCapture(str(anterior))
    tail = deque(maxlen=6)
    try:
        n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv.CAP_PROP_FPS)
        h, w = (int(cap.get(k)) for k in (cv.CAP_PROP_FRAME_HEIGHT, cv.CAP_PROP_FRAME_WIDTH))
        if esperado is None:
            clock=5<=n<=16*120+1 and (n-1)%4==0 and abs(fps-16)<.01
        else:
            frames,rate=esperado
            clock=2<=n==frames<=241 and 1<=rate<=60 and abs(fps-rate)<.05
        if not cap.isOpened() or not clock or min(h,w)<32 or w*h>8294400:
            raise ValueError('CONTINUIDADE_JANELA: cadência, dimensões ou total de quadros inesperados.')
        for i in range(n):
            _check(cancel)
            ok, frame = cap.read()
            if not ok or frame.shape != (h,w,3):
                raise ValueError('CONTINUIDADE_QUADRO: janela incompleta ou tamanho variável.')
            tail.append(frame)
        if cap.grab():
            raise ValueError('CONTINUIDADE_QUADRO: contagem de quadros imprecisa.')
    finally:
        cap.release()
    return list(tail), n-1


def _estabilizar(tail, cancel):
    """Only attenuate noise in flat, stationary, consistently visible areas.

    Flow samples history into the endpoint's coordinates. No edge, shape or
    moving region of the endpoint is warped. Stop at the first discontinuity.
    """
    end = tail[-1]
    h,w = end.shape[:2]
    gray = cv.cvtColor(end, cv.COLOR_BGR2GRAY)
    eligible = cv.morphologyEx(gray,cv.MORPH_GRADIENT,np.ones((5,5),np.uint8)) <= 24
    grid = entremeios._grid(w,h)
    count = np.zeros((h,w),np.uint8)
    total = np.zeros_like(end,dtype=np.float32)
    history = 0
    reason = None
    for prev in reversed(tail[:-1]):
        _check(cancel)
        diff = cv.absdiff(end,prev)
        if diff.mean() > 30 or abs(float(gray.mean()-cv.cvtColor(prev,cv.COLOR_BGR2GRAY).mean())) > 10:
            reason = 'corte_ou_flash'
            break
        try:
            data, why = entremeios.motion(end,prev)
        except cv.error:
            reason = 'fluxo_indisponivel'
            break
        if data is None:
            if why != 'pausa':
                reason = why
                break
            aligned = prev
        else:
            a,_,_,ab,_,qa,_ = data
            sh,sw = a.shape[:2]
            if (sh,sw) != (h,w):
                ab = cv.resize(ab,(w,h))*np.float32([w/sw,h/sh])
                qa = cv.resize(qa,(w,h))
            stable = (qa >= .68) & (cv.magnitude(ab[...,0],ab[...,1]) <= 1.25)
            aligned = cv.remap(prev,grid+ab,None,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
            stable &= np.max(cv.absdiff(end,aligned),axis=2) <= 15
            if stable.mean() < .20:
                reason = 'movimento_ou_oclusao'
                break
            eligible &= stable
        # A changing silhouette must not reappear from an older sample.
        eligible &= np.max(diff,axis=2) <= 15
        eligible = cv.erode(eligible.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)
        total += eligible[...,None]*aligned
        count += eligible
        history += 1
    valid = count >= 3
    if history < 3 or valid.mean() < .10:
        return end, history, reason or 'pouca_evidencia'
    delta = total / np.maximum(count[...,None],1) - end
    # Up to three code values per channel. Never blur the spatial image.
    adjustment = np.clip(np.rint(.55*delta),-3,3) * valid[...,None]
    output = np.clip(end+adjustment,0,255).astype(np.uint8)
    return output, history, reason


def condicionar(anterior: Path, destino: Path, cancel, *, controle: Path | None = None, esperado=None) -> dict:
    """Write a single PNG reference by default. Only call within the same shot.

    Optional VACE video control is an experimental overlapping prefix, not a
    latent state. Request 4 extra frames and trim those 4 after inference if
    sobreposicao == 4. Include controle_sha256 in the render cache key.
    """
    if controle and esperado is not None:
        raise ValueError('CONTINUIDADE_CONTROLE: janela VACE exige o relógio original.')
    tail, index = _janela(anterior,cancel,esperado)
    anchor, history, reason = _estabilizar(tail,cancel)
    changed = int(np.any(anchor != tail[-1],axis=2).sum())
    result = dict(metodo='ancora_temporal' if changed else 'ultimo_quadro',
                  quadro_terminal=index, historico=history, pixels_ajustados=changed,
                  motivo=reason, sobreposicao=0, controle_sha256=None)
    created = []
    folder = False

    def save(path, image):
        _check(cancel)
        ok, blob = cv.imencode('.png',image)
        if not ok:
            raise ValueError('CONTINUIDADE_PNG: falha ao codificar a referência.')
        with path.open('xb') as stream:
            created.append(path)
            stream.write(blob)
        return blob

    try:
        if controle is not None and history >= 4:
            _check(cancel)
            controle.mkdir(mode=0o700)
            folder = True
            sha = hashlib.sha256()
            for i, frame in enumerate([*tail[-5:-1],anchor]):
                sha.update(save(controle/f'frame_{i:03d}.png',frame))
            result.update(sobreposicao=4,controle_sha256=sha.hexdigest())
        save(destino,anchor)
        _check(cancel)
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        if folder:
            controle.rmdir()
        raise
    return result
