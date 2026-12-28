"""Create a private contact sheet of the delivered shots on a common 24 fps clock."""
from __future__ import annotations

import math
from pathlib import Path
import tempfile

import filme as f
import midia


_GAP = 8
_LABEL = 24


def _layout(count, versions, width, height):
    # Keep the whole canvas under 24 MiB even for 64 pairs of portrait shots.
    for size in range(352, 63, -8):
        factor = min(size / width, min(size, 272) / height)
        w = 2 * max(1, round(width * factor / 2))
        h = 2 * max(1, round(height * factor / 2))
        block_w = 3 * (w + _GAP) + _GAP
        block_h = versions * (_LABEL + h) + 2 * _GAP
        candidates = []
        for cols in range(1, count + 1):
            x, y = cols * block_w, math.ceil(count / cols) * block_h
            if max(x, y) <= 4096 and x * y <= 8_000_000:
                candidates.append((abs(math.log((x / y) / 1.33)), cols))
        if candidates:
            return w, h, block_w, block_h, min(candidates)[1]
    raise ValueError('A grade de revisão ultrapassa o limite de pixels.')


def _samples(shots):
    if not 1 <= len(shots) <= 64:
        raise ValueError('A revisão requer de 1 a 64 tomadas.')
    frames = []
    start = 0
    for shot in shots:
        duration = shot['segundos']
        if type(duration) is not int or not 1 <= duration <= 7 or shot['inicio'] != start:
            raise ValueError('Linha do tempo inválida para a revisão.')
        # Midpoint of each third of the shot. Never sample the cut itself.
        frames.extend(start * 24 + duration * offset for offset in (4, 12, 20))
        start += duration
    if start > 120:
        raise ValueError('A revisão admite até 120 segundos.')
    return frames


def _extract(video, frames, width, height, raw, cancel):
    from autonomia import _ff

    select = '+'.join(f'eq(n,{index})' for index in frames)
    vf = (f"setpts=PTS-STARTPTS,fps=24:round=near,select='{select}',setpts=N,"
          f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=area,"
          f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    _ff([*midia.entrada(video), '-map', '0:v:0', '-an', '-sn', '-dn',
         '-vf', vf, '-frames:v', len(frames), '-pix_fmt', 'bgr24',
         '-threads', '1', '-f', 'rawvideo', raw], cancel)
    if raw.stat().st_size != width * height * 3 * len(frames):
        raise ValueError('Vídeo incompleto para os instantes solicitados na revisão.')


def previa(dest: Path, tomadas: list[dict], anterior: Path | None, cancelar) -> dict:
    """Publish once all versions have decoded at the same sample times."""
    import cv2 as cv
    import numpy as np

    if cancelar():
        raise InterruptedError()
    frames = _samples(tomadas)
    versions = [('atual', dest)]
    if anterior is not None:
        versions.insert(0, ('anterior', anterior))
    info = midia.sondar(dest)
    w, h, bw, bh, cols = _layout(len(tomadas), len(versions), info['largura'], info['altura'])
    width, height = cols * bw, math.ceil(len(tomadas) / cols) * bh
    sheet = np.full((height, width, 3), (24, 19, 15), np.uint8)
    with tempfile.TemporaryDirectory(prefix='crossing-review-') as temp:
        raw = Path(temp) / 'frames.bgr'
        for row, (label, path) in enumerate(versions):
            _extract(path, frames, w, h, raw, cancelar)
            with raw.open('rb') as stream:
                for index, frame in enumerate(frames):
                    if cancelar():
                        raise InterruptedError()
                    shot, pos = divmod(index, 3)
                    y = shot // cols * bh + _GAP + row * (h + _LABEL)
                    x = shot % cols * bw + _GAP + pos * (w + _GAP)
                    color = (202, 238, 116) if label == 'atual' else (227, 210, 193)
                    tag = f"{frame / 24:.2f}s"
                    if not pos:
                        tag = f"P{tomadas[shot]['plano']:02d}  {label.upper()}  " + (tag if w >= 170 else '')
                    text_width = cv.getTextSize(tag, cv.FONT_HERSHEY_SIMPLEX, 1, 1)[0][0]
                    scale = min(.45, (w - 2) / text_width)
                    cv.putText(sheet, tag, (x, y + 16), cv.FONT_HERSHEY_SIMPLEX,
                               scale, color, 1, cv.LINE_AA)
                    pixels = np.frombuffer(stream.read(w * h * 3), np.uint8)
                    sheet[y + _LABEL:y + _LABEL + h, x:x + w] = pixels.reshape(h, w, 3)
            raw.unlink()
        ok, data = cv.imencode('.jpg', sheet, [cv.IMWRITE_JPEG_QUALITY, 92])
        if not ok:
            raise ValueError('Falha ao codificar a grade de revisão.')
        result = Path(temp) / 'review.jpg'
        result.write_bytes(data)
        if cancelar():
            raise InterruptedError()
        source = midia.publicar(result, f.pasta('gerados') / ('revisao-' + f.uid() + '.jpg'))
    samples = [dict(plano=s['plano'], tempos_s=[round(v / 24, 6) for v in frames[3*i:3*i+3]])
               for i, s in enumerate(tomadas)]
    return dict(fonte=source, comparativa=anterior is not None, ordem=[v[0] for v in versions],
                miniaturas=len(frames) * len(versions), dimensoes=[width, height],
                colunas_de_planos=cols, amostras=samples)
