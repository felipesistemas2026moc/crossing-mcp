"""Layered planetary shots: perspective globe, local geometry and volumetric cloud cover."""

from math import sin, cos, pi
import cv2 as cv
import numpy as np
from cosmos_cinema import asset
from cosmos_orbita import rgb, campo, brilho, textura
from cosmos_geometria import AXES, ramp, ship


def globe(img, maps, world, x, y, r, t, night=False):
    h, w = img.shape[:2]
    x0, x1 = max(0, int(x - r * 1.07)), min(w, int(x + r * 1.07) + 1)
    y0, y1 = max(0, int(y - r * 1.07)), min(h, int(y + r * 1.07) + 1)
    if x0 >= x1 or y0 >= y1:
        return
    roi = img[y0:y1, x0:x1]
    v, u = np.mgrid[y0:y1, x0:x1].astype("f")
    u = (u - x) / r
    v = (v - y) / r
    d = u * u + v * v
    z = np.sqrt(np.maximum(0, 1 - d))
    lon = np.arctan2(u, z) * (0.5 / pi) + 0.46 + 0.118 * t
    lat = np.arcsin(v.clip(-1, 1)) / pi + 0.5

    def sample(key, offset=0.0):
        src = maps[key]
        return cv.remap(
            src,
            (lon + offset) * src.shape[1],
            lat * (src.shape[0] - 1),
            cv.INTER_LINEAR,
            borderMode=cv.BORDER_WRAP,
        ).astype("f")

    surface = sample(world)
    n = -0.75 * u - 0.42 * v + (-0.54 if night else 0.47) * z
    if world == "terra" and "nuvens" in maps:
        cloud = sample("nuvens", 0.014 * t)
        surface *= 1 - cloud[..., 0:1] * 0.0017
        surface += cloud * 0.63
    lit = np.maximum(0.027, np.minimum(1, n * 1.14 + 0.074))[..., None]
    col = surface * lit
    if world == "terra" and "noite" in maps:
        col += sample("noite") * (1 - lit) ** 3 * 0.87
    atm = np.float32([48, 145, 255] if world in ("terra", "netuno", "urano") else [244, 167, 95])
    glow = np.where(d > 1, np.exp(-55 * np.abs(d - 1)), (1 - z) ** 2.1) * np.clip(0.6 + n, 0.04, 1.0)
    mix = np.clip(0.5 + (1 - d) * r * 0.4, 0, 1)[..., None]
    roi[:] = rgb(roi * (1 - mix) + col * mix + glow[..., None] * atm)


def atlas(img, key, x, y, r, k):
    raw = cv.imread(str(asset(key, k)), -1)
    if raw is None or raw.shape != (720, 720, 4):
        raise ValueError("COSMOS_ATLAS: quadro inválido.")
    side = max(2, round(r))
    tile = cv.resize(raw, (side, side), interpolation=cv.INTER_AREA if side < 720 else cv.INTER_LINEAR)
    a, b = int(x - side / 2), int(y - side / 2)
    h, w = img.shape[:2]
    i, j = max(0, -a), max(0, -b)
    sub = tile[j : min(h - b, side), i : min(w - a, side)]
    if not sub.size or x - side / 2 >= w or y - side / 2 >= h:
        return
    roi = img[b + j : b + j + sub.shape[0], a + i : a + i + sub.shape[1]]
    alpha = sub[..., 3:4].astype("f") / 255.0
    roi[:] = rgb(sub[..., 2::-1] * alpha + roi * (1 - alpha))


def lowpass(img, grain, t):
    # Identical optically thick frame at the two sides of a hidden cut.
    return cv.addWeighted(img, 1 - t, grain, t, 0)


def preparar(p, w, h):
    d = p["direcao"]
    mode = d["cena"]
    world = p["mundo"]
    maps = {row["tema"]: textura(row["sha"]) for row in p["mapas"]}
    rng = np.random.default_rng(p["semente"])
    bg = campo(w, h, rng)
    m = min(w, h)
    if mode in ("aterrissagem", "terreno"):
        from cosmos_relevo import surface

        return surface(p, w, h, rng)
    if mode not in ("modelo", "orbital", "desdobrar", "gelo", "entrada", "decolagem"):
        from cosmos_lente import preparar as optics

        return optics(p, w, h, bg, maps, rng)
    rngbits = rng.random((2600, 4))
    entering = mode == "entrada"
    ice = mode == "gelo"
    launch = mode == "decolagem"
    clouds = entering or (ice and "atmosfera" in d["etapas"]) or (launch and d["nuvens"])
    if clouds:
        from cosmos_atmosfera import preparar as fog, PERFIS

        cloudframe = fog(dict(p, trajeto="travessia" if ice else "descida"), w, h)
        veil = rgb(
            cv.resize(
                rng.standard_normal((14, 19), dtype=np.float32), (w, h), interpolation=cv.INTER_CUBIC
            )[..., None]
            * 7
            + np.float32(PERFIS[world][2]) * 0.91
        )
    land = entering and "solo" in d["etapas"]
    if land:
        from cosmos_relevo import surface

        ground = surface(p, w, h, rng)
    a, b = AXES[d["camera"]]

    def frame(t):
        f = ramp(0, 1, t)
        travel = 0.21 * t + 0.79 * f
        cut = 0.73 if ice else 0.255
        if (entering or ice) and clouds and t >= cut:
            end = 0.565 if land else 1.0
            if t >= end and land:
                return lowpass(ground((t - end) / (1 - end)), veil, 1 - ramp(end, end + 0.066, t))
            img = cloudframe((t - cut) / (end - cut))
            if ice and d["nave"]:
                ship(img, 0.51 * w, 0.61 * h, 0.086 * m, 3.16, 0.2, "orbital", t)
            return lowpass(
                img, veil, 1 - ramp(cut, cut + 0.062, t) + (ramp(end - 0.055, end, t) if land else 0)
            )
        img = bg.copy()
        if entering:
            s = t / cut
            globe(img, maps, world, 0.56 * w, h * (1.1 + 0.67 * s), h * (0.74 + 1.6 * s), 0.6 * t)
            return lowpass(img, veil, ramp(0.10, cut, t))
        if mode in ("modelo", "orbital"):
            globe(
                img,
                maps,
                world,
                w * (0.65 - 0.21 * travel),
                h * (1.16 + 0.11 * sin(3 * t)),
                h * (1.06 + 0.086 * travel),
                travel,
                d["noite"],
            )
            x, y = w * (0.44 + 0.12 * travel), h * (0.42 + 0.074 * sin(3 * t))
            if mode == "modelo":
                lo, hi = {"topo": (66, 95), "baixo": (0, 32), "perfil": (34, 64)}.get(
                    d["camera"], (0, 95)
                )
                atlas(img, d["atlas"], x, y, m * (0.86 + 0.26 * travel), round(lo + (hi - lo) * travel))
            else:
                ship(img, x, y, m * 0.226, a + 0.45 * (travel - 0.5), b + 0.12 * sin(t * 4), mode, t)
        elif mode == "desdobrar":
            ship(
                img,
                w * 0.5,
                h * 0.55,
                m * 0.302,
                a * 0.45 if d["camera"] == "tres_quartos" else a,
                b + (0 if d["fixa"] else 0.14 * sin(t * 3)),
                mode,
                t,
            )
            brilho(img, 0.21 * w, 0.21 * h, 0.24 * h, (174, 102, 26))
        elif launch:
            globe(img, maps, world, 0.45 * w, h * (1.91 + 0.21 * travel), h * 1.11, t)
            if clouds:
                opaque = 1 - ramp(0.41, 0.71, t)
                if opaque > 0:
                    img = cv.addWeighted(img, 1 - opaque, cloudframe(1 - t), opaque, 0)
            ship(
                img,
                0.42 * w + 0.18 * w * f,
                h * (0.68 - 0.34 * travel),
                m * (0.251 - 0.128 * f),
                0.32,
                -0.21,
                mode,
                t,
            )
        else:
            glide = 0.31 * sin(2 * pi * t) if "desvio" in d["etapas"] else 0
            globe(img, maps, world, w * (0.68 - 0.14 * t), h * 0.16, h * (0.46 + t * 0.17), t)
            rock = rngbits
            depth = 0.065 + np.mod(rock[:, 2] - t * 1.46, 1)
            x = 0.5 * w + m * (rock[:, 0] - 0.5 + glide * 0.19) / depth
            y = 0.39 * h + (0.257 * (rock[:, 1] - 0.45) + 0.12) * m / depth
            radii = m * (0.0008 + 0.011 * rock[:, 3] ** 8) / depth
            ids = np.flatnonzero((x > -radii) & (x < w + radii) & (y > -radii) & (y < h + radii))
            for k in ids[np.argsort(-depth[ids])]:
                r = radii[k]
                shade = int(110 + rock[k, 3] * 112)
                if r < 2:
                    cv.circle(img, (int(x[k]), int(y[k])), int(r), (shade - 40, shade - 24, shade), -1)
                else:
                    rock_face(img, x[k], y[k], r, t + k, shade)
            if d["nave"]:
                ship(
                    img,
                    w * (0.43 + glide * 0.47),
                    h * 0.58,
                    m * 0.101,
                    pi + 0.5 * glide,
                    0.24 + glide,
                    mode,
                    t,
                )
            if clouds:
                img = lowpass(img, veil, ramp(cut - 0.09, cut, t))
        return img

    return frame


def rock_face(img, x, y, r, t, shade):
    points = [
        (int(x + cos(i * 0.9 + t) * r), int(y + sin(i * 0.9 + t) * r * (0.88 + 0.21 * cos(i * 5))))
        for i in range(7)
    ]
    for j, point in enumerate(points):
        v = int(shade * (0.6 - 0.37 * sin(t + j * 0.9)))
        cv.fillConvexPoly(
            img,
            np.int32([points[j - 1], point, (x - r * 0.18, y - r * 0.27)]),
            (int(v * 0.77), int(v * 0.88), v),
            cv.LINE_AA,
        )
