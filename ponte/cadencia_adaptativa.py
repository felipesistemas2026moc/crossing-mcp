"""Resample a single low-rate shot before assembly. Never interpolate across shots."""
from __future__ import annotations

import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

import cv2 as cv
import numpy as np

import acabamento_acao as post
import entremeios
import midia
import rife3d


_lock = threading.Lock()
_session = None
_key = None
_TAXAS = (6, 8, 15, 16)


def _check(cancel):
    if cancel():
        raise InterruptedError("Conversão de cadência cancelada.")


def _rede(cancel):
    """One validated session per process. Never cache media or inferred frames."""
    global _session, _key
    path, digest = rife3d._path()
    stat = path.stat()
    key = (path, digest, stat.st_size, stat.st_mtime_ns)
    while not _lock.acquire(timeout=.15):
        _check(cancel)
    try:
        _check(cancel)
        if _key != key or _session is None:
            _session = _key = None
            _session = rife3d.carregar()
            _key = key
        return _session
    finally:
        _lock.release()


def _par(a, b, proteger, qualidade):
    """Return DIS vectors and visibility masks, or a specific reason to hold."""
    if proteger:
        return None, 'impacto'
    small = [cv.resize(im, (128, 72), interpolation=cv.INTER_AREA) for im in (a,b)]
    x, y = [cv.cvtColor(im, cv.COLOR_BGR2GRAY) for im in small]
    if (abs(float(x.mean()-y.mean())) > 35 or
            abs(float((x > 236).mean()-(y > 236).mean())) > .16):
        return None, 'flash'
    if cv.absdiff(*small).mean() > 60:
        return None, 'corte'
    info = {}
    data, reason = entremeios.motion(a,b,info)
    if data is None:
        return None, reason
    left, right, grid, ab, ba, qa, qb = data
    strain, hidden = post.risco_distorcao(left,right,data)
    if strain >= .26 and hidden >= .30:
        return None, 'distorcao'
    # Endpoint consistency away from the moving subject can mask a disappearing
    # foreground. Check the changing pixels themselves before synthesizing.
    residual = cv.absdiff(left,cv.remap(right,grid+ab,None,cv.INTER_LINEAR,
                                        borderMode=cv.BORDER_REPLICATE))
    active = np.max(cv.absdiff(left,right),axis=2) > 20
    if active.sum() > 32:
        unsupported = float((np.max(residual,axis=2)[active] > 56).mean())
        if unsupported > .65 or hidden > .72:
            return None, 'oclusao'
    # Prefer DIS for rigid travel. Reserve inference for complex but supported
    # displacements. These thresholds are heuristics, not anatomical guarantees.
    motion = cv.magnitude(ab[:,:,0],ab[:,:,1])
    travel = float(np.percentile(motion[active],85)) if active.any() else 0.
    threshold = .009 if qualidade == 'alta' else .021
    use_rife = (qualidade != 'previa' and
                (travel >= threshold*max(left.shape[:2]) or strain >= .09 or hidden >= .13))
    h,w = a.shape[:2]
    sh,sw = left.shape[:2]
    if (sh,sw) != (h,w):
        scale = np.float32([w/sw,h/sh])
        ab,ba = (cv.resize(v,(w,h))*scale for v in (ab,ba))
        qa,qb = (cv.resize(v,(w,h)) for v in (qa,qb))
    return (ab,ba,qa,qb), 'rife' if use_rife else 'dis'


def _amostras(cap, n, frames, qualidade, cancel, proteger, rel):
    """Sequential decode with integer timestamps and at most two source frames."""
    def read(i):
        _check(cancel)
        ok,frame = cap.read()
        if not ok or frame.shape != (h,w,3):
            raise ValueError('CADENCIA_QUADRO: tomada incompleta ou dimensões variáveis.')
        ms = cap.get(cv.CAP_PROP_POS_MSEC)
        if i and ms > 0 and abs((ms-zero)*source/1000-i) > .24:
            raise ValueError('CADENCIA_TEMPO: use uma tomada com taxa constante.')
        return frame

    h,w = (int(cap.get(k)) for k in (cv.CAP_PROP_FRAME_HEIGHT, cv.CAP_PROP_FRAME_WIDTH))
    source = rel['fps_origem']
    a = read(0)
    zero = cap.get(cv.CAP_PROP_POS_MSEC)
    # Wan often includes one endpoint beyond the display interval. It supplies
    # motion for the final pair, then belongs to the next window. For ordinary
    # clips preserve both endpoints rather than cloning the last one.
    terminal = rel['ancora_terminal']
    den = frames if terminal else frames-1
    model = grid = None
    unavailable = False
    k = 0
    for i in range(n-1):
        b = read(i+1)
        data, mode = _par(a,b,i in proteger or i+1 in proteger,qualidade)
        _check(cancel)
        if data is None:
            rel['protecoes'][mode] = rel['protecoes'].get(mode,0)+1
            if mode in ('oclusao','distorcao') and len(rel['revisoes']) < 32:
                rel['revisoes'].append(dict(apos_quadro=i,motivo=mode))
        mask = None
        while k*(n-1) < (i+1)*den:
            _check(cancel)
            u = (k*(n-1)-i*den)/den
            if u == 0 or data is None:
                rel['originais' if u == 0 else 'preservados'] += 1
                # Endpoint alignment stretches ordinary motion slightly. Keep
                # hard cuts/holds on their actual presentation timestamps.
                yield b if not terminal and k*n >= (i+1)*frames else a
            else:
                synth = None
                if mode == 'rife' and not unavailable:
                    try:
                        if model is None:
                            model = _rede(cancel)
                        if not model.meio or u == .5:
                            synth = model.quadro(a,b,u)
                            rel['rife'] += 1
                        elif not rel['avisos']:
                            rel['avisos'].append('RIFE aceita somente meios. DIS nas demais frações.')
                    except InterruptedError:
                        raise
                    except Exception as exc:
                        # onnxruntime can raise several provider-specific exceptions.
                        # Keep failure visible without exposing paths in MCP output.
                        unavailable = True
                        rel['avisos'].append('RIFE indisponível ('+type(exc).__name__+'). Usado DIS.')
                if synth is None:
                    if grid is None:
                        grid = entremeios._grid(w,h)
                    synth = post.sintetizar(a,b,data,u,0,grid)
                    rel['dis'] += 1
                _check(cancel)
                if mask is None:
                    mask = post.fundo_estavel(a,b)
                yield post.ancorar(synth,a,mask)
            k += 1
        a = b
    if not terminal:
        rel['originais'] += 1
        yield a
    if cap.grab():
        raise ValueError('CADENCIA_TAMANHO: há quadros além do declarado.')


def _codificar(path, samples, w,h,frames,fps,cancel):
    args = midia.BASE+['-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}',
                       '-r',str(fps),'-i','pipe:0','-an','-c:v','libx264','-crf','13',
                       '-preset','veryfast','-threads','2','-pix_fmt','yuv420p',str(path)]
    proc = subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,creationflags=midia.FLAGS)
    count = 0
    try:
        for frame in samples:
            _check(cancel)
            proc.stdin.write(np.ascontiguousarray(frame).data)
            count += 1
        proc.stdin.close()
        end = time.monotonic()+60
        while proc.poll() is None:
            _check(cancel)
            if time.monotonic() > end:
                raise TimeoutError('CADENCIA_TEMPO: codificação excedeu o prazo.')
            time.sleep(.04)
        if proc.returncode or count != frames:
            raise ValueError('CADENCIA_SAIDA: quantidade de quadros divergente.')
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        if not proc.stdin.closed:
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass


def converter(path:Path, destino:Path, frames:int, fps:int, qualidade:str, cancel,
              *, terminal=False, preservar=()) -> dict:
    """Convert 6/8/15/16 Hz generated clips. Caller keeps audio and cut timing.

    Set terminal when the last frame conditions the next window. preservar is an
    optional iterable of zero-based source frame numbers for impact protection.
    On usado=False the caller should keep the source. No file is created then.
    """
    _check(cancel)
    path,destino = Path(path),Path(destino)
    if (type(frames) != int or not 2 <= frames <= 3600 or fps not in (24,30) or
            qualidade not in ('previa','producao','alta')):
        raise ValueError('CADENCIA_CONFIG: confira duração, taxa e qualidade.')
    if not path.is_file() or path.suffix.lower() != '.mp4' or path.is_symlink():
        raise ValueError('CADENCIA_FONTE: use uma tomada MP4 local.')
    if destino.suffix.lower() != '.mp4' or destino.exists() or destino.is_symlink():
        raise ValueError('CADENCIA_DESTINO: use um MP4 novo.')
    cap = cv.VideoCapture(str(path), cv.CAP_FFMPEG)
    try:
        w,h,n,rate = (cap.get(k) for k in (cv.CAP_PROP_FRAME_WIDTH,cv.CAP_PROP_FRAME_HEIGHT,
                                         cv.CAP_PROP_FRAME_COUNT,cv.CAP_PROP_FPS))
        if (not cap.isOpened() or not all(map(math.isfinite,(w,h,n,rate))) or min(w,h)<16
                or w*h>3840*2160 or (int(w)|int(h))%2 or not 1<=n<=7201 or rate<=0):
            raise ValueError('CADENCIA_FONTE: tomada inválida ou fora dos limites.')
        w,h,n = int(w),int(h),int(n)
        if n<2:
            raise ValueError('CADENCIA_CURTA: faltam quadros para interpolar.')
        # A 4n+1 workflow can include a conditioning frame exactly at the
        # requested end, even when the source is already at the delivery rate.
        anchor = bool(terminal or abs((n-1)*fps-frames*rate) < .01)
        clock = dict(quadros=frames,fps=fps,quadros_origem=n,fps_origem=round(rate,5),
                     ancora_terminal=anchor)
        if frames <= n or min(abs(rate-hz) for hz in _TAXAS) > .01:
            if abs(rate-fps) <= .01 and n-int(anchor) == frames:
                return dict(usado=False,metodo='nativo',avisos=[],**clock)
            aviso = ('Ajuste de cadência pelo FFmpeg sem interpolação adaptativa. '
                     'Pode haver repetição ou descarte de quadros.')
            return dict(usado=False,metodo='ffmpeg',avisos=[aviso],revisar=True,**clock)
        marks = set(preservar)
        if any(type(i)!=int or not 0<=i<n for i in marks):
            raise ValueError('CADENCIA_IMPACTO: quadro de proteção inválido.')
        rel = dict(usado=True,**clock,
                   originais=0,dis=0,rife=0,preservados=0,protecoes={},revisoes=[],avisos=[])
        samples = _amostras(cap,n,frames,qualidade,cancel,marks,rel)
        with tempfile.TemporaryDirectory(prefix='crossing-cadencia-') as tmp:
            out = Path(tmp)/'video.mp4'
            _codificar(out,samples,w,h,frames,fps,cancel)
            _check(cancel)
            with out.open('rb') as src, destino.open('xb') as dst:
                try:
                    shutil.copyfileobj(src,dst)
                    dst.flush()
                    _check(cancel)
                except BaseException:
                    dst.close()
                    destino.unlink(missing_ok=True)
                    raise
        rel['metodo'] = '+'.join(name for name in ('dis','rife') if rel[name]) or 'protegido'
        return rel
    finally:
        cap.release()
