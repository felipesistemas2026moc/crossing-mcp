"""Didactic experiments: dimensionless optics, molecule, condensate and charged tracks."""

from math import sin, cos, pi
import numpy as np
import cv2 as cv
from cosmos_geometria import Mesh, AXES, steel, dark, gold
from cosmos_orbita import brilho, rgb


def bancada(p, w, h, bg, rng):
    d = p["direcao"]
    mode = d["cena"]
    m = min(w, h)
    a, b = AXES[d["camera"]]
    if d["camera"] == "tres_quartos":
        a, b = -0.29, 0.61
    samples = rng.random((1000, 4))

    def frame(t):
        img = rgb(0.36 * bg + np.float32([4, 9, 16]))
        az = a + (0 if d["fixa"] else 0.39 * (t - 0.5))
        mesh = Mesh(img, w * 0.5, h * 0.52, m * 0.275, az, b)

        def point(xyz):
            return tuple(np.int32(mesh.screen(xyz)))

        def beam(start, end, color, pulse=True):
            s, u = np.float32(start), np.float32(end)
            cv.line(img, point(start), point(end), color, max(1, round(m * 0.004)), cv.LINE_AA)
            if pulse:
                for v in range(3):
                    brilho(img, *point(s + (u - s) * ((t * 2 + v / 3) % 1)), m * 0.045, color)

        red = (255, 71, 38)
        blue = (54, 187, 245)
        if mode in ("bancada", "interferometro", "chip"):
            mesh.block((0, -0.29, 0), (3.1, 0.17, 2.2), (63, 98, 138))
            if mode == "chip":
                for j in range(4):
                    for k in range(4):
                        x, z = (j - 1.5) * 0.52, (k - 1.5) * 0.47
                        mesh.block((x, -0.13, z), (0.425, 0.11, 0.39), dark)
                        mesh.barrel(x, -0.072, z, 0.128, 0.128, 0.025, gold, 16)
                        mesh.barrel(x, -0.04, z, 0.088, 0.088, 0.01, dark)
                mesh.draw()
                for j in range(4):
                    for k in range(4):
                        x, z = (j - 1.5) * 0.52, (k - 1.5) * 0.47
                        if j < 3:
                            beam((x + 0.115, 0, z), (x + 0.4, 0, z), gold, False)
                        if k < 3:
                            beam((x, 0, z + 0.11), (x, 0, z + 0.36), gold, False)
                        brilho(
                            img,
                            *point((x, 0, z)),
                            m * 0.081,
                            tuple((0.54 + 0.45 * cos(12 * t - j - k)) * np.float32(blue)),
                        )
                return img
            if mode == "bancada":
                mesh.block((-1.24, 0.01, 0), (0.54, 0.36, 0.39), dark)
                for z, r in [(-0.445, 0.65), (0, 0.176), (0.445, 0.65)]:
                    mesh.block((-0.22, 0.15, z), (0.055, 0.69, r), steel)
                mesh.block((1.17, 0.18, 0), (0.065, 0.82, 1.9), (99, 125, 162))
                mesh.draw()
                beam((-0.98, 0.1, 0), (-0.22, 0.1, 0), red)
                glow = img.copy()
                for s in (-0.105, 0.105):
                    cv.fillConvexPoly(
                        glow,
                        np.int32(
                            [point(q) for q in [(-0.22, 0.1, s), (1.12, 0.1, -0.9), (1.12, 0.1, 0.9)]]
                        ),
                        red,
                    )
                    beam((-0.22, 0.1, s), (1.12, 0.1, s), red)
                cv.addWeighted(glow, 0.115, img, 0.885, 0, img)
                # Far-field envelope. Recording the path removes interference.
                for u in np.linspace(-0.915, 0.915, 153):
                    power = np.sinc(u * 0.94) ** 2 * (1 if d["caminho"] else cos(15 * u) ** 2)
                    bright = tuple(int(c * power * (0.77 + 0.22 * sin(23 * t))) for c in (255, 125, 48))
                    cv.line(
                        img,
                        point((1.123, -0.13, u)),
                        point((1.123, 0.48, u)),
                        bright,
                        max(1, round(0.003 * m)),
                        cv.LINE_AA,
                    )
                if d["caminho"]:
                    for s in [-1, 1]:
                        brilho(img, *point((-0.245, 0.11, s * 0.11)), 0.054 * m, blue)
            else:
                corners = [
                    (-0.78, 0.12, -0.56),
                    (0.66, 0.12, -0.56),
                    (-0.78, 0.12, 0.56),
                    (0.66, 0.12, 0.56),
                ]
                for x, y, z in corners:
                    mesh.block((x, y, z), (0.056, 0.55, 0.41), steel, pi / 4)
                mesh.block((-1.26, 0.08, -0.56), (0.31, 0.37, 0.33), dark)
                mesh.draw()
                beam((-1.12, 0.12, -0.56), corners[0], red)
                for q in [1, 2]:
                    beam(corners[0], corners[q], red)
                    beam(corners[q], corners[3], red)
                for q, pt in enumerate([(1.31, 0.12, 0.56), (0.66, 0.12, 1.04)]):
                    power = (1 + (-1) ** q * cos(t * 4 * pi)) * 0.5
                    beam(corners[3], pt, tuple(int(c * power) for c in red), False)
                    brilho(img, *point(pt), m * 0.148, np.float32(red) * power)
            return img
        if mode == "bose":
            xx = np.linspace(-1.22, 1.22, 75)
            for z in np.linspace(1.08, -1.08, 76):
                density = 0.3 * np.exp(-(xx**2 + z * z) * 1.52) + 1.12 * t**2 * np.exp(
                    -(xx**2 + z * z) * 19
                )
                pts = np.int32(mesh.screen(np.stack([xx, density - 0.39, np.full_like(xx, z)], axis=1)))
                cv.fillPoly(
                    img,
                    [np.vstack([pts, (pts[-1, 0], pts[-1, 1] + 8), (pts[0, 0], pts[0, 1] + 8)])],
                    (7, 29, 52),
                )
                cv.polylines(img, [pts], False, blue, 1, cv.LINE_AA)
            return img
        if mode == "molecula3d":
            angle = 0.5 * 104.5 * pi / 180
            for s in [-1, 1]:
                q = (s * sin(angle) * cos(4 * t), -cos(angle) + 0.21, s * sin(angle) * sin(4 * t))
                beam((0, 0.21, 0), q, steel, False)
                cv.circle(img, point(q), int(0.073 * m), steel, -1, cv.LINE_AA)
                brilho(img, *point(q), 0.087 * m, (158, 209, 255))
            cv.circle(img, point((0, 0.21, 0)), int(0.112 * m), (157, 30, 34), -1, cv.LINE_AA)
            brilho(img, *point((-0.13, 0.3, 0)), 0.132 * m, (234, 131, 78))
            return img
        if mode == "camara":
            for i in range(8):
                r = 0.91 + 0.064 * i
                pts = np.int32(
                    [mesh.screen([r * sin(a), r * cos(a), 0]) for a in np.linspace(0, 2 * pi, 48)]
                )
                cv.polylines(img, [pts], True, (37, 75 + i * 9, 119), 1, cv.LINE_AA)
            for s in (-1, 1):
                brilho(img, *point((s * max(0, 1.83 - t * 4), 0, 0)), 0.087 * m, red if s == 1 else blue)
            if t > 0.45:
                for j, (x, y, z, q) in enumerate(samples[:64]):
                    pts = np.linspace(0, (t - 0.45) * 3 * (0.28 + y), 24)
                    arc = x * 6.28 + (q - 0.5) * 2 * pts
                    trail = np.int32(
                        mesh.screen(
                            np.stack([pts * np.cos(arc), pts * np.sin(arc), pts * (z - 0.5)], axis=1)
                        )
                    )
                    cv.polylines(img, [trail], False, (blue, gold, red)[j % 3], 1, cv.LINE_AA)
        else:
            for x, y, z, q in samples[:240]:
                brilho(img, w * x, h * ((y + t * q * 0.24) % 1), (0.01 + z * 0.053) * m, (112, 36, 8))
            for s in [-1, 1]:
                v = max(0, 0.45 - t) * 0.71
                brilho(
                    img,
                    0.5 * w + s * m * v,
                    h * 0.5 + s * m * 0.11 * sin(v * 19),
                    m * 0.142,
                    (254, 129, 46),
                )
            if t >= 0.45:
                for j in range(4):
                    r = 0.052 * m
                    u = 0.5 * w + r * sin(j * pi * 0.5 + t * 4)
                    v = 0.5 * h + r * cos(j * pi * 0.5 + t * 4)
                    brilho(img, u, v, 0.13 * m, (250, 125, 53) if j % 2 else (164, 204, 236))
                brilho(
                    img, 0.5 * w, h * 0.5, 0.42 * m, np.float32([242, 127, 43]) * np.exp(-9 * (t - 0.45))
                )
        return img

    return frame
