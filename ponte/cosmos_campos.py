"""CPU effects in the reference frame of a still, independent of the camera.

All offsets are inverse samples of the original plate. No frame is fed back into
the next one. Only the low frequency vector and emission fields are downsampled.
"""

from math import pi

import cv2 as cv
import numpy as np
from cosmos_orbita import ruido
from cosmos_particulas import preparar as particulas
from cosmos_temporal import EFEITOS, RITMOS
from cosmos_fenomenos import campos, _tempo


def suave(x):
    a = np.clip(x, 0, 1)
    return a * a * (3 - 2 * a)


def projecao(x, y, raio, fase):
    """Projected rotation around the vertical axis, stopping at the observed limb."""
    l = np.sqrt(np.maximum(0, raio**2 - y * y))
    z = np.sqrt(np.maximum(0, l * l - x * x))
    # Rotate only the observed hemisphere. Fade displacement at the silhouette.
    theta = fase * suave(z / (raio * 0.54))
    return (np.cos(theta) - 1) * x + np.sin(theta) * z


def preparar(foto, config, w, h, rng):
    sh, sw = foto.shape[:2]
    unidade = min(sh, sw)
    nome = config["efeito"]
    cx, cy = config["centro"]
    disco = config.get("disco")
    amp = config["intensidade"]
    fator = min(1, 480 / max(w, h))
    gw, gh = max(16, round(w * fator)), max(16, round(h * fator))
    # Pixel centers must line up with the full-resolution inverse transform.
    gy, gx = np.mgrid[:gh, :gw].astype("f")
    ax = (gx + 0.5) * (w / gw) - 0.5
    ay = (gy + 0.5) * (h / gh) - 0.5
    col = np.arange(w, dtype="f")[None, :]
    lin = np.arange(h, dtype="f")[:, None]
    campo = ruido(rng, gw, gh)
    outro = ruido(rng, gw, gh)
    pintar = particulas(foto, nome, rng, disco)
    limite = cv.BORDER_REFLECT_101
    raio = disco[2] if disco else 0.31

    def quadro(t, scale, x0, y0):
        if nome in RITMOS and config.get("curva"):
            t = _tempo(t, config["curva"])
        m = scale * unidade
        ox, oy = x0 + sw * scale * cx, y0 + sh * scale * cy
        x = (ax - ox) / m
        y = (ay - oy) / m
        r2 = x * x + y * y
        r = np.sqrt(r2)
        fase = 2 * pi * t
        base = cv.remap(foto, (ax - x0) / scale, (ay - y0) / scale, cv.INTER_LINEAR, borderMode=limite)
        red, green, blue = cv.split(base.astype("f") / 255)
        luma = 0.299 * red + 0.587 * green + 0.114 * blue
        vapor = suave((luma - 0.04) * 4)
        # Noise travels in texture space, independently of camera translation.
        X = (x + 0.5) * gw
        Y = (y + 0.5) * gh
        a = cv.remap(campo, X - 44 * t, Y + 23 * t, cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
        b = cv.remap(outro, X + 26 * t, Y - 51 * t, cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
        bordo = suave((raio - r) / (0.06 * raio)) if disco else vapor
        dx = dy = 0.0
        emissao = None
        cor = (255, 214, 155)
        if nome in EFEITOS or nome == "quilonova":
            dx, dy, emissao, cor = campos(config, x, y, t, a, b, vapor, amp, raio)
        elif nome == "rotacao":
            dx = projecao(x, y, raio, (t - 0.5) * 0.58 * min(amp, 1.45))
        elif nome in ("correntes", "vortice"):
            vort = nome == "vortice"
            # Broad alternating jets plus a locally rotating anticyclone.
            fluxo = (
                0.045 + 0.027 * np.sin(y * 49) + 0.022 * np.sin(y * 97)
                if vort
                else 0.038 + 0.012 * np.sin(21 * y)
            )
            nuvem = bordo if vort else bordo * suave((luma - 0.12) * 3)
            if not disco:
                nuvem = cv.GaussianBlur(nuvem, (0, 0), 2.5)
            u, v = x - 0.092, y - 0.064
            alpha = np.exp(-120 * (u * u + 2.4 * v * v)) * (2.7 if vort else 1.36) * (t - 0.5)
            dx = nuvem * (fluxo * (t - 0.5) + u * (np.cos(alpha) - 1) - v * np.sin(alpha) + 0.0032 * a) * amp
            dy = nuvem * (v * (np.cos(alpha) - 1) + u * np.sin(alpha) + 0.0032 * b) * amp
            if disco:
                dx += projecao(x, y, raio, 0.27 * (t - 0.5))
            emissao = nuvem * (0.025 * a + 0.019 * b)
            cor = (179, 212, 255)
        elif nome == "horizonte":
            # Edge light follows the horizon instead of moving the planet or city grid.
            haze = cv.GaussianBlur(suave((blue - red + 0.06) * 5) * suave(luma * 6), (0, 0), 2)
            pulso = 0.5 + 0.5 * np.sin(9 * x - 1.35 * fase + a * 0.27)
            emissao = haze * (0.026 + 0.115 * pulso)
            cor = (90, 172, 255)
        elif nome == "aneis":
            textura = cv.GaussianBlur(luma, (0, 0), 1.8)
            anel = suave(textura * 6) * suave((0.98 - textura) * 4)
            emissao = anel * (
                0.065 * np.sin(16 * x + 4 * y + fase * 1.7)
                + 0.042 * np.sin(33 * x - 8 * y + fase * 3 + a * 0.45)
            )
            cor = (229, 208, 168)
        elif nome == "cinzas":
            pluma = suave((luma - 0.1) * 3) * np.exp(
                -(((x + 0.26 * y) / 0.18) ** 2) - ((y + 0.11) / 0.26) ** 2
            )
            dx = pluma * (0.006 * a - 0.024 * t) * amp
            dy = pluma * (0.009 * b + 0.055 * t) * amp
            emissao = pluma * (0.069 * a + 0.033 * b)
            cor = (195, 179, 164)
        elif nome == "aurora":
            sel = np.maximum(green - np.maximum(red * 0.95, blue * 0.8), np.minimum(red, blue) - green)
            mascara = cv.GaussianBlur(suave(sel * 9), (0, 0), 1.5)
            cortina = np.sin(x * 26 - fase + 1.5 * a)
            dx = 0.004 * amp * mascara * cortina
            dy = 0.0085 * amp * mascara * np.sin(12 * x + fase + 0.6 * b)
            emissao = mascara * (0.145 * cortina + 0.1 * np.sin(71 * x + fase * 1.73 + 2 * b))
            cor = (66, 255, 168)
        elif nome == "plasma":
            # Granules convect inside the disk. Ribbons rise at the limb.
            nu = suave(luma * 5) * bordo
            celulas = np.sin(253 * x + 4 * a + fase * 2) * np.cos(211 * y + 4 * b - fase)
            dx = 0.004 * nu * (a + 0.28 * celulas) * amp
            dy = 0.004 * nu * (b - 0.38 * celulas) * amp
            if disco:
                dx += projecao(x, y, raio, 0.22 * (t - 0.5))
            emissao = nu * (0.056 * a + 0.046 * celulas + 0.04 * np.sin(y * 35 + fase + b))
            if disco:
                fil = np.sin(np.arctan2(y, x) * 18 + fase + a)
                emissao += (
                    0.42
                    * np.exp(-(((r - raio * (1 + 0.045 * fil + 0.014 * b)) / (0.012 * raio)) ** 2))
                    * suave(a + 0.35)
                )
            cor = (255, 142, 57)
        elif nome in ("espiral", "acrecao"):
            eixo = 0.32 if nome == "acrecao" else 0.8
            dist = np.sqrt(x * x + (y / eixo) ** 2)
            mask = suave((0.57 - dist) / 0.31) * vapor
            # Attenuated Kepler-like shear in the projected disk.
            rot = (
                mask * amp * (t - 0.5) * (0.51 if nome == "acrecao" else 0.18) / (0.55 + (dist / 0.19) ** 1.5)
            )
            dx = x * (np.cos(rot) - 1) - y / eixo * np.sin(rot)
            dy = y * (np.cos(rot) - 1) + x * eixo * np.sin(rot)
            emissao = mask * 0.11 * np.sin(np.arctan2(y / eixo, x) * 5 + 29 * dist - 2 * fase + b * 0.32)
            if nome == "acrecao":
                emissao += 0.37 * np.exp(-(((dist - 0.18 - 0.018 * a) / 0.041) ** 2)) * suave(1 - x * 3)
        elif nome == "nebulosa":
            stars = suave((luma - cv.blur(luma, (5, 5))) * 4)
            gas = vapor * (1 - stars) * suave((1 - luma) * 2)
            dx = amp * gas * (0.006 * a + 0.014 * (t - 0.5))
            dy = amp * gas * (0.005 * b - 0.009 * (t - 0.5))
            emissao = gas * (0.051 * a + 0.031 * b)
            cor = (152, 174, 241)
        elif nome == "choque":
            age = max(0, (t - 0.16) / 0.84)
            phase = 0.022 + 0.72 * age**0.75
            front = r - phase * (1 + 0.046 * a + 0.021 * b)
            shell = np.exp(-((front / (0.016 + 0.03 * age)) ** 2)) * min(1, age * 23) * (1 - age)
            strain = (0.11 * age * cv.GaussianBlur(vapor, (0, 0), 4) + 0.12 * shell) * amp
            dx = -x * strain
            dy = -y * strain
            flash = np.exp(-(((t - 0.17) / 0.056) ** 2) - r2 / 0.027)
            emissao = 0.68 * flash + shell * (0.38 + 0.095 * b)
        elif nome == "lente":
            # A moving lens center bends only background rays near the mass.
            u = x + 0.32 * (0.5 - t)
            v = y + 0.043 * np.sin(fase)
            deflexao = 0.0038 * amp * suave((0.55 - r) / 0.29) / (0.0038 + u * u + v * v)
            dx = -u * deflexao
            dy = -v * deflexao
            emissao = 0.095 * np.exp(-(((np.sqrt(u * u + v * v) - 0.081) / 0.009) ** 2))
            cor = (160, 192, 255)
        elif nome == "mares":
            # Area-preserving tidal stretch along the line of centers.
            phi = 0.9 * (t - 0.5)
            u = x * np.cos(phi) - y * np.sin(phi)
            v = y * np.cos(phi) + x * np.sin(phi)
            k = 1 + amp * 0.215 * suave(t) * suave((0.53 - r) / 0.26)
            dx = u * (1 / k - 1) * np.cos(phi) + v * (k - 1) * np.sin(phi)
            dy = -u * (1 / k - 1) * np.sin(phi) + v * (k - 1) * np.cos(phi)
        elif nome in ("lava", "exaustao"):
            calor = cv.GaussianBlur(suave((red - 0.42) * 5) * suave((red - blue) * 4), (0, 0), 2)
            calor *= np.exp(-r2 / 0.043)
            dx = 0.0042 * amp * calor * (a + np.sin(y * 170 + fase * 4))
            dy = 0.005 * amp * calor * b
            emissao = calor * (0.22 + 0.17 * np.sin(55 * y + fase * 3 + a * 2) + 0.095 * b)
            cor = (255, 124, 40)
        elif nome == "reflexo":
            faixa = np.exp(-(((x + 0.32 * y - 0.92 * (t - 0.5)) / 0.069) ** 2))
            metal = suave((luma - 0.26) * 3) * suave((1.05 - luma) * 3)
            emissao = faixa * metal * 0.24
            cor = (176, 209, 255)
        elif nome == "ondas":
            onda = np.sin(87 * y + 4 * a + fase * 2) + 0.62 * np.sin(146 * y + 1.8 * b - fase)
            agua = suave((blue - red + 0.08) * 4) * vapor
            dx = 0.0019 * amp * agua * b
            dy = 0.0038 * amp * agua * onda
            emissao = 0.13 * agua * suave(onda - 0.56)
            cor = (148, 196, 255)
        elif nome == "cauda":
            nevoa = np.exp(-(((y + 0.18 * x) / 0.095) ** 2)) * suave(-x * 8)
            dy = 0.007 * amp * nevoa * b
            emissao = nevoa * (0.12 + 0.034 * a)
            cor = (119, 160, 235)
        if np.isscalar(dx) and np.isscalar(dy):
            img = cv.warpAffine(
                foto,
                np.float32([[scale, 0, x0], [0, scale, y0]]),
                (w, h),
                flags=cv.INTER_LINEAR,
                borderMode=limite,
            )
        else:
            # Upsample only flows, adding the exact affine pixel grid separately.
            mx = (col - x0) / scale
            my = (lin - y0) / scale
            if not np.isscalar(dx):
                mx = mx + cv.resize(dx * unidade, (w, h))
            if not np.isscalar(dy):
                my = my + cv.resize(dy * unidade, (w, h))
            img = cv.remap(
                foto,
                np.broadcast_to(mx, (h, w)).astype("f", copy=False),
                np.broadcast_to(my, (h, w)).astype("f", copy=False),
                cv.INTER_LINEAR,
                borderMode=limite,
            )
        if nome in ("quilonova", "binarias"):
            img = cv.convertScaleAbs(img, alpha=.37)
        if emissao is not None:
            luz = cv.resize(emissao, (w, h))
            for i, valor in enumerate(cor):
                img[:, :, i] = cv.add(img[:, :, i], luz * (valor * amp), dtype=cv.CV_8U)
        if pintar:
            img = pintar(img, t, scale, x0, y0, ox, oy, m, amp)
        return img

    return quadro
