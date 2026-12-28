"""Conceptual animations. Coordinates, travel times and frequencies are not measurements."""

from math import cos, pi, sin

import cv2 as cv
import numpy as np
from cosmos_orbita import brilho, campo, nave, rgb, ruido

DOURADO = (255, 186, 111)
AZUL = (81, 192, 255)


def preparar(p, w, h):
    motor = p["motor"]
    rng = np.random.default_rng(p["semente"])
    fundo = campo(w, h, rng)
    m = min(w, h)
    cx, cy = w // 2, h // 2
    zeta = rng.random((250, 4))
    a = np.linspace(0, 2 * pi, 221)

    def pos(x, y):
        return (int(cx + x * m), int(cy + y * m))

    def ponto(im, x, y, r, c):
        brilho(im, *pos(x, y), m * r, c)

    def linha(im, x, y, c, g=1):
        cv.polylines(im, [np.column_stack((cx + x * m, cy + y * m)).astype("i")], False, c, g, cv.LINE_AA)

    def orbe(im, x, y, r, c):
        b = pos(x, y)
        cv.circle(im, b, max(1, int(m * r)), c, -1, cv.LINE_AA)
        ponto(im, x - r * 0.36, y - r * 0.36, r * 1.4, (126, 135, 155))

    def faiscas(im, x, y, t):
        if t <= 0:
            return
        for q, b, v, j in zeta:
            r = t**0.64 * (0.1 + 0.6 * b)
            u = x + r * cos(q * 2 * pi)
            z = y + r * sin(q * 2 * pi)
            cv.line(
                im,
                pos(u, z),
                pos(u + r * 0.05 * cos(q * 2 * pi), z + r * 0.05 * sin(q * 2 * pi)),
                (int(255 * (1 - t)), int((120 + 120 * v) * (1 - t)), int(140 * v * (1 - t))),
                1,
                cv.LINE_AA,
            )
        ponto(im, x, y, 0.14 + t * 0.7, np.float32([850, 450, 180]) * (1 - t) ** 2)

    if motor in ("galaxia", "materia_escura", "fusao_galactica", "universo", "nebulosa"):
        n = int(min(140000, max(12000, w * h * 0.11)))
        r = rng.gamma(2.25, 0.093, n)
        ang = r * 11 + rng.normal(0, 0.33, n) + rng.integers(0, 3, n) * (2 * pi / 3)
        z = rng.normal(0, 0.015, n)
        cor = np.stack((np.exp(-r * 6) * 220 + 49, 90 + 60 * np.exp(-r * 7), 82 + r * 284), axis=1)
        cor = rgb(cor * rng.uniform(0.15, 1.85, (n, 1)))
        raio, azimute = r, ang

        def espiral(img, t, x, scale, s):
            theta = ang * s + t * 0.61 / (0.48 + r)
            u = np.cos(theta) * r
            v = np.sin(theta) * r * 0.55 + z
            i = ((u * 0.95 + v * 0.31) * scale * m + cx + x * m).astype("i")
            j = ((v * 0.95 - u * 0.31) * scale * m + cy + x * 0.28 * m).astype("i")
            sel = (i >= 0) & (j >= 0) & (i < w) & (j < h)
            img[j[sel], i[sel]] = cor[sel]
            ponto(img, x, x * 0.28, 0.31 * scale, (255, 187, 118))

    if motor in ("nebulosa", "vulcao", "atomica", "universo", "materia_escura"):
        field = ruido(rng, w, h)
        yy, xx = np.mgrid[:h, :w].astype("f")
        xx = (xx - cx) / m
        yy = (yy - cy) / m

    def frame(t):
        im = fundo.copy()
        if motor in ("galaxia", "materia_escura", "fusao_galactica", "universo", "nebulosa"):
            if motor == "nebulosa":
                a1 = np.roll(field, int(t * 0.075 * w), axis=1)
                v = np.exp(-np.abs(0.62 * field + a1 * 0.28 + xx * 1.7 + yy * 0.58))
                im = rgb(
                    im
                    + v[..., None] ** 2 * np.float32([72, 113, 132])
                    + np.maximum(0, field - 0.25)[..., None] * np.float32([64, 34, 17])
                )
                for x, y, z, b in zeta[:30]:
                    ponto(
                        im,
                        (x - 0.5) * w / h,
                        y - 0.5,
                        0.083 * z + 0.011,
                        np.array(DOURADO) * (0.8 + 0.19 * sin(t * 5 + x * 20)),
                    )
            elif motor == "fusao_galactica":
                for s in (-1, 1):
                    espiral(im, t, s * (0.39 - 0.32 * t), 0.71, s)
            elif motor == "universo":
                f = 0.08 + 2.8 * t
                i = (cx + m * f * raio * np.cos(azimute)).astype("i")
                j = (cy + m * f * raio * np.sin(azimute)).astype("i")
                ok = (i >= 0) & (i < w) & (j >= 0) & (j < h)
                im[j[ok], i[ok]] = cor[ok]
                ponto(im, 0, 0, 0.3, (np.array(DOURADO) * 2) * (1 - t) ** 6)
            else:
                espiral(im, t, 0, 1.0, 1)
                if motor == "materia_escura":
                    halo = np.exp(-5 * (xx**2 + yy**2)) * (0.85 + 0.1 * field)
                    im = rgb(im + halo[..., None] * np.float32([66, 18, 139]))
                    for q, b, v, j in zeta[:60]:
                        ponto(im, v * 0.46 * cos(6.28 * q + t), v * 0.39 * sin(6.28 * q + t), 0.021, AZUL)
            return cv.addWeighted(im, 0.93, cv.GaussianBlur(im, (0, 0), m * 0.006), 0.81, 0)
        if motor == "sistema":
            for i, c in enumerate(
                [
                    (180, 165, 150),
                    (217, 169, 71),
                    AZUL,
                    (202, 93, 48),
                    (207, 166, 134),
                    DOURADO,
                    (137, 215, 216),
                    (44, 97, 172),
                ]
            ):
                r = 0.089 + 0.052 * i
                linha(im, r * np.cos(a), r * 0.59 * np.sin(a), (42, 62, 89))
                theta = 5.5 * t / (1 + i * 0.51) + i * 2.44
                x, y = r * cos(theta), r * 0.59 * sin(theta)
                if i == 5:
                    linha(im, x + 0.044 * np.cos(a), y + 0.009 * np.sin(a), DOURADO)
                orbe(im, x, y, [0.007, 0.013, 0.014, 0.011, 0.032, 0.026, 0.019, 0.018][i], c)
            ponto(im, 0, 0, 0.205, (560, 341, 140))
        elif motor in ("tempo", "tunel", "gravidade"):
            if motor == "gravidade":
                g = np.linspace(-1.4, 1.4, 180)
                for i in np.linspace(-0.85, 0.85, 40):
                    for u, v in ((g, g * 0 + i), (g * 0 + i, g)):
                        d = np.sqrt(u * u + v * v)
                        y = v * 0.53 + 0.34 * np.exp(-16 * d * d) + 0.012 * np.sin(35 * d - 12 * t)
                        linha(im, u, y, (51, 118, 151))
                orbe(im, 0, 0.176, 0.09, (173, 91, 37))
                ponto(im, 0, 0.176, 0.28, DOURADO)
            else:
                for i in range(45):
                    z = (i / 45 + t * 1.55) % 1
                    r = 0.055 + 0.97 * z**3
                    u = 0.136 * sin(5 * z + t * 6.28) * (1 - z) + r * np.cos(a)
                    v = 0.13 * cos(6 * z + t * 6.28) * (1 - z) + r * np.sin(a)
                    linha(im, u, v, (int(51 + 77 * z), 76, 188) if motor == "tunel" else (166, 116, 57))
                    if motor == "tempo" and i % 3 == 0:
                        linha(im, u[:3], v[:3], (240, 240, 255), 2)
                ponto(im, 0.136 * sin(t * 6.28), 0.13 * cos(t * 6.28), 0.19, (177, 177, 255))
        elif motor == "multiverso":
            for x, y, z, b in zeta[:36]:
                r = 0.024 + 0.12 * z
                u = (x - 0.5) * w / m + 0.08 * t * z
                v = (y - 0.5) * h / m - 0.1 * t * b
                linha(im, u + r * np.cos(a), v + r * np.sin(a), (78, 101, 176))
                ponto(im, u - r * 0.49, v - r * 0.69, r * 0.68, AZUL)
                ponto(im, u, v, r * 1.2, (62, 36, 94))
        elif motor == "magnetismo":
            for s in (-1, 1):
                for b in np.linspace(0.12, 0.54, 9):
                    x = s * b * np.sin(a) ** 3
                    y = b * 1.6 * np.sin(a) ** 2 * np.cos(a)
                    linha(im, x, y, (29, 71, 106))
                    idx = int((t * 0.89 + b) % 1 * len(a))
                    ponto(im, x[idx], y[idx], 0.023, AZUL if s == 1 else DOURADO)
            orbe(im, 0, 0, 0.068, (168, 69, 39))
            cv.ellipse(im, (cx, cy), (int(m * 0.068), int(m * 0.068)), 0, 0, 180, (30, 125, 167), -1)
        elif motor == "emaranhado":
            # Paired analyser readouts, no signal travelling between the sites.
            for s, c in ((-1, AZUL), (1, DOURADO)):
                u = s * (0.08 + 0.19 * min(1, t * 2))
                theta = 4 * t + s * pi / 4
                linha(im, u + 0.16 * np.cos(a), 0.16 * np.sin(a), (46, 76, 114))
                linha(im, u + 0.14 * np.cos(theta) * np.cos(a), 0.14 * np.sin(theta) * np.cos(a), c, 2)
                ponto(im, u, 0, 0.11, c)
        elif motor == "molecula":
            # A simplified bent molecule and an illustrative electron density cloud.
            atoms = [(0, 0, 0.087, (204, 69, 53))]
            for sign in (-1, 1):
                x = 0.246 * sign * cos(2.3 * t)
                y = 0.19 + sign * 0.05 * sin(2.3 * t)
                cv.line(im, (cx, cy), pos(x, y), (93, 124, 152), max(2, m // 60), cv.LINE_AA)
                atoms.append((x, y, 0.054, (151, 201, 226)))
            for i, (x, y, r, c) in enumerate(atoms):
                orbe(im, x, y, r, c)
                for z, b, q, j in zeta:
                    ang = z * 6.28 + t * (1 + b)
                    cv.circle(
                        im,
                        pos(x + r * (1 + q) * cos(ang), y + r * (1 + q) * sin(ang)),
                        1,
                        (109, 147, 166),
                        -1,
                    )
        elif motor == "fraca":
            q = max(0, (t - 0.32) / 0.68)
            orbe(im, -0.08 * q, 0, 0.09, (191, 62, 53) if q else (96, 123, 151))
            if q:
                ponto(im, 0.41 * q, -0.2 * q, 0.092, AZUL)
                ponto(im, 0.34 * q, 0.27 * q, 0.05, DOURADO)
        elif motor == "acelerador":
            for r in [0.311, 0.323, 0.34, 0.354, 0.366]:
                linha(im, r * np.cos(a), r * 0.7 * np.sin(a), (50, 79, 107), 2)
            for s in (-1, 1):
                z = pi + s * min(t / 0.68, 1) * pi * 3
                ponto(im, 0.34 * cos(z), 0.238 * sin(z), 0.1, AZUL if s < 0 else DOURADO)
            faiscas(im, 0.34, 0, (t - 0.68) / 0.32)
        elif motor in ("foguete", "falha_foguete", "nave"):
            v = min(0.53, t) if motor == "falha_foguete" else t
            x, y = -0.26 + 0.56 * v * v, 0.35 - 0.68 * sin(1.43 * v)
            if motor == "nave":
                nave(im, *pos(t - 0.5, 0.11 * cos(t * 3)), m * 0.14, -0.19, "nave", t)
            elif motor == "falha_foguete" and t > 0.53:
                faiscas(im, x, y, (t - 0.53) / 0.47)
            else:
                for a1, b1, z, j in zeta[:64]:
                    u = t - a1 * 0.4
                    if u < 0:
                        continue
                    ponto(
                        im,
                        -0.26 + 0.56 * u * u + 0.075 * a1 * (b1 - 0.5),
                        0.35 - 0.68 * sin(1.43 * u) + 0.08,
                        0.043 + 0.053 * a1,
                        np.array([36, 23, 16]) * (1 - a1),
                    )
                nave(im, *pos(x, y), m * 0.086, -1.53 + 1.46 * v, "foguete", t)
        elif motor in ("asteroide", "cometa", "colisao"):
            for s in [1, -1] if motor == "colisao" else [1]:
                if motor == "colisao" and t > 0.59:
                    break
                x = s * (-0.55 + (0.83 if motor == "colisao" else 1.08) * t)
                y = -x * 0.34
                if motor == "cometa":
                    for b, z, q, j in zeta:
                        ponto(
                            im,
                            x - b * 0.58,
                            y + b * 0.17 + 0.12 * b * (z - 0.5),
                            0.038,
                            np.array([42, 97, 144]) * (1 - b),
                        )
                r = 0.063 + 0.006 * np.cos(a * 7) + 0.004 * np.sin(a * 11)
                pts = np.column_stack(
                    (cx + m * (x + r * np.cos(a + 3 * t)), cy + m * (y + r * 0.8 * np.sin(a + 3 * t)))
                ).astype("i")
                cv.fillPoly(im, [pts], (97, 87, 81), cv.LINE_AA)
                ponto(im, x - 0.034, y - 0.026, 0.151, (165, 151, 132))
            if motor == "colisao":
                faiscas(im, 0, 0, (t - 0.59) / 0.41)
        elif motor in ("atomica", "vulcao"):
            if motor == "vulcao":
                suelo = yy > 0.065 + 0.65 * abs(xx) + 0.029 * field
                im[suelo] = rgb((field[suelo, None] + 2) * np.float32([24, 16, 13]))
                for b, z, q, j in zeta:
                    u = (t * 1.5 + z) % 1
                    ponto(
                        im,
                        (j - 0.5) * u * 0.51,
                        0.065 - u * (1 - u) * 1.5 * q,
                        0.021 * (1 - u) + 0.009,
                        (230, 79, 14),
                    )
                ponto(im, 0, 0.065, 0.22, DOURADO)
            else:
                a1 = np.roll(field, -int(t * h * 0.24), axis=0)
                cloud = (
                    (xx**2 + (yy - 0.24 + 0.48 * t) ** 2 * 2) ** 0.5 + 0.035 * a1 < 0.045 + 0.27 * t
                ) | ((abs(xx) + 0.023 * a1 < 0.087 * t) & (yy < 0.27) & (yy > 0.24 - 0.48 * t))
                im[cloud] = rgb(np.float32([138, 81, 42]) * (1.31 + 0.41 * a1[cloud, None]))
                ponto(im, 0, 0.24 - 0.48 * t, 0.54, np.float32([1920, 821, 305]) * np.exp(-3 * t))
                linha(im, t * 0.84 * np.cos(a), 0.24 + 0.147 * t * np.sin(a), DOURADO)
        else:
            raise ValueError("COSMOS_MOTOR: " + motor)
        return im

    return frame
