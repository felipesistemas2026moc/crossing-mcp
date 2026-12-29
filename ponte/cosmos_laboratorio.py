"""Small RGB shot engines. Time in [0, 1], dimensionless illustrative models."""

from math import cos, pi, sin, sqrt, tau

import cv2 as cv
import numpy as np
from cosmos_biblioteca import ITENS
from cosmos_orbita import brilho, campo, rgb, ruido

ICE = (86, 202, 255)
GOLD = (255, 163, 71)
WHITE = (235, 248, 255)
LINE = (45, 83, 119)
LILAC = (158, 119, 255)


def _barrier():
    # Split operator, hbar = mass = 1. A Gaussian with mean energy 18
    # scatters from a finite square barrier. Keep boundaries out of the shot.
    x = np.linspace(-32, 32, 4096, endpoint=False)
    dt = 0.002
    kick = np.exp(-0.5j * dt * 19 * (abs(x) < 0.18))
    drift = np.exp(-0.5j * dt * (tau * np.fft.fftfreq(len(x), x[1] - x[0])) ** 2)
    psi = np.exp(-((x + 8) ** 2) / 3.0 + 6j * x)
    rows = []
    for i in range(1501):
        if i % 10 == 0:
            rows.append(psi[1024:3073].copy())
        psi = kick * np.fft.ifft(drift * np.fft.fft(kick * psi))
    return np.array(rows)


def _cloud(k, rng):
    # Sample r² |R_nl|² and angular factors of real hydrogen orbitals.
    n = {"s1": 1, "s2": 2, "pz": 2, "xy": 3, "dz": 3}[k]
    v = rng.normal(size=(185000, 3))
    v /= np.linalg.norm(v, axis=1)[:, None]
    x, y, z = v.T
    r = np.linspace(0, 6 * n * n, 8192)
    radial = {"s1": 1, "s2": 2 - r, "pz": r, "xy": r * r, "dz": r * r}[k]
    prob = r**2 * radial**2 * np.exp(-2 * r / n)
    radius = rng.choice(r, len(v), p=prob / prob.sum())
    weights = {
        "s1": np.ones_like(z),
        "s2": np.sign(2 - radius),
        "pz": z,
        "xy": 2 * x * y,
        "dz": (3 * z * z - 1) / 2,
    }[k]
    return np.float32(v * (radius / (n * n * 6.8))[:, None]), np.float32(weights)


def preparar(p, w, h):
    k = p["tema"]
    group = ITENS[k][0]
    rng = np.random.default_rng(p["semente"])
    m = min(w, h)
    space = group == "astronomia"
    # Overscan for wide and vertical framings, keep demonstrations centered.
    bg = campo(w, h, rng) if space else np.zeros((h, w, 3), np.uint8)
    if not space:
        bg[:] = (3, 8, 19)
        brilho(bg, w // 2, h // 2, m * 1.45, (5, 16, 28))
    thick = max(1, round(m / 540))
    u = np.linspace(-1, 1, max(320, m), dtype=np.float32)
    phase = np.linspace(0, tau, 361)
    if space:
        return _cosmos(k, rng, w, h, m, bg)

    def pos(x, y):
        return round(w / 2 + m * x), round(h / 2 - m * y)

    def line(im, x, y, c=ICE, g=1):
        a, b = np.broadcast_arrays(x, y)
        pts = np.stack((w / 2 + m * a, h / 2 - m * b), axis=-1)
        cv.polylines(im, [np.rint(pts).astype("i")], False, c, g * thick, cv.LINE_AA)

    def dot(im, x, y, r, c):
        pt = pos(x, y)
        brilho(im, *pt, m * r * 6, c)
        cv.circle(im, pt, max(1, round(m * r)), WHITE, -1, cv.LINE_AA)

    def grid(im):
        for i in range(-4, 5):
            line(im, i / 10, [-0.31, 0.31], (14, 34, 51))
        for i in range(-3, 4):
            line(im, [-0.44, 0.44], i / 10, (14, 34, 51))

    if k in ("s1", "s2", "pz", "xy", "dz"):
        pts, weights = _cloud(k, rng)
        res = min(m, 780)

        def cloud(t):
            a, b = 0.23 + t * 3.8, 0.48 * cos(pi * t)
            v = pts @ np.float32(
                [
                    [cos(a), sin(a) * sin(b), -sin(a) * cos(b)],
                    [sin(a), -cos(a) * sin(b), cos(a) * cos(b)],
                    [0, cos(b), sin(b)],
                ]
            )
            x, y, z = v.T
            scale = res / (1.0 + z * 0.38)
            i, j = (res / 2 + x * scale).astype(int), (res / 2 - y * scale).astype(int)
            ok = (i >= 0) & (i < res) & (j >= 0) & (j < res)
            if k in ("s1", "s2"):
                # Move a cutting plane through the cloud to expose radial structure.
                ok &= z > -0.44 + 0.45 * sin(pi * t)
            layer = np.zeros((res, res, 3), np.uint8)
            for sign, color in [(1, ICE), (-1, GOLD)]:
                ix = ok & (weights * sign > 0)
                if not np.any(ix):
                    continue
                vals = (
                    np.bincount(j[ix] * res + i[ix], weights=weights[ix] ** 2, minlength=res * res)
                    .reshape(res, res)
                    .astype("f")
                )
                blur = cv.GaussianBlur(vals, (0, 0), res * 0.006)
                gain = (res / 640) ** 2 * (0.14 if k in ("s1", "s2") else 1.15)
                alpha = 1 - np.exp(-gain * (0.2 * vals + 2.8 * blur))
                layer = cv.add(layer, rgb(alpha[..., None] * np.float32(color)))
            im = bg.copy()
            x0, y0 = (w - m) // 2, (h - m) // 2
            roi = im[y0 : y0 + m, x0 : x0 + m]
            cv.add(roi, cv.resize(layer, (m, m)), dst=roi)
            dot(im, 0, 0, 0.008, WHITE)
            return im

        return cloud

    if k in ("box", "beat", "gauss", "osc", "barrier"):
        data = _barrier() if k == "barrier" else None

        def matter(t):
            im = bg.copy()
            grid(im)
            if k in ("box", "beat"):
                b = 2 if k == "box" else 3
                x = pi * (u + 1) / 2
                psi = (
                    np.sin(x) * np.exp(-1j * tau * t) + np.sin(b * x) * np.exp(-1j * tau * t * b * b)
                ) / 2
                for edge in (-0.43, 0.43):
                    line(im, edge, [-0.31, 0.31], GOLD, 2)
            elif k == "barrier":
                a = t * (len(data) - 1)
                i = min(len(data) - 2, int(a))
                psi = np.interp(
                    u * 1024 + 1024,
                    np.arange(data.shape[1]),
                    data[i] * (1 - a + i) + data[i + 1] * (a - i),
                )
                for x in [-0.005, 0.005]:
                    line(im, x, [-0.31, 0.31], GOLD, 2)
            elif k == "osc":
                q = u * 5
                xc, pc = 2.6 * cos(tau * t), -2.6 * sin(tau * t)
                psi = np.exp(-0.5 * (q - xc) ** 2 + 1j * (pc * (q - xc / 2) - pi * t))
                line(im, 0.43 * u, 0.56 * u * u - 0.26, GOLD, 2)
            else:
                # Free Gaussian in dimensionless units.
                v = 1 + 2j * t
                psi = np.exp(
                    -(((u + 0.59 - 1.08 * t) / 0.135) ** 2) / v + 1j * (60 * u - 32.4 * t)
                ) / np.sqrt(v)
            if k == "barrier":
                psi = psi / 1.5
            prob = abs(psi) ** 2
            layer = im * 0
            line(layer, 0.43 * u, 0.05 + 0.24 * prob, ICE, 5)
            line(layer, 0.43 * u, -0.16 + 0.107 * psi.real, LILAC, 3)
            im = cv.add(im, cv.GaussianBlur(layer, (0, 0), m * 0.009))
            line(im, 0.43 * u, 0.05 + 0.24 * prob, WHITE, 2)
            line(im, 0.43 * u, -0.16 + 0.107 * psi.real, LILAC)
            return im

        return matter

    if k in ("double", "slit", "grating", "which"):
        count = {"double": 2, "slit": 1, "grating": 6, "which": 2}[k]
        a = np.linspace(-1, 1, 4096)
        gain = np.sinc(a * 2.8) ** 2
        if count > 1 and k != "which":
            gain *= abs(np.mean(np.exp(1j * tau * a[:, None] * 8 * np.arange(count)), axis=1)) ** 2
        loc = rng.choice(a, 11000, p=gain / gain.sum())
        hits = np.int32([w / 2 + m * 0.425 * loc, h / 2 + m * rng.uniform(0.095, 0.302, len(loc))])
        back = bg.copy()
        slots = (np.arange(count) - (count - 1) / 2) * 0.098
        prev = -0.43
        for x in slots:
            line(back, [prev, x - 0.015], 0.21, (139, 173, 196), 2)
            prev = x + 0.015
        line(back, [prev, 0.43], 0.21, (139, 173, 196), 2)

        def diffraction(t):
            im = back.copy()
            for i in range(6):
                y = 0.21 + 0.024 * ((i - t * 10) % 6)
                line(im, [-0.34, 0.34], y, (31, 93, 137))
            for j, x in enumerate(slots):
                col = GOLD if k == "which" and j else ICE
                dot(im, x, 0.21, 0.006, col)
                for i in range(7):
                    r = 0.034 * ((i + 10 * t) % 7)
                    q = phase[:151] - 1.31
                    line(
                        im,
                        x + r * np.sin(q),
                        0.21 - r * np.cos(q),
                        tuple(int(c * (1 - r * 3.7)) for c in col),
                    )
            n = min(len(loc), int((0.015 + 0.985 * t) * len(loc)))
            pts = hits[:, :n]
            im[pts[1], pts[0]] = ICE
            im[hits[1, n - 85 : n], hits[0, n - 85 : n]] = WHITE
            return im

        return diffraction

    if k in ("rabi", "phase", "dephase"):
        back = bg.copy()
        for z in np.linspace(-0.8, 0.8, 7):
            r = 0.292 * sqrt(1 - z * z)
            line(back, r * np.cos(phase), 0.27 * z + 0.108 * sqrt(1 - z * z) * np.sin(phase), LINE)
        for a in np.arange(6) * pi / 6:
            line(
                back,
                0.292 * np.cos(phase) * cos(a),
                0.27 * np.sin(phase) + 0.108 * sin(a) * np.cos(phase),
                LINE,
            )
        line(back, 0.292 * np.cos(phase), 0.292 * np.sin(phase), ICE)
        line(back, 0, [-0.35, 0.35], (152, 186, 207))

        def sphere(t):
            im = back.copy()
            a = np.linspace(max(0, t - 0.3), t, 90)
            r = np.exp(-3 * a) if k == "dephase" else 1
            x = np.sin(tau * a) * 0.292 if k == "rabi" else r * 0.292 * np.cos(2 * tau * a)
            y = np.cos(tau * a) * 0.27 if k == "rabi" else r * 0.108 * np.sin(2 * tau * a)
            line(im, x, y, (160, 98, 58), 2)
            line(im, [0, x[-1]], [0, y[-1]], WHITE, 2)
            dot(im, x[-1], y[-1], 0.015, GOLD)
            dot(im, 0, 0, 0.006, ICE)
            return im

        return sphere

    def bench(t):
        im = bg.copy()
        if k == "spin":
            for s in [-1, 1]:
                col = ICE if s > 0 else GOLD
                x = 0.42 * u
                y = s * 0.19 * np.maximum(u, 0) ** 1.3
                line(im, x, y, LINE)
                line(im, [-0.12, 0.12], s * 0.107, col, 6)
                for i in range(10):
                    f = ((i / 10 + t * 1.7) % 1) * 2 - 1
                    dot(im, f * 0.42, s * 0.19 * max(f, 0) ** 1.3, 0.005, col)
        elif k == "polar":
            for j, a in enumerate([0, tau * t]):
                x = -0.17 + 0.32 * j
                line(im, x + 0.092 * np.cos(phase), 0.254 * np.sin(phase), ICE, 2)
                for dy in np.arange(-0.8, 0.81, 0.2):
                    f = sqrt(1 - dy**2)
                    line(
                        im,
                        x + 0.092 * (cos(a) * dy + sin(a) * np.array([-f, f])),
                        0.254 * (-sin(a) * dy + cos(a) * np.array([-f, f])),
                        LINE,
                    )
            for x1, x2, gain in [
                (-0.45, -0.17, 1),
                (-0.17, 0.15, 0.6),
                (0.15, 0.45, 0.6 * cos(tau * t) ** 2),
            ]:
                line(im, [x1, x2], 0, tuple(int(c * gain) for c in GOLD), 3)
                brilho(im, *pos(x2, 0), 0.14 * m, np.array(GOLD) * gain)
        elif k == "bell":
            # Ideal Phi+ pair, linear polarizers. P(equal) = cos²(a-b).
            a = pi * t
            dot(im, 0, 0.04, 0.013, WHITE)
            for s, angle, col in [(-1, 0, ICE), (1, a, GOLD)]:
                x = s * 0.306
                line(im, x + 0.112 * np.sin(phase), 0.04 + 0.112 * np.cos(phase), col)
                line(
                    im,
                    x + np.array([-0.09, 0.09]) * sin(angle),
                    0.04 + np.array([-0.09, 0.09]) * cos(angle),
                    WHITE,
                    2,
                )
                dot(im, x * ((6 * t) % 1), 0.04, 0.008, col)
            line(im, [-0.33, 0.33], -0.24, LINE, 4)
            line(im, [-0.33, -0.33 + 0.66 * cos(a) ** 2], -0.24, ICE, 4)
        else:
            raise ValueError("COSMOS_LAB: experiência ausente.")
        return im

    return bench


def _cosmos(k, rng, w, h, m, bg):
    """Normalized apparent sizes. Eclipse, transit, spectrum and lens views."""
    u = np.linspace(-1, 1, m, dtype="f")
    v, a = np.ogrid[:h, :w]
    x, y = np.float32((a - w / 2) / m), np.float32((v - h / 2) / m)
    thick = max(1, round(m / 500))

    def pos(x, y):
        return round(w / 2 + m * x), round(h / 2 + m * y)

    def curve(im, x, y, c, width=1):
        pts = np.column_stack((w / 2 + x * m, h / 2 + y * m)).astype("i")
        cv.polylines(im, [pts], False, c, width * thick, cv.LINE_AA)

    def disc(im, x, y, r, color):
        cv.circle(im, pos(x, y), max(1, round(m * r)), color, -1, cv.LINE_AA)

    def light(im, x, y, r, col=GOLD):
        brilho(im, *pos(x, y), m * r * 5, col)
        disc(im, x, y, r, WHITE)
        brilho(im, *pos(x, y), m * r * 1.45, col)

    phase = np.linspace(0, tau, 301)
    if k in ("transit", "total", "annular", "rv"):
        r = 0.193 if k in ("transit", "rv") else 0.244
        cy = -0.089 if k in ("transit", "rv") else 0
        d = np.hypot(x, y - cy) / r
        theta = np.arctan2(y - cy, x)
        field = ruido(rng, w, h)
        surface = np.sqrt(np.maximum(1 - d * d, 0))
        ray = np.cos(21 * theta + field) * 0.11 + np.cos(49 * theta + field) * 0.1
        halo = np.exp(-np.maximum(0, d - 1) * 4) * (0.65 + 0.09 * field + ray)
        inside = (0.53 + 0.5 * surface) * (0.98 + 0.065 * field + 0.025 * rng.normal(size=(h, w)))
        rad = np.where(d <= 1, inside, halo)
        col = np.array([308, 191, 81] if k != "total" else [277, 243, 200], dtype="f")
        base = cv.add(bg, rgb(rad[..., None] * col))
        if k == "transit":
            # Numerically integrate a limb-darkened disc for a normalized light curve.
            xx, yy = np.mgrid[-1:1:90j, -1:1:90j]
            lightmap = np.where(
                xx * xx + yy * yy < 1, 0.53 + 0.5 * np.sqrt(np.maximum(0, 1 - xx * xx - yy * yy)), 0
            )
            miss = np.array(
                [
                    lightmap[(xx - q) ** 2 + (yy - 0.23) ** 2 < 0.207**2].sum()
                    for q in np.linspace(-2, 2, 221)
                ]
            )
            trace = 0.204 + 0.106 * miss / miss.max()

    if k in ("rv", "redshift"):
        # Compare a rest spectrum to shifted absorption lines.
        f = np.linspace(0, 1, int(0.78 * m), dtype="f")
        bar = np.uint8(
            255
            * np.stack(
                [
                    np.clip(2.2 * f - 0.3, 0.14, 1),
                    np.maximum(0.12, 1 - abs(f - 0.51) * 2.4),
                    np.clip(1.65 - 2.6 * f, 0.1, 1),
                ],
                axis=1,
            )
        )

        def spectrum(im, dy, factor):
            offsets = np.array([0.12, 0.134, 0.28, 0.366, 0.37, 0.49, 0.62, 0.727, 0.746])
            delta = np.min(abs(f[:, None] - ((offsets + 1) * factor - 1)), axis=1)
            grad = 1 - 0.98 * np.exp(-((delta / 0.004) ** 2))
            left, top = pos(-0.39, dy)
            im[top : top + int(0.045 * m), left : left + len(f)] = rgb(grad[:, None] * bar)

    if k in ("ring", "waves"):
        side = min(640, m)
        gx = np.linspace(-0.5, 0.5, side, dtype="f")
        ang = np.arctan2(gx[:, None], gx)
        rr = np.hypot(gx[:, None], gx)
        if k == "ring":
            # Thin point lens mapping. A Gaussian extended source crosses alignment.
            factor = 1 - 0.234**2 / np.maximum(rr**2, 1e-6)
            bx, by = gx * factor, gx[:, None] * factor

    def frame(t):
        im = bg.copy()
        if k in ("total", "annular", "transit"):
            im = base.copy()
            if k == "transit":
                disc(im, (t - 0.5) * 4 * r, cy + 0.23 * r, 0.207 * r, (3, 6, 13))
                end = 1 + int(t * 220)
                xx = np.linspace(-0.4, 0.4, len(trace))
                curve(im, xx, trace, LINE)
                curve(im, xx[:end], trace[:end], ICE, 2)
                light(im, xx[end - 1], trace[end - 1], 0.004, ICE)
            else:
                off = (t - 0.5) * 1.08
                radius = r * (1.098 if k == "total" else 0.9)
                disc(im, off, 0.003, radius, (3, 5, 10))
                if k == "total":
                    q = np.exp(-((abs(off) - 0.03) ** 2) / 0.00006)
                    brilho(im, *pos(-np.sign(off) * r, 0), 0.25 * m, np.array(WHITE) * q)
        elif k == "binary":
            # E - e sin(E) = M. Opposite ellipses about a stationary barycentre.
            e = 0.48
            E = M = t * tau
            for _ in range(6):
                E -= (E - e * sin(E) - M) / (1 - e * cos(E))
            for j, s in enumerate([-0.168, 0.287]):
                curve(im, s * (np.cos(phase) - e), s * 0.69 * np.sin(phase), LINE)
                light(im, s * (cos(E) - e), s * 0.69 * sin(E), (0.057, 0.039)[j], (ICE, GOLD)[j])
        elif k == "pulsar":
            a = 3 * tau * t
            curve(im, 0.16 * np.cos(phase), 0.052 * np.sin(phase), LINE)
            for q in np.linspace(0.08, 0.26, 5):
                curve(
                    im,
                    q * np.sin(phase) ** 3,
                    q * 1.36 * np.sin(phase) ** 2 * np.cos(phase),
                    (45, 82, 119),
                )
            for s in [-1, 1]:
                v = np.array([cos(a) * 0.31, 0.32 + 0.066 * sin(a)]) * s
                for f in [0.14, 0.08, 0.024]:
                    q = np.array([-v[1], v[0]]) * f
                    pts = np.array([pos(0, 0), pos(*(v + q)), pos(*(v - q))], dtype="i")
                    roi = cv.boundingRect(pts)
                    xx, yy, ww, hh = roi
                    layer = np.zeros((hh, ww, 3), np.uint8)
                    cv.fillConvexPoly(
                        layer,
                        pts - (xx, yy),
                        tuple(int(c * f0) for c, f0 in zip(ICE, [0.11, 0.19, 0.285])),
                        cv.LINE_AA,
                    )
                    cut = im[yy : yy + hh, xx : xx + ww]
                    cv.add(cut, layer, dst=cut)
            light(im, 0, 0, 0.032 + 0.016 * abs(sin(a)) ** 10, ICE)
        elif k == "micro":
            # Unresolved magnification. Symbol below is the light curve.
            u0 = 0.178
            arg = np.sqrt(u0 * u0 + (3 * u) ** 2)
            amp = (arg**2 + 2) / (arg * np.sqrt(arg**2 + 4))
            y = 0.31 - 0.135 * (amp - 1) / (amp.max() - 1)
            end = 1 + int(t * (len(u) - 1))
            curve(im, 0.42 * u, y, LINE)
            curve(im, 0.42 * u[:end], y[:end], ICE, 2)
            light(im, 0.42 * u[end - 1], y[end - 1], 0.006, ICE)
            light(im, 0, -0.06, 0.022 * sqrt(amp[end - 1]), GOLD)
            brilho(im, *pos(0, -0.06), m * 0.62, np.array(GOLD) * amp[end - 1] / 6)
        elif k in ("ring", "waves"):
            if k == "ring":
                q = ((bx - (t - 0.5) * 0.615) / 0.088) ** 2 + (by / 0.036) ** 2
                intensity = 0.68 * np.exp(-q * 0.38) + 0.74 * np.exp(-q * 1.9)
                col = ICE
                brilho(im, *pos(0, 0), m * 0.4, (232, 148, 81))
            else:
                a = 3 * t * (t + 1)
                q = np.maximum(0, t - rr * 0.58)
                intensity = (0.5 + 0.5 * np.cos(2 * ang - 6 * tau * q * (q + 1))) ** 5 * 0.49
                intensity *= np.clip((0.49 - rr) * 10, 0, 1) * np.minimum(1, rr * 8)
                col = LILAC
                for s in [-1, 1]:
                    rad = 0.135 * (1 - 0.84 * t) * s
                    light(im, rad * cos(tau * a), rad * sin(tau * a), 0.022, ICE)
            layer = rgb(intensity[..., None] * np.float32(col))
            left, top = (w - m) // 2, (h - m) // 2
            roi = im[top : top + m, left : left + m]
            cv.add(roi, cv.resize(layer, (m, m)), dst=roi)
        elif k == "rv":
            im = base.copy()
            a = tau * t
            disc(im, 0.323 * cos(a), cy + 0.226 * sin(a), 0.018, (81, 156, 204))
            spectrum(im, 0.18, 1)
            spectrum(im, 0.25, 1 + 0.041 * cos(a))
        elif k == "redshift":
            q = (u + 1) * 6 * pi
            curve(im, u * 0.407, -0.16 + 0.064 * np.sin(q - t * tau), ICE, 2)
            curve(im, u * 0.407, 0.024 + 0.064 * np.sin(q / (1 + 0.18 * t) - t * tau), (253, 108, 66), 2)
            spectrum(im, 0.18, 1)
            spectrum(im, 0.25, 1 + 0.18 * t)
        return im

    return frame
