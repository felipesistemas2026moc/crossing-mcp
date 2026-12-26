"""Projeção contínua da câmera e dos planos. Cores amostradas na saída nativa."""
from __future__ import annotations

import math
from collections import OrderedDict
from concurrent.futures import Future
from functools import lru_cache
from threading import Lock

import cv2 as cv
import numpy as np

if __package__:
    from .engine_assets import byte, resize
else:
    from engine_assets import byte, resize

TAU = 2 * math.pi
SPATIAL = {'disco', 'galaxia', 'estrela', 'telescopio'}
EFFECTS = SPATIAL | {'paisagem', 'retrato', 'agua', 'nuvens', 'livre', 'estatica'}
DEFAULT_CAM = (.5, .5, .5, .5, 1., .88, 0., 0.)
REFLECT = cv.BORDER_REFLECT_101


def clamp(x):
    return max(0., min(1., x))


def smooth(x):
    x = clamp(x)
    return x*x*(3-2*x)


def ease(u, curve):
    if curve == 'linear':
        return clamp(u)
    if curve == 'cinema':
        u = clamp(u)
        return u**3 * (10 + u*(6*u-15))
    return smooth(u)


def cross(a, b, u):
    return a + (b-a)*u


def blur(arr, radius):
    return cv.GaussianBlur(arr, (0, 0), max(.25, radius))


def mix(a, b, weight):
    return cv.blendLinear(a, b, 1.-weight, weight)


@lru_cache(maxsize=14)
def grid(w, h):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    x = (x + .5)/w - .5
    y = (y + .5)/h - .5
    return x, y


def field_dims(w, h, quality):
    cap = {'rapida': 256, 'alta': 464, 'maxima': 752}.get(quality, 464)
    r = min(1., cap/max(w, h))
    return max(8, round(w*r)), max(8, round(h*r))


def sample(src, x, y, interpolation=cv.INTER_LINEAR):
    return cv.remap(src, x, y, interpolation, borderMode=REFLECT)


def reproj(src, xy, w, h, interpolation):
    # Só o campo de movimento é interpolado. Cada pixel é lido diretamente
    # da fotografia, sem redimensionar um quadro de resolução menor.
    return sample(src, resize(xy[0], w, h), resize(xy[1], w, h), interpolation)


def camera(cam, src_w, src_h, aspect, u, zoom):
    cx = cross(cam[0], cam[1], u)*src_w
    cy = cross(cam[2], cam[3], u)*src_h
    roll = math.radians(cross(cam[6], cam[7], u))
    scale = math.exp(cross(math.log(cam[4]), math.log(cam[5]), u)) / zoom
    co, si = math.cos(roll), math.sin(roll)
    # Folga para a rotação. Reflexão apenas no pequeno excedente do fluxo.
    ch = min(src_w/(abs(co)*aspect + abs(si)), src_h/(abs(si)*aspect + abs(co))) * scale
    cw = ch*aspect
    marge_x = min(src_w, (cw*abs(co) + ch*abs(si)))*.5
    marge_y = min(src_h, (cw*abs(si) + ch*abs(co)))*.5
    cx = min(max(marge_x, cx), src_w-marge_x)
    cy = min(max(marge_y, cy), src_h-marge_y)
    return cx-.5, cy-.5, cw, ch, co, si


def orbit(x, y, center_x, center_y, radius, seconds, ellipse, idx, disk):
    # Rotação diferencial em raios elípticos. O perfil decai de modo
    # contínuo, sem recortar a região tênue em torno do objeto.
    dx, dy = (x-center_x)/radius, (y-center_y)/(radius*ellipse)
    r = cv.magnitude(dx, dy)
    if disk:
        omega = .055 / np.power(.20+r, 1.5)
        window = np.clip((r-.12)/.16, 0, 1) * np.exp(-r*r*.80)
    else:
        omega = (.052 if idx == 0 else .034) / (.18+r)
        window = np.exp(-r*r*1.65)
    # Limitar a torção em tomadas longas; o movimento reinicia em cada cena.
    theta = -omega * (26 * math.tanh(seconds/26.)) * window
    co, si = np.cos(theta), np.sin(theta)
    rx, ry = dx*co - dy*si, dy*co + dx*si
    return (rx-dx)*radius, (ry-dy)*radius*ellipse, window, dx, dy


def maps(asset, spec, centers, xx, yy, aspect, local, zoom):
    src_h, src_w = asset.rgb.shape[:2]
    kind = spec['tipo']
    intensity = spec['intensidade']
    u = clamp(local/spec['duracao'])
    e = ease(u, spec['curva'])
    if kind == 'estatica':
        intensity = e = 0.
    cx, cy, cw, ch, co, si = camera(spec['camera'], src_w, src_h, aspect, e, zoom)
    x = cx + xx*(cw*co) - yy*(ch*si)
    y = cy + xx*(cw*si) + yy*(ch*co)
    if not intensity:
        return [(x, y)], None, None
    z = sample(asset.depth, x, y).astype(np.float32)/255
    w = min(cw, ch)
    time = local * intensity
    phase = u * math.pi
    profile = {'retrato': (.010, .008), 'paisagem': (.031, .018),
               'telescopio': (.022, .025), 'livre': (.018, .013)}
    amplitude, lens = profile.get(kind, (.018, .013))
    amount = (amplitude if asset.masks else .009)*intensity
    offset_x = math.sin(phase) * w * amount
    offset_y = math.sin(phase*2) * w * amount * .45
    if kind == 'paisagem':
        offset_x = (e-.5) * w*amount*1.6
        offset_y = math.sin(phase)*w*amount*.32
    elif kind == 'livre':
        offset_y = (e-.5) * w*amount
    elif kind == 'retrato':
        offset_y *= .35
    if asset.masks:
        # A câmera vê o fundo reconstruído deslizar na direção oposta
        # à dos objetos recortados. A máscara se move junto com o objeto.
        if kind == 'paisagem':
            # O horizonte se move menos que o primeiro plano.
            layers = [(x + (.3-z*.55)*offset_x, y + (.4-z*.6)*offset_y)]
        else:
            layers = [(x + offset_x*.65, y + offset_y*.75)]
        objects = spec.get('objetos') or []
        for i, _ in enumerate(asset.masks):
            obj = objects[i] if i < len(objects) else {}
            multiplier = float(obj.get('velocidade', 1.+i*.22))
            dx = float(obj.get('dx', 0.)) * e*w
            dy = float(obj.get('dy', 0.)) * e*w
            push = 1 + lens*e*intensity*multiplier
            layers.append((cx + (x-cx)/push - offset_x*multiplier - dx,
                           cy + (y-cy)/push - offset_y*multiplier - dy))
        if kind in ('retrato', 'paisagem', 'telescopio', 'livre'):
            haze = .045*(1-z)**2*(.5+.5*np.sin(xx*5+time*.52)) if kind == 'paisagem' else None
            return layers, z, haze
        x, y = layers[0]
    else:
        x = x - (z-.45)*offset_x
        y = y - (z-.45)*offset_y
        layers = [(x, y)]
    light = None
    if kind in ('disco', 'galaxia'):
        disk = kind == 'disco'
        ox, oy = x.copy(), y.copy()
        for j, (nx, ny) in enumerate(centers[:1 if disk else 8]):
            # Centros em coordenadas da imagem, inclusive quando ela se move.
            radius = min(src_w, src_h) * (.47 if disk else (.42 if not j else .23))
            dx, dy, weight, ax, ay = orbit(x, y, nx*src_w, ny*src_h, radius,
                                          time, .53 if disk else .78, j, disk)
            if disk:
                # Reduzir a deformação do horizonte do buraco negro.
                lum = cv.cvtColor(sample(asset.rgb, x, y), cv.COLOR_RGB2GRAY)
                glow = blur(lum, max(1., min(xx.shape)*.025)).astype(np.float32)/255
                gain = np.minimum(1., glow*1.35+.10)
                ox += dx*gain
                oy += dy*gain - w*.004*math.sin(time*1.9)*np.exp(-ax*ax*18)
                light = (.072*np.sin(np.arctan2(ay, ax)*2.-1.15*time)*weight*gain)
            else:
                ox += dx
                oy += dy
        layers[0] = (ox, oy)
    elif kind == 'estrela':
        ax, ay = x/src_w, y/src_h
        lum = cv.cvtColor(sample(asset.rgb, x, y), cv.COLOR_RGB2GRAY)
        hot = np.clip(blur(lum, 1.3).astype(np.float32)/185-.14, 0, 1)
        # Campo de velocidade de divergência nula: derivadas cruzadas
        # de funções periódicas em três frequências.
        vx = np.zeros_like(x)
        vy = np.zeros_like(x)
        for k, rate, scale in ((6, .42, 1.), (11, -.55, .48), (23, .97, .22)):
            a = ax*(TAU*k) + time*rate
            b = ay*(TAU*k*.67) + time*rate*.73
            vx += np.sin(a)*np.cos(b)*scale
            vy -= np.cos(a)*np.sin(b)*scale
        layers[0] = (x + hot*vx*w*.012, y + hot*vy*w*.014)
        light = hot * (.064*np.sin(vx*2+time*1.35) + .05*np.sin(vy*5+time))
    elif kind == 'agua':
        plane = np.clip((y/src_h-.21)*2.4, 0, 1)
        ripples = np.sin(y/src_h*160 + time*2.3 + np.sin(x/src_w*31 + time*.43))
        waves = np.sin(y/src_h*37 - time*.77 + x/src_w*6)
        layers[0] = (x + plane*w*(.0045*ripples+.011*waves),
                     y + plane*w*(.003*ripples-.006*waves))
        light = plane * np.maximum(ripples, 0)**8 * .075
    elif kind == 'nuvens':
        sky = np.clip((.79-y/src_h)*2.8, 0, 1)
        wind = .065*math.tanh(time*.15) + .011*np.sin(time*.56 + y/src_h*15)
        layers[0] = (x - sky*w*wind, y + sky*w*.012*np.sin(time*.35 + x/src_w*19))
    return layers, z, light


class Fields:
    """Reutiliza vetores do quadro anterior, inclusive entre workers."""
    def __init__(self, size):
        self.cache = OrderedDict()
        self.lock = Lock()
        self.size = size

    def get(self, asset, spec, centers, xx, yy, aspect, local, zoom):
        key = id(spec), round(local, 7), round(float(zoom), 8)
        with self.lock:
            make = key not in self.cache
            if make:
                record = self.cache[key] = Future()
                while len(self.cache) > self.size:
                    self.cache.popitem(last=False)
            else:
                record = self.cache[key]
                self.cache.move_to_end(key)
        if make:
            try:
                record.set_result(maps(asset, spec, centers, xx, yy, aspect, local, zoom))
            except BaseException as err:
                record.set_exception(err)
                raise
        return record.result()


def sample_layer(pic, xy, before, w, h, quality):
    interp = cv.INTER_CUBIC if quality == 'maxima' else cv.INTER_LINEAR
    f = reproj(pic, xy, w, h, interp)
    if not before:
        return f
    dx, dy = (xy[0]-before[0])*.55, (xy[1]-before[1])*.55
    # Integração do obturador na direção real do deslocamento.
    # Deslocamento medido em coordenadas da fonte e em fração de quadro.
    speed = cv.magnitude(dx, dy)
    if cv.mean(speed)[0] < .115 and np.count_nonzero(speed > .48) < speed.size*.025:
        return f
    amount = np.clip((speed-.10)*.38, 0, .58)
    samples = 3 if quality == 'maxima' else 1
    trail = None
    for i in range(1, samples+1):
        y = reproj(pic, (xy[0]-dx*(i/samples), xy[1]-dy*(i/samples)), w, h, cv.INTER_LINEAR)
        trail = y if trail is None else cv.addWeighted(trail, (i-1)/i, y, 1/i, 0)
    return mix(f, trail, resize(amount, w, h))


def take(asset, spec, centers, local, zoom, w, h, fps, quality, light, fields=None, prior_zoom=None):
    xx, yy = grid(*field_dims(w, h, quality))
    get = fields.get if fields else maps
    layers, z, shine = get(asset, spec, centers, xx, yy, w/h, local, zoom)
    previous = [None]*len(layers)
    if quality != 'rapida' and local > 0 and spec.get('obturador', True):
        previous = get(asset, spec, centers, xx, yy, w/h, max(0, local-1/fps), prior_zoom or zoom)[0]
    cutout = len(layers) > 1
    source = asset.background if cutout else asset.rgb
    f = sample_layer(source, layers[0], previous[0], w, h, quality)
    if cutout:
        for i, alpha in enumerate(asset.masks, 1):
            near = sample_layer(asset.rgb, layers[i], previous[i], w, h, quality)
            mask = reproj(alpha, layers[i], w, h, cv.INTER_LINEAR).astype(np.float32)/255
            f = mix(f, near, mask)
            if i == 1:
                z = resize(mask, xx.shape[1], xx.shape[0])*.53 + z*.47
    u = clamp(local / spec['duracao'])
    if z is not None and (spec.get('foco') or spec['tipo'] in ('retrato', 'telescopio')):
        values = spec.get('foco') or ((.69, .80) if spec['tipo'] == 'retrato' else (.34, .78))
        focus = cross(float(values[0]), float(values[1]), smooth(u))
        intensity = np.clip((np.abs(z-focus)-.09)*1.75, 0, .74)
        if spec['tipo'] == 'retrato':
            # A pessoa permanece em foco mesmo durante o deslocamento.
            intensity *= np.clip(1.25-z*1.45, 0., 1.)
        elif spec['tipo'] not in ('telescopio', 'livre'):
            intensity *= .46
        sw, sh = max(8, w//3), max(8, h//3)
        softened = blur(resize(f, sw, sh, cv.INTER_AREA), .9*min(w,h)/550)
        f = mix(f, resize(softened, w, h), resize(intensity, w, h))
    if light and shine is not None:
        gain = resize(byte(128 + 128*shine), w, h)
        f = cv.multiply(f, cv.cvtColor(gain, cv.COLOR_GRAY2RGB), scale=1/128)
    if spec.get('anel') and .37 < u < .97:
        k = (u-.37)/.60
        dist = np.hypot(xx*w/min(w,h), yy*h/min(w,h))
        ring = np.exp(-np.square((dist-.08-k*.65)/.017))*math.sin(k*math.pi)
        glow = byte(ring[...,None]*np.float32([102, 67, 29]))
        f = cv.add(f, resize(glow, w, h))
    return f


@lru_cache(maxsize=2)
def star_points(count):
    rng = np.random.default_rng(141)
    return rng.uniform(0, TAU, count), rng.uniform(.0, 1., count), rng.uniform(.25, 1., count)


@lru_cache(maxsize=1)
def dust_seeds():
    return np.random.default_rng(47).random((32, 4))


def stars(pic, t, boost):
    h, w = pic.shape[:2]
    count = 660
    angle, phase, power = star_points(count)
    q = np.mod(phase+t*.052, 1.)
    radius = np.exp(2.65*q) * (.082*max(w,h))*(1+boost*.29)
    sin, cos = np.sin(angle), np.cos(angle)
    x, y = w*.50 + cos*radius, h*.47 + sin*radius
    vis = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    brightness = (q**1.55)*power * (135 + boost*98)
    streak = radius*(.007+boost*.051)
    # Evitar acúmulo de pontos fora do quadro nas margens da imagem.
    over = np.zeros_like(pic)
    for r in range(6):
        xi = (x[vis] - (streak*cos)[vis]*r/5).astype(int)
        yi = (y[vis] - (streak*sin)[vis]*r/5).astype(int)
        v = byte(brightness[vis] * (1.-r*.13))
        np.maximum.at(over, (yi, xi), np.stack([v, byte(v*.94), byte(v*.81)], axis=-1))
    if min(w,h) > 720:
        over = cv.dilate(over, np.ones((2, 2), np.uint8))
    # Partículas fora do plano de foco. As posições são funções contínuas do
    # tempo para que saltos de prévia e quadros paralelos coincidam.
    sw, sh = max(12, w//7), max(12, h//7)
    dust = np.zeros((sh, sw, 3), np.uint8)
    for ax, ay, r, v in dust_seeds():
        x = round(sw*(ax + .038*math.sin(t*.44+v*TAU)))
        y = round(sh*((ay+t*.029*(v+.32))%1.16-.08))
        radius = max(1, round((.008+r*.029)*sw))
        cv.circle(dust, (x, y), radius, (13., 10., 6.), -1)
    over = cv.add(over, resize(blur(dust, .018*sw), w, h))
    return cv.add(pic, over)


def finish(f, t, style, travel, warm):
    h, w = f.shape[:2]
    sw, sh = max(8, w//6), max(8, h//6)
    x, y = grid(sw, sh)
    if style.get('estrelas'):
        f = stars(f, t, travel)
    if style.get('luz', True) or warm:
        small = resize(f, sw, sh, cv.INTER_AREA).astype(np.float32)/255
        bright = np.maximum(small-.54, 0.)**1.35
        bloom = blur(bright, sw*.013)*.31 + blur(bright, sh*.036)*.23
        # Dispersão ao longo de doze amostras entre o pixel e a fonte de luz.
        lamp_x = .62 + .20*math.sin(t*.22)
        lamp_y = .22 + .14*math.cos(t*.18)
        ray = np.zeros_like(small)
        if style.get('luz', True):
            scatter = blur(bright, 1.3)
            for i in range(12):
                d = (i+1)*.047
                mat = np.float32([[1-d, 0, sw*lamp_x*d], [0, 1-d, sh*lamp_y*d]])
                ray += cv.warpAffine(scatter, mat, (sw,sh), flags=cv.WARP_INVERSE_MAP|cv.INTER_LINEAR,
                                     borderMode=REFLECT) * (.026*(.90**i))
        else:
            bloom.fill(0.)
        glow = (bloom + ray) * (1 + .55*travel)
        if warm:
            glow += np.exp(-((x*w/min(w,h))**2 + (y*h/min(w,h))**2)*4)[...,None] * (
                warm*np.float32([.70, .37, .14]))
        # Reduzir reflexos em áreas que já se aproximam de branco.
        f = cv.add(f, resize(byte(glow * (1.-small*.66) * 255), w, h))
    if style.get('vinheta', style.get('luz', True)) or style.get('grao'):
        amount = 1.-.31*(x*x + y*y) if style.get('vinheta', style.get('luz', True)) else np.ones_like(x)
        levels = resize(byte(240*amount), w, h)
        if style.get('grao'):
            rng = np.random.default_rng(round(t*1000)+141)
            noise = rng.integers(0, 9, (h, w), np.uint8)
            levels = cv.add(cv.subtract(levels, (4,)), noise)
        f = cv.multiply(f, cv.cvtColor(levels, cv.COLOR_GRAY2RGB), scale=1./240)
    return f
