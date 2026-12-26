"""Leitura, análise de profundidade e separação dos planos do Travessia."""
from __future__ import annotations

import hashlib
import io
import os
import threading
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

HOME = Path(__file__).resolve().parent.parent
MODELS = Path(os.environ.get('TRAVESSIA_MODELS') or HOME / 'modelos')
DEMO = HOME / 'demo'

# As imagens do exemplo v13 têm mapas calculados anteriormente. É importante
# comparar o conteúdo, pois o índice pode ser reutilizado por outra imagem.
DEMO_IDS = (
    'cc75b90977df8f02995b6ebc66a7878ef96f742b3801903aaaaa83e466f51b4f',
    '74bcc3474c1d37e85e4196c8a1d36df9c82f03b483a246d3b593cfa816c051a3',
    '2e5d35b2bc2535cedc1a8a917bfad9bd0f784b931a6de01c9e7ab6ffabc4ad39',
    'e6555e2e23c782b9bfb03dcfe9eff03a63c915c541890459f3f5203ca2b51d8a',
    '590d8c41f6c437940a66dbdd3f36539feb31f848604f95a42435664179ac045c',
)
LOCK = threading.RLock()
_assets = OrderedDict()


def local_file(root, relative):
    base = Path(root).resolve()
    p = (base / relative).resolve()
    if not p.is_relative_to(base) or not p.is_file():
        raise ValueError(f'Arquivo ausente ou fora do projeto: {relative}')
    return p


def resize(a, w, h, mode=cv.INTER_LINEAR):
    if a.shape[:2] == (h, w):
        return a
    return cv.resize(a, (w, h), interpolation=mode)


def fit(a, size):
    h, w = a.shape[:2]
    r = min(1, size / max(w, h))
    return resize(a, max(2, round(w*r)), max(2, round(h*r)), cv.INTER_AREA)


def byte(a):
    return np.clip(a, 0, 255).astype(np.uint8)


def norm(a, low=0., high=100.):
    lo, hi = np.percentile(a, (low, high))
    if hi - lo < 1e-5:
        return np.full(a.shape, .5, np.float32)
    return np.clip((a - float(lo)) / float(hi - lo), 0, 1).astype(np.float32)


def read_image(blob, mode='RGB'):
    with Image.open(io.BytesIO(blob)) as pic:
        w, h = pic.size
        if min(w, h) < 2 or w*h > 64_000_000:
            raise ValueError('Use imagens de pelo menos 2 × 2 e até 64 megapixels.')
        pic.draft(mode, (4800, 4800))
        pic = ImageOps.exif_transpose(pic)
        pic.thumbnail((4800, 4800), Image.Resampling.LANCZOS)
        if 'A' in pic.getbands() or 'transparency' in pic.info:
            rgba = pic.convert('RGBA')
            if mode == 'L':
                alpha = rgba.getchannel('A')
                return np.asarray(alpha if alpha.getextrema()[0] < 255 else rgba.convert('L'))
            pic = Image.new('RGB', rgba.size, (14, 16, 24))
            pic.paste(rgba, mask=rgba.getchannel('A'))
        return np.asarray(pic.convert(mode))


def model(*names):
    for name in names:
        path = MODELS / name
        if path.is_file():
            st = path.stat()
            return (str(path), st.st_size, st.st_mtime_ns)
    return None


@lru_cache(maxsize=3)
def session(signature):
    import onnxruntime as ort
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = min(4, max(1, (os.cpu_count() or 2) - 1))
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    return ort.InferenceSession(signature[0], sess_options=opts, providers=['CPUExecutionProvider'])


def dims(sh, w, h):
    return tuple(a if isinstance(a, int) and a > 0 else b for a, b in zip(sh[-2:][::-1], (w, h)))


def infer_map(signature, pic, segment=False):
    sess = session(signature)
    inp = sess.get_inputs()[0]
    h, w = pic.shape[:2]
    # Depth Anything usa blocos de 14 pixels. Respeitar a resolução fixa
    # quando ela constar no grafo, inclusive se for quadrada.
    scale = 518 / max(w, h)
    shape = (320, 320) if segment else tuple(max(56, round(n*scale/14)*14) for n in (w, h))
    w, h = dims(inp.shape, *shape)
    rgb = resize(pic, w, h, cv.INTER_CUBIC).astype(np.float32)
    rgb /= max(1., float(rgb.max())) if segment else 255.
    rgb -= np.float32([.485, .456, .406])
    rgb /= np.float32([.229, .224, .225])
    ten = np.ascontiguousarray(rgb.transpose(2, 0, 1)[None])
    out = sess.run([sess.get_outputs()[0].name], {inp.name: ten})[0].squeeze()
    if out.ndim != 2 or not np.isfinite(out).all() or np.ptp(out) < 1e-6:
        raise ValueError('Mapa de inferência inválido.')
    return norm(out)


def fallback_depth(pic):
    # Aproximação monocular sem modelo. O peso de foco local é limitado para
    # não transformar a textura fina em relevo.
    small = fit(pic, 448)
    lum = cv.cvtColor(small, cv.COLOR_RGB2GRAY).astype(np.float32) / 255
    h, w = lum.shape
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    sharp = np.abs(lum - cv.GaussianBlur(lum, (0, 0), 1.5))
    detail = norm(cv.GaussianBlur(sharp, (0, 0), max(1, max(w, h)/28)), 2., 98.)
    falloff = np.exp(-((x/w - .5)**2 * 7 + (y/h - .55)**2 * 4))
    return .08 + .35 * y/h + .32 * falloff + .24 * detail


def depth(root, digest, pic, signature, notes):
    h, w = pic.shape[:2]
    if digest in DEMO_IDS:
        src = DEMO / 'depth' / f'{DEMO_IDS.index(digest)}.png'
        if src.is_file():
            d = read_image(src.read_bytes(), 'L')
            return resize(d, w, h), 'Depth Anything v2 · exemplo'
    cache = (root / 'cache-depth').resolve()
    key = hashlib.sha256(f'v14.2/{digest}/{signature}'.encode()).hexdigest()
    saved = cache / f'{key}.png'
    cache_ok = cache.is_relative_to(root) and not saved.is_symlink()
    method = 'Depth Anything v2' if signature else 'Profundidade aproximada'
    if cache_ok and saved.is_file():
        try:
            d = read_image(saved.read_bytes(), 'L')
            return resize(d, w, h), method
        except (ValueError, OSError):
            pass
    if signature:
        try:
            field = infer_map(signature, pic)
        except Exception as exc:
            notes.append(f'Depth Anything indisponível ({type(exc).__name__}). Usando estimativa local.')
            return depth(root, digest, pic, None, notes)
    else:
        field = fallback_depth(pic)
    gray = byte(field * 255)
    if cache_ok:
        try:
            cache.mkdir(exist_ok=True)
            if not saved.exists() and len(list(cache.glob('*.png'))) < 512:
                with saved.open('xb') as fp:
                    Image.fromarray(gray).save(fp, format='PNG')
        except OSError:
            pass  # Projetos em mídia somente leitura também funcionam.
    return resize(gray, w, h), method


def subject(pic, field, u2, notes):
    h, w = pic.shape[:2]
    small = fit(pic, 448)
    sh, sw = small.shape[:2]
    # Silhueta destacada no mapa neural. Preservar reflexos e estruturas
    # finas conectadas ao assunto mesmo quando a cor é igual à do céu.
    hist = cv.calcHist([field], [0], None, [256], [0, 256]).ravel()/field.size
    if .19 < hist[:16].sum() < .94 and hist[16:82].sum() < .055:
        edge = cv.threshold(field, 0, 255, cv.THRESH_OTSU)[0]
        profile = np.clip((np.arange(256)-.29*edge)/max(8., .62*edge), 0, 1)
        return cv.LUT(field, byte(profile*profile*(3-2*profile)*255)), 'Silhueta por profundidade'
    if u2:
        try:
            alpha = resize(infer_map(u2, pic, True), sw, sh)
            proportion = (alpha > .50).mean()
            if .01 < proportion < .9:
                return resize(byte(alpha * 255), w, h, cv.INTER_CUBIC), 'U²-NetP'
        except Exception as exc:
            notes.append(f'Recorte U²-NetP indisponível ({type(exc).__name__}). Usando segmentação local.')
    z = resize(field, sw, sh).astype(np.float32)
    # O algoritmo GrabCut recebe amostras nos dois extremos de profundidade
    # e refina a fronteira com base nas cores da própria fotografia.
    z = norm(z, 5, 95)
    mask = np.where(z > .52, cv.GC_PR_FGD, cv.GC_PR_BGD).astype(np.uint8)
    mask[z > .87] = cv.GC_FGD
    mask[z < .11] = cv.GC_BGD
    if min(sw, sh) >= 16 and np.any(mask == cv.GC_BGD) and np.any(mask == cv.GC_FGD):
        try:
            cv.grabCut(small, mask, None, None, None, 2, cv.GC_INIT_WITH_MASK)
        except cv.error:
            pass
    seg = (mask & 1) * 255
    seg = cv.morphologyEx(seg, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    return resize(seg, w, h, cv.INTER_CUBIC), 'Profundidade + GrabCut'


def lama(pic, holes, signature):
    sess = session(signature)
    image, mask = sorted(sess.get_inputs(), key=lambda x: ('mask' in x.name.lower() or x.shape[1] == 1))
    w, h = dims(image.shape, 512, 512)
    im = resize(pic, w, h, cv.INTER_AREA).astype(np.float32)/255
    hole = (resize(holes, w, h) > 32).astype(np.float32)
    output = sess.run(None, {
        image.name: np.ascontiguousarray(im.transpose(2, 0, 1)[None]),
        mask.name: hole[None, None]
    })[0][0].transpose(1, 2, 0)
    if output.shape[2] != 3 or not np.isfinite(output).all():
        raise ValueError('Saída LaMa inválida.')
    result = byte(output * (255. if output.max() <= 1.5 else 1.))
    return resize(result, pic.shape[1], pic.shape[0], cv.INTER_CUBIC)


def restore(pic, alpha, signature, notes):
    h, w = pic.shape[:2]
    # Apenas os pixels ocultados pelo objeto são substituídos. Manter o
    # restante na resolução da fotografia evita a perda de detalhe do fundo.
    holes = (alpha > 100).astype(np.uint8)*255
    holes = cv.dilate(holes, None, iterations=max(1, min(w, h)//560))
    fill = None
    if signature:
        try:
            fill = lama(pic, holes, signature)
        except Exception as exc:
            notes.append(f'LaMa indisponível ({type(exc).__name__}). Usando inpainting Telea.')
    if fill is None:
        small = fit(pic, 640)
        sh, sw = small.shape[:2]
        smallmask = resize(holes, sw, sh, cv.INTER_NEAREST)
        fill = cv.inpaint(small, smallmask, 3, cv.INPAINT_TELEA)
        fill = resize(fill, w, h, cv.INTER_CUBIC)
        label = 'Telea'
    else:
        label = 'LaMa'
    dst = pic.copy()
    cv.copyTo(fill, holes, dst)
    return dst, label


@dataclass(frozen=True)
class Asset:
    rgb: np.ndarray
    depth: np.ndarray
    background: np.ndarray | None
    masks: tuple
    method: str
    notes: tuple

    @property
    def size(self):
        return sum(a.nbytes for a in (self.rgb, self.depth, self.background, *self.masks) if a is not None)


def prepare(root, source, scene):
    root = Path(root).resolve()
    blob = local_file(root, source).read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    paths = [o['mascara'] for o in scene.get('objetos', ()) if o.get('mascara')]
    if scene.get('mascara'):
        paths = [scene['mascara']]
    if len(paths) > 6:
        raise ValueError('Até seis máscaras independentes por cena.')
    blobs = [local_file(root, name).read_bytes() for name in paths]
    masks_id = tuple(hashlib.sha256(b).hexdigest() for b in blobs)
    layered = bool(paths) or scene.get('tipo') in {'telescopio', 'retrato', 'paisagem', 'livre'}
    layered = bool(scene.get('camadas', layered)) and scene.get('tipo') != 'estatica'
    depth_sig = model('depth-anything-v2-small.onnx')
    u2_sig = model('u2netp.onnx')
    lama_sig = model('lama_fp32.onnx', 'lama.onnx')
    depth_png = local_file(root, scene['mapa_local']).read_bytes() if scene.get('mapa_local') else None
    key = (digest, masks_id, layered, depth_sig, u2_sig, lama_sig,
           hashlib.sha256(depth_png).digest() if depth_png else None)
    with LOCK:
        if key in _assets:
            _assets.move_to_end(key)
            return _assets[key]
        notes, masks = [], []
        pic = read_image(blob)
        h, w = pic.shape[:2]
        if depth_png:
            field, method = resize(read_image(depth_png, 'L'), w, h), 'Mapa de profundidade do projeto'
        else:
            field, method = depth(root, digest, pic, depth_sig, notes)
        bg = None
        if layered:
            if blobs:
                masks = [resize(read_image(b, 'L'), w, h) for b in blobs]
                cut = 'Máscara manual'
            else:
                mask, cut = subject(pic, field, u2_sig, notes)
                masks = [mask]
            union = masks[0].copy()
            for m in masks[1:]:
                cv.max(union, m, union)
            if .001 < np.mean(union > 100) < .95:
                bg, tool = restore(pic, union, lama_sig, notes)
                method += f' · {cut} · {tool}'
                masks = [cv.GaussianBlur(m, (0, 0), max(.65, min(w,h)/1100)) for m in masks]
            else:
                notes.append('Recorte inconclusivo. Aplicada paralaxe por profundidade.')
                masks = []
        if method.startswith('Profundidade aproximada'):
            notes.append('Sem o modelo Depth Anything. A profundidade foi estimada por foco e posição.')
        value = Asset(pic, field, bg, tuple(masks), method, tuple(notes))
        _assets[key] = value
        while len(_assets) > 1 and (len(_assets) > 12 or sum(a.size for a in _assets.values()) > 200*1024*1024):
            _assets.popitem(last=False)
        return value
