"""Perspective height-field renderer. Project depth-ordered ridges and fill vertical spans."""

from math import sin
import cv2 as cv
import numpy as np
from cosmos_cinema import asset
from cosmos_geometria import ship, ramp
from cosmos_orbita import rgb, brilho


def surface(p, w, h, rng):
    d = p["direcao"]
    moon = p["mundo"] == "lua"
    hot = d["vulcao"]
    landing = d["pouso"]
    if d["atlas"]:
        raw = cv.imread(str(asset(d["atlas"])), -1)
        if raw is None or raw.dtype != np.uint16 or raw.shape != (2880, 5760):
            raise ValueError("COSMOS_ATLAS: inválido.")
        i, j = (1380, 2500) if moon else (1648, 1776)
        height = cv.resize(
            raw[i - 280 : i + 280, j - 480 : j + 480].astype("f"),
            (2048, 1536),
            interpolation=cv.INTER_CUBIC,
        )
        height = cv.normalize(height, None, 0.0, 1.0, cv.NORM_MINMAX)
    else:
        height = np.zeros((1536, 2048), "f") + 0.22
    for f in [7, 17, 53, 134, 350, 840]:
        height += (
            cv.resize(
                rng.standard_normal((f, f), dtype=np.float32), (2048, 1536), interpolation=cv.INTER_CUBIC
            )
            * (0.24 if not d["atlas"] else 0.06)
            / f**0.45
        )
    Y, X = np.mgrid[:1536, :2048].astype("f")
    if hot:
        dist = np.hypot(X - 1070, Y - 550)
        height += 1.06 * np.exp(-dist / 147) - 0.49 * np.exp(-((dist / 30) ** 2))
    if landing:
        flat = np.clip((180 - np.hypot(X - 1024, Y - 932)) / 88, 0, 1)
        height = height * (1 - flat) + flat * (
            0.32 + 0.00075 * rng.standard_normal(X.shape, dtype=np.float32)
        )
    dy, dx = np.gradient(height)
    light = np.clip((0.7 + dx * 64 + dy * 32) / np.sqrt(1 + 3900 * (dx * dx + dy * dy)), 0.08, 1.24)
    hue = (
        (188, 182, 173)
        if moon
        else (209, 124, 75)
        if p["mundo"] == "marte"
        else (173, 95, 42)
        if p["mundo"] == "venus"
        else (93, 123, 91)
    )
    rock = rgb(light[..., None] * np.float32(hue))
    lava = np.zeros_like(height)
    if hot:
        for j in range(7):
            branch = np.abs(
                X
                - 1070
                - (j - 3) * (Y - 550) * 0.31
                - 10 * np.sin(Y * 0.037 + j)
                - 2 * np.sin(Y * 0.17 + j)
            )
            lava = np.maximum(lava, np.exp(-branch * 0.34) * (Y > 550) * (Y < 1150 - 65 * j))
        lava = np.maximum(lava, np.exp(-((dist / 25) ** 2)))
    n = max(210, min(h, 600))
    depth = np.geomspace(36, 880, n).astype("f")[:, None]
    across = np.arange(w, dtype="f") / w - 0.5
    yp = np.arange(h)[:, None]
    sky = np.float32((3, 4, 9) if moon else (255, 177, 87) if hot else (216, 161, 123))
    bg = rgb((0.29 + 0.85 * np.minimum(1, yp / h * 3))[..., None] * sky)
    dust = rng.random((180, 3))

    def frame(t):
        travel = ramp(0, 1, t)
        camx = 1024 + (1 - travel) * 62 * sin(t * 4)
        approach = ramp(0, 0.77, t)
        camy = 1120 + 286 * (1 - (approach if landing else travel))
        sx = camx + depth * across * w / h * 0.96
        sy = np.broadcast_to(camy - depth, sx.shape).copy()

        def sample(m):
            return cv.remap(m, sx, sy, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT)

        z = sample(height)
        low = 1 - approach if landing else 1
        horizon = 0.19 if d["camera"] != "topo" else -0.54
        alt = 133 + low * 91
        elev = 168 if hot else 111
        line = np.int32(h * (horizon + (alt - elev * z) / depth)).clip(0, h)
        colors = sample(rock).astype("f")
        if hot:
            intensity = sample(lava) * (0.71 + 0.25 * np.sin(sy * 0.13 - t * 18))
            colors += intensity[..., None] * np.float32((450, 145, 21))
        haze = (np.exp(-depth / (480 if hot else 1320)) if not moon else np.ones_like(depth))[..., None]
        colors = rgb(colors * haze + sky * (1 - haze))
        out = np.repeat(bg, w, 1)
        # A near ridge masks all farther samples below the ridge. No back-to-front overdraw.
        visible = np.minimum.accumulate(line, axis=0)
        above = np.vstack([np.full((1, w), h), visible[:-1]])
        rows, cols = np.nonzero(visible < above)
        lengths = (above - visible)[rows, cols]
        y0 = visible[rows, cols]
        yi = np.arange(lengths.sum()) + np.repeat(y0 - (np.cumsum(lengths) - lengths), lengths)
        out[yi, np.repeat(cols, lengths)] = np.repeat(colors[rows, cols], lengths, axis=0)
        if not moon:
            brilho(out, 0.23 * w, 0.08 * h, 0.36 * h, (198, 124, 63))
        if landing:
            x = int(0.5 * w)
            contact = h * (horizon + (alt - 0.32 * elev) / (camy - 932))
            size = min(w, h) * (0.185 + 0.066 * approach)
            y = contact - 0.66 * size - h * 0.27 * (1 - approach)
            if d["camera"] == "topo":
                y += 0.36 * size
            shadow = out.copy()
            cv.ellipse(
                shadow,
                (x, int(contact)),
                (int(0.75 * size), max(1, int(0.099 * size))),
                0,
                0,
                360,
                (17, 13, 17),
                -1,
                cv.LINE_AA,
            )
            cv.addWeighted(out, 0.4, shadow, 0.6, 0, out)
            ship(
                out,
                x,
                y,
                size,
                0.73 - 0.42 * approach,
                0.21 if d["camera"] != "topo" else 1.13,
                "aterrissagem",
                t,
            )
            haze = out.copy()
            for i, j, k in dust:
                u = (t * 1.7 + i) % 1
                pos = (
                    int(x + (2 * j - 1) * size * (0.29 + 2.1 * u)),
                    int(contact - size * k * u * (1 - u) * 0.94),
                )
                cv.circle(haze, pos, int(size * (1 + u) * 0.061), hue, -1, cv.LINE_AA)
            alpha = 0.49 * ramp(0.41, 0.76, t) * (1 - ramp(0.79, 1, t))
            cv.addWeighted(
                out, 1 - alpha, cv.GaussianBlur(haze, (0, 0), max(1, size * 0.03)), alpha, 0, out
            )
        return out

    return frame
