"""Seeded, continuous trajectories. Rasterize additive light in RGB, not opaque stamps."""

from math import cos, pi, sin, sqrt

import cv2 as cv
import numpy as np

from cosmos_orbita import brilho


def preparar(foto, nome, rng, disco):
    dados = rng.random((184, 5)).tolist()
    estrelas = []
    if nome in ("cintilacao", "nebulosa", "espiral"):
        h, w = foto.shape[:2]
        k = min(1, 950 / max(h, w))
        lum = cv.cvtColor(cv.resize(foto, None, fx=k, fy=k, interpolation=cv.INTER_AREA), cv.COLOR_RGB2GRAY)
        picos = (lum == cv.dilate(lum, np.ones((5, 5), np.uint8))) & (lum > 70)
        y, x = np.where(picos & (lum.astype("f") - cv.blur(lum, (9, 9)) > 16))
        if len(x):
            idx = rng.choice(len(x), min(110, len(x)), replace=False)
            estrelas = list(zip((x[idx] / k).tolist(), (y[idx] / k).tolist(), dados))
    ativos = (
        "orbita",
        "choque",
        "cauda",
        "poeira",
        "meteoros",
        "lava",
        "exaustao",
        "campo",
        "fluxo",
        "acrecao",
        "plasma",
        "nebulosa",
        "cintilacao",
        "espiral",
    )
    if nome not in ativos:
        return None

    def pintar(img, t, scale, x0, y0, cx, cy, m, gain):
        h, w = img.shape[:2]
        size = min(h, w)
        layer = np.zeros_like(img)
        for sx, sy, (a, b, c, _, _) in estrelas:
            v = (0.5 + 0.5 * sin(6.28 * (a + t * (0.85 + 2 * b)))) ** 3
            fx = sx * scale + x0
            fy = sy * scale + y0
            if v > 0.12 and -12 < fx < w + 12 and -12 < fy < h + 12:
                brilho(
                    layer, fx, fy, max(2, size * (0.004 + 0.012 * c)), np.array([135, 176, 230]) * v * gain
                )
        if nome in ("cintilacao", "espiral"):
            return cv.add(img, layer)
        for a, b, c, d, e in dados[:58] if nome == "meteoros" else dados:
            # u is age, q is depth. Periodic births stay invisible at wraparound.
            u = (c + t * (0.7 + 1.1 * b)) % 1
            q = 0.3 + 0.7 * e
            v = 4 * u * (1 - u) * q
            ang = 2 * pi * a
            color = (255, 190, 110)
            trail = 0.0
            if nome == "orbita":
                rad = (disco[2] if disco else 0.2) * m
                k = 1.2 + 0.98 * b
                theta = ang + 5 * t / k**1.5
                dx = cos(theta) * k
                dz = sin(theta) * k
                dy = dz * 0.3 + (d - 0.5) * 0.11
                if dz < 0 and dx * dx + dy * dy < 1:
                    continue
                x = cx + rad * (dx * 0.97 + dy * 0.24)
                y = cy + rad * (dy * 0.97 - dx * 0.24)
                v = (0.36 + 0.26 * dz) * q
                color = (202, 206, 230)
            elif nome == "choque":
                u = (t - 0.15 - 0.15 * d) / 0.74
                if not 0 < u < 1:
                    continue
                dist = (0.018 + (0.24 + 0.78 * b) * (1 - (1 - u) ** 1.67)) * m
                x = cx + dist * cos(ang)
                y = cy + dist * sin(ang)
                v = min(1, u * 20) * (1 - u) * q
                trail = 0.028 * (1 - u) * q
            elif nome == "meteoros":
                u = (c + t * (1.2 + 1.6 * b)) % 1
                if u > 0.225:
                    continue
                u /= 0.225
                v = sin(pi * u) * q
                ang = 2.27 + 0.14 * (d - 0.5)
                x = w * (a + 0.2) + m * 0.43 * u * cos(ang)
                y = h * (b - 0.2) + m * 0.43 * u * sin(ang)
                color = (180, 218, 255)
                trail = 0.13 * q
            elif nome == "cauda":
                x = cx - u * m * (0.26 + 0.45 * q)
                y = cy + m * u * (0.2 * (d - 0.5) + 0.22 * u) + m * 0.012 * sin(ang + t * 7)
                color = (119, 184, 255)
                ang = 2.8
                trail = 0.018 * q
            elif nome == "poeira":
                # Ballistic flight starts and ends at the same local surface height.
                x = x0 + scale * foto.shape[1] * a + m * (0.05 + 0.16 * e) * u
                y = y0 + scale * foto.shape[0] * (0.76 + 0.18 * d) - m * (0.05 + 0.6 * b) * u * (1 - u)
                color = (215, 168, 123)
                v *= 0.63
            elif nome in ("lava", "exaustao"):
                sinal = -1 if nome == "lava" else 1
                x = cx + m * ((a - 0.5) * (0.04 + 0.16 * u) + 0.045 * u * u)
                y = cy + sinal * m * u * (0.05 + 0.26 * e) * (1 - 0.43 * u)
                color = (255, 114, 31)
                ang = sinal * pi / 2
                trail = 0.01
            elif nome == "campo":
                theta = ang + t * 6
                j = int(b * 3)
                dx, dy = cos(theta) * (0.28 + 0.04 * d), sin(theta) * 0.095
                x = cx + m * (dx * cos(j * 1.05) - dy * sin(j * 1.05))
                y = cy + m * (dx * sin(j * 1.05) + dy * cos(j * 1.05))
                color = [(80, 145, 255), (255, 139, 68), (144, 108, 235)][j]
                v *= 0.68
            elif nome == "fluxo":
                dist = m * (0.02 + 0.95 * u**2)
                x = cx + dist * cos(ang)
                y = cy + dist * sin(ang)
                trail = 0.14 * u * q
                color = (153, 189, 255)
            elif nome == "acrecao":
                k = 0.055 + 0.34 * (1 - u) ** 1.3
                ang += t * 2 + 2 * u / max(0.24, sqrt(k))
                x = cx + m * k * cos(ang)
                y = cy + m * k * 0.28 * sin(ang)
                if sin(ang) < 0 and (x - cx) ** 2 + (y - cy) ** 2 < (0.09 * m) ** 2:
                    continue
                color = (255, 138, 67)
            elif nome == "plasma":
                rad = (disco[2] if disco else 0.22) * m
                theta = ang + 0.12 * u
                dist = rad * (0.985 + 0.33 * b * u * (1 - u)) if disco else rad * (0.3 + 1.25 * d)
                x = cx + dist * cos(theta)
                y = cy + dist * sin(theta) - m * 0.04 * u * (1 - u)
                color = (255, 126, 41)
                v *= 0.73
            else:
                x = w * a + size * (0.07 * q * t + 0.016 * sin(ang + 5 * t))
                y = h * b + size * (0.036 * q * t + 0.008 * cos(ang + 4 * t))
                v *= 0.36
                color = (166, 156, 215)
            radius = max(1, round(size * 0.00175 * q))
            if nome == "poeira":
                v *= 0.52
            if not -w < x < 2 * w or not -h < y < 2 * h:
                continue
            base = tuple(int(min(255, n * v * gain)) for n in color)
            end = (round(x), round(y))
            if trail:
                start = (round(x - m * trail * cos(ang)), round(y - m * trail * sin(ang)))
                cv.line(layer, start, end, base, 1, cv.LINE_AA)
            cv.circle(layer, end, radius, base, -1, cv.LINE_AA)
        halo = cv.GaussianBlur(layer, (0, 0), max(0.85, size * 0.003))
        return cv.add(img, cv.addWeighted(layer, 0.93, halo, 1.35, 0))

    return pintar
