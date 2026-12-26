"""Motor de vídeo local do Travessia Studio.

Os caminhos dos recursos são relativos à pasta do projeto. O módulo não
baixa modelos nem cria processos até que uma exportação seja solicitada.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

import cv2 as cv
import imageio_ffmpeg
import numpy as np
from PIL import Image

if __package__:
    from . import engine_assets as assets, engine_fx as fx
    from .engine_text import Overlay
else:
    import engine_assets as assets
    import engine_fx as fx
    from engine_text import Overlay


# As tarefas paralelas são quadros completos. Evitar que cada operação
# do OpenCV crie outro grupo de threads e sature o processador.
cv.setNumThreads(1)
HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
TRANSITIONS = {'match_zoom', 'dark_travel', 'glow_travel', 'dissolve', 'corte'}


def number(value, lo, hi, label):
    v = float(value)
    if not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError(f'{label} deve ficar entre {lo} e {hi}.')
    return v


def checked_scene(scene, n, images, centers):
    s = dict(scene)
    index = int(s.get('imagem', n))
    if index < 0 or index >= len(images):
        raise ValueError(f'Cena {n+1} sem imagem válida.')
    s['imagem'] = index
    s['tipo'] = s.get('tipo') or 'livre'
    if s['tipo'] not in fx.EFFECTS:
        raise ValueError(f'Efeito inválido na cena {n+1}.')
    s['curva'] = s.get('curva', 'suave')
    s['intensidade'] = number(s.get('intensidade', 1.), 0, 2, 'Intensidade')
    s['duracao'] = number(s.get('duracao', 5.), .01, 86400, 'Duração')
    camera = s.get('camera') or fx.DEFAULT_CAM
    if len(camera) != 8:
        raise ValueError(f'Câmera inválida na cena {n+1}.')
    s['camera'] = tuple(number(x, 0, 1, 'Centro') if i < 4 else
                        number(x, .02, 3, 'Zoom') if i < 6 else
                        number(x, -360, 360, 'Inclinação') for i, x in enumerate(camera))
    points = s.get('centros') or centers.get(str(index)) or centers.get(index) or [[.5, .5]]
    s['centros'] = [(number(x, 0, 1, 'Centro X'), number(y, 0, 1, 'Centro Y')) for x,y in points]
    if s.get('foco'):
        if len(s['foco']) != 2:
            raise ValueError('O foco deve indicar os planos inicial e final.')
        s['foco'] = [number(x, 0, 1, 'Foco') for x in s['foco']]
    if s.get('objetos'):
        s['objetos'] = [dict(o, velocidade=number(o.get('velocidade', 1.+i*.22), -6, 6, 'Velocidade'),
                             dx=number(o.get('dx', 0.), -1, 1, 'Deslocamento X'),
                             dy=number(o.get('dy', 0.), -1, 1, 'Deslocamento Y'))
                        for i, o in enumerate(s['objetos']) if o.get('mascara')]
    return s


class Timeline:
    def __init__(self, config, root, w, h):
        if min(w, h) < 16 or max(w, h) > 4096 or w*h > 4096*2160:
            raise ValueError('Resolução fora do intervalo suportado (até 4096 × 2160 ou 2160 × 4096).')
        self.w, self.h = w, h
        self.root = Path(root).resolve()
        self.images = config.get('imagens') or []
        centers = config.get('centros') or {}
        self.scenes = [checked_scene(s, i, self.images, centers)
                       for i, s in enumerate(config.get('cenas') or [])]
        if not self.scenes:
            raise ValueError('Inclua pelo menos uma cena no projeto.')
        self.transitions, self.starts = [], []
        self.duration = 0.
        transitions = config.get('transicoes') or []
        for i, s in enumerate(self.scenes):
            self.starts.append(self.duration)
            self.duration += s['duracao']
            tr = (transitions[i] if i < len(transitions) else None) or {}
            typ = tr.get('tipo') or 'corte'
            if typ not in TRANSITIONS:
                raise ValueError(f'Transição inválida após a cena {i+1}.')
            dur = number(tr.get('duracao', .8), 0., 3600, 'Duração da transição')
            dur = 0. if typ == 'corte' or i == len(self.scenes)-1 else min(dur, s['duracao'])
            self.transitions.append((typ, dur))
        self.style = config.get('estilo') or {}
        self.text = Overlay(config)
        output = config.get('saida') or {}
        self.fps = int(number(output.get('fps', 30), 1, 60, 'Quadros por segundo'))
        self.frames = max(1, round(self.duration*self.fps))
        self.quality = output.get('qualidade', 'alta')
        if self.quality not in ('rapida', 'alta', 'maxima'):
            raise ValueError('Qualidade desconhecida.')
        # Há sempre uma amostra analítica a cada quadro. Na qualidade máxima
        # os quadros intermediários recebem também compensação bidirecional.
        self.optical = (self.quality == 'maxima' and self.fps == 60
                        and output.get('interpolacao', True))
        self.prepared = OrderedDict()
        self.fields = fx.Fields(5 if self.quality == 'maxima' else 8)
        self.lock = threading.Lock()
        self.methods, self.notes = set(), set()

    def asset(self, idx):
        with self.lock:
            if idx not in self.prepared:
                s = self.scenes[idx]
                p = assets.prepare(self.root, self.images[s['imagem']], s)
                self.methods.add(p.method)
                self.notes.update(p.notes)
                self.prepared[idx] = p
                while len(self.prepared) > 3:
                    self.prepared.popitem(last=False)
            else:
                self.prepared.move_to_end(idx)
            return self.prepared[idx]

    def scene(self, idx, local, zoom=1., prior_zoom=None):
        s = self.scenes[idx]
        return fx.take(self.asset(idx), s, s['centros'], local, zoom,
                       self.w, self.h, self.fps, self.quality, self.style.get('luz', True),
                       self.fields, prior_zoom)

    def frame(self, t):
        t = min(max(float(t), 0.), self.duration)
        i = bisect_right(self.starts, t)-1
        local = t-self.starts[i]
        kind, dur = self.transitions[i]
        remaining = self.scenes[i]['duracao']-local
        travel, warm, opacity = 0., 0., 1.
        if not dur or remaining > dur:
            pixels = self.scene(i, local)
        else:
            k = fx.clamp(1-remaining/dur)
            bell = math.sin(math.pi*k)
            strength = {'match_zoom':1.25, 'dissolve':0.}.get(kind, .48)
            a = self.scene(i, local, 1+strength*fx.smooth(k),
                           1+strength*fx.smooth(k-1/(self.fps*dur)))
            b = self.scene(i+1, 0., 1+strength*fx.smooth(1-k))
            if kind in ('dark_travel', 'glow_travel'):
                wa, wb = fx.smooth(1-k/.59), fx.smooth((k-.41)/.59)
                travel = bell
                warm = bell if kind == 'glow_travel' else 0.
            else:
                wb = fx.smooth((k-.28)/.44 if kind == 'match_zoom' else k)
                wa = 1.-wb
                if kind == 'match_zoom':
                    travel = bell*.75
            pixels = cv.addWeighted(a, wa, b, wb, 0.)
            opacity = fx.smooth(abs(1.-2*k))
            if k >= .5:
                i += 1
                local = 0.
        pixels = fx.finish(pixels, t, self.style, travel, warm)
        return pixels, (self.scenes[i], i, local, t, opacity)

    def compose(self, pixels, caption):
        return self.text.draw(Image.fromarray(pixels), *caption)


def preview(config, root, t, width, height):
    """Imagem RGB no instante t, em segundos desde o início do projeto."""
    line = Timeline(config, root, int(width), int(height))
    return line.compose(*line.frame(t))


def probe(config, root):
    """Amostra o movimento das cenas sem transição, legendas ou ruído final."""
    output = config.get('saida') or {}
    w, h = int(output.get('largura', 1080)), int(output.get('altura', 1920))
    ratio = 384 / max(1, w, h)
    line = Timeline(config, root, max(16, round(w*ratio)), max(16, round(h*ratio)))
    results = []
    for idx, s in enumerate(line.scenes):
        delta = min(1., s['duracao']*.7)
        t = .5*(s['duracao']-delta)
        a, b = line.scene(idx, t), line.scene(idx, t+delta)
        diff = float(cv.absdiff(a, b).mean())
        data = line.asset(idx)
        results.append({'indice': idx, 'tipo': s['tipo'], 'diff1s': round(diff, 3),
                        'intervalo': round(delta, 4), 'metodo': data.method,
                        'camadas': 1+len(data.masks)})
    return {'cenas': results, 'duracao': line.duration, 'avisos': sorted(line.notes)}


def temporal(previous, current):
    # Mistura por pixel ponderada pelo resíduo de movimento. O peso se
    # aproxima de zero em mudanças bruscas, evitando trilhas entre planos.
    h, w = current.shape[:2]
    diff = cv.cvtColor(cv.absdiff(previous, current), cv.COLOR_RGB2GRAY)
    field = cv.resize(diff, (w//4, h//4), interpolation=cv.INTER_AREA)
    weight = .21*cv.exp(field.astype(np.float32)*(-1./11))
    return fx.mix(current, previous, assets.resize(weight, w, h))


def interpolate(before, middle, after):
    """Compensa o movimento de duas imagens vizinhas no instante intermediário.

    O quadro analítico de 60 Hz protege regiões recém-reveladas e detalhes
    nos quais os dois fluxos discordam, como reflexos e partículas.
    """
    h, w = middle.shape[:2]
    r = min(1., 448/max(w, h))
    sw, sh = max(16, round(w*r)), max(16, round(h*r))

    def reduced(img):
        return cv.cvtColor(assets.resize(img, sw, sh, cv.INTER_AREA), cv.COLOR_RGB2GRAY)

    a, b, ref = map(reduced, (before, after, middle))
    args = (None, .5, 3, 15, 3, 5, 1.2, 0)
    forward = cv.calcOpticalFlowFarneback(a, b, *args)
    reverse = cv.calcOpticalFlowFarneback(b, a, *args)
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    px = xx+forward[..., 0]
    py = yy+forward[..., 1]
    residual = forward + fx.sample(reverse, px, py)
    agreement = cv.exp(-.75*(residual[..., 0]**2+residual[..., 1]**2))
    flow = (forward-reverse)*.25
    dx, dy = flow[..., 0], flow[..., 1]
    left = fx.sample(a, xx-dx, yy-dy)
    right = fx.sample(b, xx+dx, yy+dy)
    error = cv.absdiff(left, right).astype(np.float32)
    error += cv.absdiff(ref, cv.addWeighted(left, .5, right, .5, 0))
    # Limitar o peso da interpolação nos pontos de baixa confiança.
    amount = .35*agreement*cv.exp(error*(-1/14))
    if float(amount.mean()) < .035:
        return middle
    dx = assets.resize(dx*(w/sw), w, h)
    dy = assets.resize(dy*(h/sh), w, h)
    rows = np.arange(h, dtype=np.float32)[:, None]
    cols = np.arange(w, dtype=np.float32)[None, :]
    a = fx.sample(before, cols-dx, rows-dy)
    b = fx.sample(after, cols+dx, rows+dy)
    return fx.mix(middle, cv.addWeighted(a, .5, b, .5, 0), assets.resize(amount, w, h))


def _frames(line, workers, cancelled):
    # A fila contém no máximo um quadro por worker e um quadro à espera da
    # codificação. Coleta em ordem cronológica mesmo se os cálculos inverterem.
    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='Travessia')
    pending = deque()
    previous = last_index = None
    try:
        for i in range(line.frames):
            if cancelled():
                raise InterruptedError('Exportação cancelada.')
            ahead = max(workers, 2 if line.optical else 1)
            while i+len(pending) < min(i+ahead, line.frames):
                n = i+len(pending)
                pending.append(pool.submit(line.frame, n / line.fps))
            current, caption = pending.popleft().result()
            if cancelled():
                raise InterruptedError('Exportação cancelada.')
            if (line.optical and i % 2 and pending and last_index == caption[1]
                    and caption[-1] == 1.):
                following, details = pending[0].result()
                if details[1] == last_index and details[-1] == 1.:
                    output = interpolate(previous, current, following)
                else:
                    output = current
                del following
            elif line.quality != 'rapida' and previous is not None and last_index == caption[1]:
                output = temporal(previous, current)
            else:
                output = current
            previous, last_index = current, caption[1]
            yield line.compose(output, caption)
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def _command(exe, line, audio, path, workers):
    c = [exe, '-hide_banner', '-loglevel', 'error', '-nostdin', '-xerror',
         '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{line.w}x{line.h}',
         '-r', str(line.fps), '-i', 'pipe:0']
    if audio:
        c += ['-protocol_whitelist', 'file', '-i', str(audio)]
    crf, preset = {'rapida':(21, 'veryfast'), 'alta':(17, 'fast'), 'maxima':(15, 'medium')}[line.quality]
    encoder_threads = max(1,min(6,int(os.environ.get('TRAVESSIA_ENCODE_THREADS','6')), (os.cpu_count() or 2)-workers))
    c += ['-map', '0:v:0', '-c:v', 'libx264', '-threads', str(encoder_threads), '-pix_fmt', 'yuv420p',
          '-crf', str(crf), '-preset', preset, '-vf',
          'scale=out_color_matrix=bt709,setsar=1,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709',
          '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709']
    if audio:
        af = []
        if line.style.get('normalizar'):
            af += ['highpass=f=60', 'loudnorm=I=-16:TP=-1.5:LRA=11']
        volume = number(line.style.get('volume', 1.), 0., 5., 'Volume')
        duration = line.frames / line.fps
        af += [f'volume={volume}', 'aresample=48000', f'apad=whole_len={round(duration*48000)}', f'atrim=end_sample={round(duration*48000)}', 'asetpts=N/SR/TB']
        c += ['-map', '1:a:0', '-af', ','.join(af), '-c:a', 'aac', '-ar', '48000', '-b:a', '192k']
    else:
        c += ['-an']
    return c + ['-map_metadata', '-1', '-movflags', '+faststart', str(path)]


def _wait(proc, cancelled, timeout):
    start = time.monotonic()
    while proc.poll() is None:
        if cancelled() or time.monotonic()-start > timeout:
            proc.kill()
            proc.wait()
            if cancelled():
                raise InterruptedError('Exportação cancelada.')
            raise TimeoutError('O FFmpeg excedeu o limite de tempo.')
        time.sleep(.075)
    return proc.returncode


def _encode(command, line, workers, progress, cancelled, log):
    with log.open('wb') as err:
        p = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                             stderr=err, creationflags=HIDDEN)
        stream = _frames(line, workers, cancelled)
        try:
            for i, frame in enumerate(stream):
                p.stdin.write(frame.tobytes())
                if i % max(1, line.fps//3) == 0 or i == line.frames-1:
                    progress(.02+.9*(i+1)/line.frames, f'Quadro {i+1} de {line.frames}')
            p.stdin.close()
            status = _wait(p, cancelled, 1200)
        except BaseException:
            if p.poll() is None:
                p.kill()
            p.wait()
            try:
                p.stdin.close()
            except BrokenPipeError:
                pass
            raise
        finally:
            stream.close()
    if status:
        raise RuntimeError('O FFmpeg não concluiu a codificação.')


def _check(exe, path, line, audio, cancelled, folder):
    if not path.is_file() or path.stat().st_size < 128:
        raise RuntimeError('Nenhum vídeo foi gerado.')
    # Decodificar todas as faixas e contar os quadros efetivamente lidos.
    cmd = [exe, '-nostdin', '-hide_banner', '-nostats', '-xerror', '-progress', 'pipe:1',
           '-i', str(path), '-map', '0:v:0']
    if audio:
        cmd += ['-map', '0:a:0']
    cmd += ['-f', 'null', '-']
    status = folder / 'verify.txt'
    info = folder / 'streams.txt'
    with status.open('wb') as stdout, info.open('wb') as stderr:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                creationflags=HIDDEN)
        code = _wait(proc, cancelled, max(180., line.duration*5.))
    report = info.read_text('utf-8', errors='replace')
    progress = status.read_text('utf-8', errors='replace')
    frames = re.findall(r'^frame=\s*(\d+)', progress, re.M)
    duration = re.search(r'Duration: (\d+):(\d+):([.\d]+)', report)
    seconds = (int(duration[1])*3600 + int(duration[2])*60 + float(duration[3])) if duration else -1
    size = f'{line.w}x{line.h}'
    video = next((s for s in report.splitlines() if 'Video: h264' in s), '')
    rate = re.search(r'([\d.]+) fps\b', video)
    if (code or not frames or int(frames[-1]) != line.frames or 'progress=end' not in progress or
            size not in video or 'yuv420p' not in video or not rate or abs(float(rate[1])-line.fps) > .02 or
            abs(seconds-line.frames/line.fps) > .055 or
            (audio and not any('Audio: aac' in x and '48000 Hz' in x for x in report.splitlines()))):
        raise RuntimeError(f'O vídeo não passou na verificação das faixas e dos {line.frames} quadros. '
                           + report[-350:])


def render(config, root, out, progress=None, cancelled=None):
    """Produz um MP4 sem sobrescrever um destino existente. Valida antes de entregar."""
    progress = progress or (lambda value, status: None)
    cancelled = cancelled or (lambda: False)
    if cancelled():
        raise InterruptedError('Exportação cancelada.')
    settings = config.get('saida') or {}
    w = int(settings.get('largura', 1080))
    h = int(settings.get('altura', 1920))
    if w % 2 or h % 2:
        raise ValueError('A largura e a altura precisam ser pares para vídeo H.264.')
    line = Timeline(config, root, w, h)
    audio = assets.local_file(root, config['audio']) if config.get('audio') else None
    for scene in line.scenes:
        assets.local_file(root, line.images[scene['imagem']])
    cap = 1 if w*h > 2560*1440 else (3 if w*h > 1280*720 else 5)
    workers = max(1, min(cap, int(settings.get('threads', 2)), (os.cpu_count() or 2)-1))
    return render_timeline(line, audio, out, progress, cancelled, workers)


def render_timeline(line, audio, out, progress, cancelled, workers=1):
    """Codificação e validação comuns ao Studio e à linha do tempo multimídia."""
    start = time.monotonic()
    target = Path(out).resolve()
    if target.exists():
        raise FileExistsError(f'Já existe um arquivo de saída chamado {target.name}.')
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    progress(.01, 'Preparando os planos da cena')
    with tempfile.TemporaryDirectory(prefix='travessia-video-') as tmp:
        folder = Path(tmp)
        video, log = folder / 'export.mp4', folder / 'erro.txt'
        cmd = _command(exe, line, audio, video, workers)
        try:
            _encode(cmd, line, workers, progress, cancelled, log)
        except (RuntimeError, BrokenPipeError) as exc:
            message = log.read_text('utf-8', errors='replace')[-1024:] if log.exists() else ''
            raise RuntimeError('Falha ao codificar o MP4. ' + (message.strip() or str(exc))) from exc
        progress(.94, 'Verificando vídeo, duração e faixas')
        _check(exe, video, line, audio, cancelled, folder)
        if cancelled():
            raise InterruptedError('Exportação cancelada.')
        target.parent.mkdir(parents=True, exist_ok=True)
        fp = target.open('xb')
        try:
            with fp, video.open('rb') as src:
                shutil.copyfileobj(src, fp, length=1024*1024)
            if target.stat().st_size != video.stat().st_size:
                raise OSError('O MP4 não foi salvo por completo.')
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    progress(1., 'Vídeo exportado e verificado')
    return {'arquivo': str(target), 'largura': line.w, 'altura': line.h, 'fps': line.fps,
            'quadros': line.frames, 'duracao': line.frames/line.fps, 'audio': bool(audio),
            'interpolacao': 'bidirecional' if line.optical else 'analítica',
            'avisos': sorted(line.notes), 'metodos': sorted(line.methods),
            'segundos': round(time.monotonic()-start, 2)}
