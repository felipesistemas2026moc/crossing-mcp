"""Texture-space planet shaders, depth sorted flight and atmospheric descent on CPU."""

from functools import lru_cache
from math import cos, pi, sin

import cv2 as cv
import numpy as np
from cosmos_catalogo import GIGANTES, caminho, por_sha
from PIL import Image


def rgb(a):
    return np.clip(a, 0, 255).astype(np.uint8)


def ler_foto(path, maximo=4096):
    with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as im:
        if im.width * im.height > 48_000_000:
            raise ValueError("COSMOS_FOTO: limite de 48 megapixels.")
        im.draft("RGB", (maximo // 2, maximo // 4))
        im.thumbnail((maximo, maximo))
        return np.asarray(im.convert("RGB"))


@lru_cache(maxsize=3)
def textura(sha):
    return ler_foto(caminho(por_sha(sha)))


def brilho(img, x, y, r, color):
    if r <= 0:
        return
    a, b = max(0, int(x - r)), max(0, int(y - r))
    maxx, maxy = min(img.shape[1], int(x + r + 1)), min(img.shape[0], int(y + r + 1))
    if maxx <= a or maxy <= b:
        return
    v, u = np.ogrid[b:maxy, a:maxx]
    d = ((v - y) ** 2 + (u - x) ** 2) / (r * r)
    trecho = img[b:maxy, a:maxx]
    trecho[:] = rgb(trecho + ((np.maximum(0, 1 - d) ** 3) / (1 + 24 * d))[..., None] * np.array(color))


def ruido(rng, w, h):
    out = np.zeros((h, w), np.float32)
    for j in range(7):
        z = rng.normal(size=(4 << j, 6 << j)).astype(np.float32)
        out += cv.resize(z, (w, h), interpolation=cv.INTER_CUBIC) * (0.57**j)
    return out


def campo(w, h, rng):
    dust = ruido(rng, w, h)
    out = rgb(
        (np.maximum(0, dust + 1) ** 2)[..., None] * np.float32([0.8, 1.4, 2.9]) + np.float32([2, 4, 10])
    )
    for x, y, q in rng.random((int(w * h / 290), 3)):
        i, j = int(w * x), int(h * y)
        out[j, i] = int(36 + q**5 * 215)
        if q > 0.984:
            brilho(out, i, j, h * 0.014, (119, 167, 255))
    return out


def nave(img, x, y, r, angulo, tipo="satelite", t=0):
    # Oriented body, solar panels, radiators and exhaust in local coordinates.
    rot = np.float32([[cos(angulo), sin(angulo)], [-sin(angulo), cos(angulo)]]) * r

    def pts(p):
        return np.rint(np.float32(p) @ rot + (x, y)).astype("int32")

    def pol(p, c):
        cv.fillConvexPoly(img, pts(p), c, cv.LINE_AA)

    if tipo in ("nave", "foguete"):
        largo = 0.29 if tipo == "nave" else 0.18
        for k in [-1, 1]:
            pol(
                [(-0.9, k * 0.1), (-1, k * largo * 2.15), (-0.6, k * largo * 2.1), (0.36, k * 0.1)],
                (91, 104, 123),
            )
            pol(
                [(-0.85, 0), (-0.85, k * largo), (0.4, k * largo), (1.1, 0)],
                (235, 225, 201) if k < 0 else (85, 101, 119),
            )
        pol([(0.3, -largo), (0.5, -largo * 0.78), (0.57, 0), (0.27, 0)], (31, 54, 77))
        if tipo == "foguete":
            pol([(-0.62, -largo), (-0.46, -largo), (-0.46, largo), (-0.62, largo)], (163, 61, 20))
        for k in (-1, 1):
            a, b = pts([(-1, k * 0.11)])[0]
            pol(
                [(-0.87, k * 0.2), (-0.87, 0), (-1.85 - 0.16 * sin(t * 103), k * 0.08)],
                (252, 171, 68) if tipo == "foguete" else (94, 185, 255),
            )
            brilho(img, a, b, r * 0.9, (255, 177, 91) if tipo == "foguete" else (122, 191, 255))
    else:
        pol([(-0.32, -0.26), (0.34, -0.26), (0.34, 0.24), (-0.32, 0.24)], (206, 144, 61))
        pol([(-0.32, -0.26), (0.34, -0.26), (0.21, -0.38), (-0.46, -0.38)], (255, 228, 167))
        for k in [-1, 1]:
            for i in range(4):
                a = 0.36 + i * 0.28
                pol(
                    [(k * a, -0.2), (k * (a + 0.25), -0.2), (k * (a + 0.25), 0.19), (k * a, 0.19)],
                    (56, 110, 172),
                )
                cv.polylines(
                    img,
                    [pts([(k * a, -0.2), (k * (a + 0.25), -0.2), (k * (a + 0.25), 0.19), (k * a, 0.19)])],
                    True,
                    (157, 199, 232),
                    1,
                    cv.LINE_AA,
                )
        cv.ellipse(
            img,
            tuple(pts([(0.12, 0.26)])[0]),
            (max(1, int(r * 0.31)), max(1, int(r * 0.13))),
            angulo * 180 / pi,
            0,
            360,
            (231, 228, 214),
            -1,
            cv.LINE_AA,
        )


def preparar(p, w, h):
    rng = np.random.default_rng(p["semente"])
    motor = p["motor"]
    mundo = p["mundo"]
    maps = {a["tema"]: textura(a["sha"]) for a in p["mapas"]}
    dia = next(iter(maps.values()))
    fundo = campo(w, h, rng)
    m = min(w, h)
    if motor == "descida":
        return descida(p, w, h, dia, fundo, rng)
    if motor == "olhar":
        lon = np.linspace(-pi, pi, w, dtype=np.float32)
        night, day = [cv.resize(tex, (w, h), interpolation=cv.INTER_AREA) for tex in (maps["noite"], dia)]

        def mapa(t):
            k = np.clip(0.5 + 3 * np.cos(lon + t * 4), 0, 1)[None, :, None]
            return rgb(k * day + (1 - k) * night)

        return mapa
    sat = mundo == "saturno"
    orb = motor in ("satelite", "nave_orbital", "gps")
    r = int(min(0.35 * m, w * 0.218) if sat else (0.29 if orb or motor == "fratura" else 0.405) * m)
    y, x = np.mgrid[-r:r, -r:r].astype("f") / r
    d = x * x + y * y
    z = np.sqrt(np.maximum(0, 1 - d))
    lam = np.arctan2(x, z) / (2 * pi) + 0.5
    phi = np.arcsin(y * 0.99) / pi + 0.5
    shade = np.clip(z * 0.54 - x * 0.71 - y * 0.43, 0, 1)
    luz = (0.045 + 0.99 * np.sqrt(shade))[..., None]
    glow = ((1 - z) ** 3 * (0.25 + shade))[..., None] * np.float32(
        [54, 114, 177] if mundo == "terra" else [99, 92, 83]
    )
    py, px = h // 2 - r, w // 2 - r

    def amostra(tex, t, dy=0):
        return cv.remap(
            tex,
            (lam + t) * tex.shape[1],
            np.clip(phi + dy, 0.001, 0.999) * tex.shape[0],
            cv.INTER_LINEAR,
            borderMode=cv.BORDER_WRAP,
        )

    gain = p.get("intensidade", 1.0)
    if mundo in GIGANTES or mundo == "terra":
        # Jet streams in longitude and a continuous pair of velocity fields.
        faixa = np.sin(phi * 72) + 0.36 * np.sin(phi * 126)
        adv = ruido(rng, 2 * r, 2 * r) * z
        adv2 = ruido(rng, 2 * r, 2 * r) * z
    if sat:
        b, a = np.mgrid[:h, :w].astype("f")
        a = (a - w * 0.5) / r
        b = (b - h * 0.5) / r
        u, v = 0.972 * a - 0.235 * b, 0.235 * a + 0.972 * b
        rad = np.sqrt(u * u + (v / 0.28) ** 2)
        aneis = (rad > 1.22) & (rad < 2.26) & ((rad < 1.93) | (rad > 1.99)) & ((v > 0) | (a * a + b * b > 1))
        tom = np.clip(
            0.81 + 0.1 * np.sin(91 * rad) + 0.08 * np.cos(260 * rad) + 0.14 * np.sin(rad * 18), 0, 1
        )
        tom *= np.where((v < 0) & (a > 0.32) & (np.abs(b + 0.2) < 0.67), 0.24, 1)
        cor = rgb(tom[aneis, None] * np.float32([215, 193, 158]))
        angulo = np.arctan2(v[aneis] / 0.28, u[aneis])
        omega = rad[aneis] ** -1.5
        sulcos = rad[aneis] * 105
    if motor == "fratura":
        campo_ruido = ruido(rng, 2 * r, 2 * r)
        pts = rng.uniform(-1, 1, (36, 2))
        melhor = np.full_like(x, 8)
        fragmento = np.zeros(x.shape, "uint8")
        for k, (a, b) in enumerate(pts):
            dist = (x + 0.025 * campo_ruido - a) ** 2 + (y - 0.024 * campo_ruido - b) ** 2
            fragmento[dist < melhor] = k
            melhor = np.minimum(dist, melhor)
        fendas = cv.dilate(fragmento, np.ones((3, 3), np.uint8)) != fragmento
        lim = d < 1
        blocos = []
        for k, (a, b) in enumerate(pts):
            j, i = np.nonzero((fragmento == k) & lim)
            if len(i):
                blocos.append((j, i, a * r * 1.3, b * r * 1.2, rng.uniform(0.1, 0.55)))
    meteoros = rng.random((64, 3))

    def quadro(t):
        img = fundo.copy()
        fases = []
        if orb:
            for j in range(5 if motor == "gps" else 1):
                ang = pi * (0.08 + t * 0.86) + j * 1.257
                x0, y0 = cos(ang) * m * 0.439, sin(ang) * m * 0.154
                a = 1.14 * j - 0.34
                xy = int(w * 0.5 + x0 * cos(a) - y0 * sin(a)), int(h * 0.5 + y0 * cos(a) + x0 * sin(a))
                fases.append((xy, sin(ang), a))
                if sin(ang) < 0:
                    nave(img, *xy, 0.024 * m, a)
        spin = t * (-0.147 if mundo in ("venus", "urano") else 0.147)
        if mundo in GIGANTES or mundo == "terra":
            ang = 2 * pi * t
            jets = gain * z * (0.009 * faixa * t + 0.0019 * (adv * sin(ang) + adv2 * cos(ang)))
            eddy = gain * 0.0027 * (adv * cos(ang) - adv2 * sin(ang))
        cor_dia = amostra(dia, spin + jets, eddy) if mundo in GIGANTES else amostra(dia, spin)
        orbita = cor_dia * luz + glow
        if mundo == "terra":
            orbita += amostra(maps["noite"], spin) * np.maximum(0, 1 - shade[..., None] * 7) * 0.74
            nuvens = amostra(maps["nuvens"], spin * 1.24 + jets, eddy)
            sombra = amostra(maps["nuvens"], spin * 1.24 + jets - 0.0025, eddy - 0.002)
            orbita *= 1 - 0.19 * sombra.astype("f") / 255
            orbita += nuvens * luz * 0.81
        if p.get("exoplaneta"):
            orbita = orbita[:, :, [2, 0, 1]]
        if motor == "fratura":
            q = max(0, (t - 0.38) / 0.62)
            orbita[fendas] += np.float32([520, 155, 38]) * max(0, min(1, (t - 0.30) * 12)) * (1 - q)
            pix = rgb(orbita)
            for j, i, a, b, freio in blocos:
                # Radial ejecta decelerate under inward gravity. Each piece
                # preserves its shape and samples a different launch velocity.
                deslocamento = q * (1 + 0.42 * freio) - 0.5 * freio * q * q
                u = i + px + round(deslocamento * a * gain)
                v = j + py + round(deslocamento * b * gain)
                ok = (u >= 0) & (u < w) & (v >= 0) & (v < h)
                img[v[ok], u[ok]] = pix[j[ok], i[ok]]
            if p["impacto"] and t < 0.4:
                r2 = int(0.38 * r)
                ball = amostra(maps[p["impacto"]], spin)
                small = cv.resize(rgb(ball * luz), (r2 * 2, r2 * 2))
                zz = cv.resize(z, (2 * r2, 2 * r2))
                x0 = int(w * 0.5 + r * 1.2 + (0.38 - t) * w)
                y0 = h // 2 - r2
                j, i = np.nonzero(zz > 0)
                ok = i + x0 - r2 < w
                img[j[ok] + y0, i[ok] + x0 - r2] = small[j[ok], i[ok]]
            brilho(
                img,
                w * 0.5,
                h * 0.5,
                r * 3,
                (1 / (1 + 110 * (t - 0.44) ** 2)) * np.float32([1100, 495, 181]) * min(1, q * 12),
            )
            return img
        mask = d < 1
        img[py : py + 2 * r, px : px + 2 * r][mask] = rgb(orbita[mask])
        if sat:
            fase = angulo - 2.7 * omega * t * gain
            densidade = 0.95 + 0.057 * np.sin(7 * fase + sulcos) + 0.046 * np.sin(21 * fase - 0.39 * sulcos)
            img[aneis] = rgb(cor * densidade[:, None])
            if not p.get("camera_fixa"):
                bank = cv.getRotationMatrix2D((w * 0.5, h * 0.5), 7 * (t - 0.5), 1.024 + 0.043 * t)
                img = cv.warpAffine(img, bank, (w, h), borderMode=cv.BORDER_REFLECT_101)
        for j, (xy, depth, a) in enumerate(fases):
            if depth < 0:
                continue
            if motor == "gps":
                alvo = (int(w * 0.5 - r * 0.42), int(h * 0.5 - r * 0.1))
                cv.line(img, xy, alvo, (47, 149, 187), 1, cv.LINE_AA)
                f = (4 * t + j * 0.15) % 1
                brilho(img, *((1 - f) * np.array(xy) + f * np.array(alvo)), 0.03 * m, (171, 240, 255))
            nave(
                img,
                *xy,
                (0.058 if motor == "gps" else 0.109) * m,
                a,
                "nave" if motor == "nave_orbital" else "satelite",
                t,
            )
        if motor == "meteoro":
            for a, b, q in meteoros:
                f = (t * 2.2 + q) % 1
                if f > 0.48:
                    continue
                u = int(w * (a + 0.19 - f * 0.7))
                v = int(h * (b - 0.26 + f * 0.78))
                cv.line(img, (u, v), (u + int(0.046 * m), v - int(0.036 * m)), (210, 181, 139), 1, cv.LINE_AA)
                brilho(img, u, v, m * 0.035, (255, 225, 174))
        return img

    return quadro


def descida(p, w, h, dia, fundo, rng):
    mundo = p["mundo"]
    gas = mundo in GIGANTES
    ny, nx = np.mgrid[:h, :w].astype("f")
    x = (nx - w / 2) / h
    y = ny / h
    fog = ruido(rng, w, h)
    field = ruido(rng, w, h)
    mist = np.float32(
        {
            "urano": [135, 196, 204],
            "netuno": [76, 117, 205],
            "saturno": [221, 195, 144],
            "jupiter": [225, 142, 89],
            "marte": [206, 143, 98],
            "venus": [230, 157, 49],
            "terra": [143, 187, 223],
        }.get(mundo, [2, 4, 8])
    )

    def frame(t):
        if gas:
            z = 1 + 0.82 * t * t
            u = (0.45 + 0.18 * (x + 0.12 * t) / z + 0.006 * fog) * dia.shape[1]
            v = (0.5 + 0.26 * (y - 0.5) / z + 0.021 * field) * dia.shape[0]
            img = cv.remap(dia, u, v, cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
        else:
            z = 0.49 * (1 - t) ** 2 + 0.013
            dist = z / np.maximum(0.003, y - 0.29 + 0.08 * t)
            u = dia.shape[1] * (0.48 + x * dist * 0.4)
            v = dia.shape[0] * (0.61 - t * 0.16 - 0.17 * dist)
            img = cv.remap(dia, u, v, cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
            k = np.maximum(0, y - 0.29 + 0.08 * t)
            mix = (1 - np.exp(-k * 28 / (1 + z * 13)))[..., None]
            sky = fundo if mundo in ("mercurio", "lua") else mist * (0.5 + y[..., None])
            img = rgb(sky * (1 - mix) + img * mix)
        if mundo in ("mercurio", "lua"):
            return img
        for j, n in enumerate((fog, field)):
            z = 1 + (j + 1) * t * 0.62
            u = (nx - w / 2) / z + w / 2 + t * w * (0.08 + 0.09 * j)
            v = (ny - h / 2) / z + h / 2 + h * t * 0.13
            cloud = cv.remap(n, u, v, cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
            k = (np.clip((cloud + 0.34) * 0.38, 0, 0.85) * (0.92 if gas else 0.6 * (1 - t)))[..., None]
            img = rgb(img * (1 - k) + mist * k * (1 + 0.23 * cloud[..., None]))
        return img

    return frame
