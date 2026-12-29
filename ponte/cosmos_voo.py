"""Illustrative, CPU-rendered cockpit journeys. No physical distance or time scale."""

import zlib
from math import cos, pi, sin

import cv2 as cv
import numpy as np
from cosmos_orbita import rgb, textura


def _field(rng, h, w, factor=0.68, base=4):
    out = np.zeros((h, w), "f")
    for i in range(10):
        n = base << i
        if n > h * 1.2:
            break
        a = rng.standard_normal((n, max(2, round(n * w / h))), dtype="f")
        out += cv.resize(a, (w, h), interpolation=cv.INTER_CUBIC) * factor**i
    return (out - out.mean()) / max(out.std(), 0.01)


def _sky(rng, w, h, warm=False):
    # Two correlated layers of emissive dust and a sharper foreground extinction map.
    y, x = np.mgrid[:h, :w].astype("f") / h
    cloud = _field(rng, h, w, 0.74)
    dust = _field(rng, h, w, 0.78, 7)
    axis = y - 0.52 + 0.34 * (x - w / h * 0.5) + 0.10 * cloud
    band = np.exp(-abs(axis) * 4.2)
    cold = np.float32([27, 66, 108] if not warm else [171, 76, 34])
    hot = np.float32([190, 122, 77] if not warm else [38, 114, 161])
    flux = band * np.exp(0.59 * cloud + 0.20 * dust) * 0.37
    col = flux[..., None] * cold + (flux * np.maximum(0.0, dust - 0.1) * 0.62)[..., None] * hot
    col *= np.clip(0.94 - 1.2 * np.maximum(0, band - 0.65) * abs(dust), 0.15, 1)[..., None]
    sky = rgb(col + np.float32((2, 5, 12)))
    light = np.zeros_like(sky)
    k = max(1000, w * h // 140)
    u = rng.integers(w, size=k)
    v = rng.integers(h, size=k)
    b = (rng.random(k) ** 6 * 206 + 12) * (0.45 + 0.85 * band[v, u])
    light[v, u] = rgb(b[:, None] * rng.uniform(0.72, 1.23, (k, 3)))
    for _ in range(max(18, k // 340)):
        i, j = rng.integers(w), rng.integers(h)
        cv.circle(
            light,
            (i, j),
            max(1, h // 610),
            (254, 238, 201) if i % 3 else (148, 215, 255),
            -1,
            cv.LINE_AA,
        )
    light = cv.addWeighted(light, 0.84, cv.GaussianBlur(light, (0, 0), 1.3), 2.0, 0)
    return cv.add(sky, cv.addWeighted(light, 1, cv.GaussianBlur(light, (0, 0), 3.7), 2.85, 0))


def _view(im, w, h, zoom, angle, x=0.0, y=0.0):
    ih, iw = im.shape[:2]
    mat = cv.getRotationMatrix2D((iw * 0.5, ih * 0.5), angle, zoom * max(w / iw, h / ih))
    mat[:, 2] += ((w - iw) * 0.5 + x * w, (h - ih) * 0.5 + y * h)
    return cv.warpAffine(im, mat, (w, h), borderMode=cv.BORDER_REFLECT_101)


def _glass(w, h):
    # Windshield, anti-glare coaming, inset struts, tactile instruments and bolt heads.
    m = min(w, h)
    plate = np.zeros((h, w, 3), np.uint8)
    for side in (1, -1):

        def pt(x, y, side=side):
            return round((x if side == 1 else 1 - x) * w), round(y * h)

        def poly(points, color):
            cv.fillPoly(plate, [np.int32([pt(*a) for a in points])], color, cv.LINE_AA)

        def line(x, y, u, v, c, r=1):
            cv.line(plate, pt(x, y), pt(u, v), c, max(1, round(m * r / 720)), cv.LINE_AA)

        for shift, color in [
            (0, (129, 171, 183)),
            (-0.003, (34, 57, 66)),
            (-0.011, (6, 13, 22)),
            (-0.023, (25, 40, 50)),
            (-0.025, (8, 15, 24)),
            (-0.052, (4, 8, 13)),
        ]:
            poly(
                [
                    (0, 0),
                    (0.175 + shift, 0),
                    (0.094 + shift, 0.072),
                    (0.034 + shift, 0.29),
                    (0.051 + shift, 0.69),
                    (0.118 + shift, 0.88),
                    (0.37 + shift, 1),
                    (0, 1),
                ],
                color,
            )
        line(0.102, 0.041, 0.015, 0.351, (47, 65, 76), 3)
        for j in range(5):
            x, y = 0.012 + 0.004 * j, 0.334 + j * 0.075
            cv.circle(plate, pt(x, y), max(1, m // 190), (36, 48, 59), -1)
            cv.circle(plate, pt(x, y), max(1, m // 260), (3, 7, 10), -1)
        for shift, c in [
            (0, (81, 119, 128)),
            (0.005, (24, 40, 52)),
            (0.016, (5, 11, 17)),
            (0.042, (10, 21, 30)),
        ]:
            poly(
                [
                    (0, 0.73 + shift),
                    (0.142, 0.867 + shift),
                    (0.29, 0.95 + shift),
                    (0.53, 1 + shift),
                    (0, 1),
                ],
                c,
            )
        poly([(0, 0.81), (0.154, 0.91), (0.212, 1), (0, 1)], (3, 8, 14))
        poly([(0.016, 0.85), (0.108, 0.918), (0.144, 1), (0.032, 1)], (15, 33, 44))
        for i in range(14):
            x = 0.03 + i * 0.0054
            floor = 0.925 + 0.052 * i / 14
            line(x, floor, x - 0.006, floor - (0.014 if i % 4 else 0.027), (62, 149, 169))
        for i in range(6):
            x, y = 0.156 + 0.014 * i, 0.942 + 0.009 * i
            line(x, y, x + 0.007, y + 0.004, (244, 153, 75) if i < 2 else (61, 114, 137), 2)
    mask = np.flatnonzero(plate.max(axis=2))
    return mask, plate.reshape(-1, 3)[mask]


def _stars(rng, w, h):
    # Perspective from a constant stream of sparse luminous tracers.
    a, r, z = rng.uniform(0, 1, (3, 370))
    return np.cos(a * 2 * pi) * r, np.sin(a * 2 * pi) * r, z


def _drift(im, particles, t, speed):
    h, w = im.shape[:2]
    u, v, z = particles
    depth = (z - t * speed) % 1
    r = 0.135 * h / (depth + 0.055)
    q = r * 0.99 / (1 + 0.012 * speed / (depth + 0.055))
    keep = (abs(u * r) < w * 0.52) & (abs(v * r) < h * 0.51)
    for i in np.where(keep)[0]:
        power = (
            min(1.0, (1 - depth[i]) ** 2) * min(1, depth[i] * 15) * min(1, (abs(u[i]) + abs(v[i])) * 4)
        )
        if power < 0.13:
            continue
        x, y = w * 0.5 + u[i] * r[i], h * 0.5 + v[i] * r[i]
        cv.line(
            im,
            (round(x), round(y)),
            (round(w * 0.5 + u[i] * q[i]), round(h * 0.5 + v[i] * q[i])),
            (int(160 * power), int(208 * power), int(255 * power)),
            1,
            cv.LINE_AA,
        )


def _bridge(w, h, cfg):
    # Stylized two-sky lens. Each pixel samples a ray on one side of the throat.
    rng = np.random.default_rng(cfg["seed"])
    sh = min(1460, max(480, int(h * 1.45)))
    sw = round(sh * w / h)
    a = _sky(rng, sw, sh)
    b = _sky(rng, sw, sh, True)
    y, x = np.mgrid[:h, :w].astype("f")
    y = (y - h * 0.5) / h
    x = (x - w * 0.5) / h
    radial = np.hypot(x, y).clip(0.0001)
    dx, dy = x / radial, y / radial
    grot = _field(rng, h, w, 0.72)

    def frame(t):
        u = (cfg["step"] + t * cfg["span"]) / cfg["steps"]
        if cfg["kind"] == "limiar":
            u = 0.10 + 0.37 * (1 - u)
        radius = 0.099 + 0.48 * u**1.6 + 0.65 * u**7
        ratio = radial / radius
        delta = abs(ratio - 1)
        bend = np.log1p(0.22 / (0.012 + delta))
        phi = (0.58 + u * 0.54) * bend + u * 0.26
        # Small lens lookup, with smooth azimuth at the optical axis.
        co, si = cv.polarToCart(np.ones_like(phi), phi)
        nx = dx * co - dy * si
        ny = dy * co + dx * si
        outside = radial + radius * bend * 0.31
        inside = (0.49 + 0.12 * u) * ratio * (1 + 0.54 * bend)
        length = np.where(ratio > 1, outside, inside) * sh * 0.83
        tx = sw * (0.57 - 0.12 * u) + nx * length
        ty = sh * (0.43 + 0.08 * u) + ny * length
        front = cv.remap(a, tx, ty, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101)
        back = cv.remap(b, tx, ty, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101)
        im = cv.copyTo(back, (ratio <= 1).astype("uint8"), front)
        annulus = 1 / (1 + (delta * 120) ** 2)
        halo = (np.exp(-delta * 14) * 0.45 + annulus) * (0.69 + 0.28 * ny + 0.11 * grot)
        glints = 1 / (1 + ((delta - 0.035) * 440) ** 2) + 0.6 / (1 + ((delta - 0.095) * 300) ** 2)
        rim = halo * 1.08 + glints * (0.34 + 0.21 * nx)
        glow = np.stack([rim * (185 + 110 * ny), rim * (210 + 7 * ny), rim * (235 - 146 * ny)], axis=2)
        return cv.add(im, rgb(glow))

    return frame


def _sun(im, x, y, size, amber=True):
    h, w = im.shape[:2]
    # Composite a broad scattering lobe and a resolved disk with a soft limb.
    y0, y1 = max(0, int(y - size * 19)), min(h, int(y + size * 19))
    x0, x1 = max(0, int(x - size * 24)), min(w, int(x + size * 24))
    if x0 >= x1 or y0 >= y1:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype("f")
    r = np.hypot(yy - y, xx - x) / size
    f = (
        1 / (1 + r * r * 0.5)
        + 0.24 * np.exp(-r * 0.24)
        + 0.75 * np.exp(-abs(yy - y) * 2.8 / size - abs(xx - x) * 0.17 / size)
    )
    col = np.float32([255, 132, 60] if amber else [151, 208, 255])
    flare = f[..., None] * col + np.maximum(0, 1.04 - r)[..., None] ** 0.34 * 255
    roi = im[y0:y1, x0:x1]
    cv.add(roi, rgb(flare), dst=roi)


def _world(p, w, h, cfg):
    # Reproject the source as a globe. Use deterministic fictional geography per world.
    earth = p["mundo"] == "terra"
    name = (p.get("exoplaneta") or {}).get("pl_name", p["mundo"])
    anchor = zlib.crc32(name.encode("utf-8"))
    rng = np.random.default_rng(anchor)
    base = {r["tema"]: textura(r["sha"]) for r in p["mapas"]}
    sky = _sky(rng, 2 * w, 2 * h)
    vista = cfg["kind"] == "aurora"
    scale = min(w, h)
    if earth:
        albedo = base["terra"]
        water = None
        clouds = cv.cvtColor(base["nuvens"], cv.COLOR_RGB2GRAY)
    else:
        terrain = cv.resize(next(iter(base.values())), (2048, 1024), interpolation=cv.INTER_AREA)
        relief = cv.cvtColor(terrain, cv.COLOR_RGB2GRAY).astype("f")
        relief = (relief - relief.mean()) / max(1, relief.std())
        dry = bool(anchor & 128)
        geology = _field(rng, 1024, 2048, 0.73, 5) + 0.47 * relief
        rugged = geology - cv.GaussianBlur(geology, (0, 0), 4)
        water = np.clip((-geology + (-1.42 if dry else 0.38)) * 6, 0, 1)
        rock = np.float32([184, 106, 63] if dry else [170, 150, 112])
        land = rock * (1 + 0.085 * geology + 0.55 * rugged)[..., None]
        sea = np.float32([14, 61, 85]) * (1.13 + 0.15 * geology)[..., None]
        ice = np.clip((abs(np.linspace(-1, 1, 1024)[:, None]) - 0.62 + 0.074 * geology) * 6, 0, 0.95)
        albedo = land * (1 - water[..., None]) + sea * water[..., None]
        albedo = rgb(albedo * (1 - ice[..., None]) + np.float32([231, 238, 246]) * ice[..., None])
        clouds = rgb((_field(rng, 1024, 2048, 0.8, 9) + 0.12) * 128)
        water = rgb(water * 255)
    radius = round(scale * (1.45 if earth else 1.02 if vista else 0.416))
    if earth or vista:
        # Only rasterize the visible cap of a foreground world.
        start = (int(0.49 * w), int((0.45 if earth else 0.49) * h) + radius)
        shift = (-0.085 * w, 0.18 * h) if earth else (0.061 * w, -0.16 * h)
    elif dry:
        start = (int(0.65 * w), int(0.47 * h))
        shift = (-0.18 * w, 0.045 * h)
    else:
        start = (int(0.33 * w), int(0.48 * h))
        shift = (0.19 * w, -0.055 * h)
    # The moving limb stays subpixel aligned to avoid a staircase path.
    extent = int(radius * 1.12) + 1
    bx = max(-extent, -start[0] - int(max(0, shift[0])) - 4)
    ex = min(extent, w - start[0] + int(max(0, -shift[0])) + 4)
    by = -extent
    ey = min(extent, h - start[1] + int(max(0, -shift[1])) + 4)
    y, x = np.mgrid[by:ey, bx:ex].astype("f") / radius
    d = np.hypot(x, y)
    z = np.sqrt(np.maximum(0, 1 - d * d))
    angle = 0.31 if earth else -0.47 if vista else 0.20
    lon = np.arctan2(x * cos(angle) - y * sin(angle), z) / (2 * pi) + (0.51 if earth else 0.59)
    lat = 0.5 + np.arcsin(np.clip(y * cos(angle) + x * sin(angle), -0.999, 0.999)) / pi
    side = -1 if earth or (not vista and dry) else 1
    nd = (
        0.74 * side * x - 0.56 * y - 0.34 * z
        if earth or vista
        else side * 0.835 * x - 0.37 * y + 0.29 * z
    )
    day = np.sqrt(np.clip(nd * 1.3, 0, 1))
    shadow = np.clip(0.065 + 0.93 * day, 0, 1)
    tint = np.float32([51, 156, 246] if earth else [252, 123, 63] if dry else [95, 194, 236])
    haze = (
        np.exp(-abs(d - 1) * (100 if earth or vista else 62)) * 0.76 + (1 - z) ** 3 * (d < 1) * 0.67
    ) * (0.21 + 0.9 * day)
    haze = rgb(haze[..., None] * tint)
    mask = (d <= 1).astype("uint8")
    u = ((lon + 0.02) * albedo.shape[1]).astype("f")
    v = (lat * albedo.shape[0]).astype("f")
    cloud_v = (lat * clouds.shape[0]).astype("f")
    cloud_u = (lon * clouds.shape[1]).astype("f")
    color = np.float32([1.0, 0.97, 0.94] if earth else [1.10, 0.94, 0.85])
    mul = shadow[..., None] * color
    if earth:
        night = np.clip(1 - nd * 7, 0, 1)[..., None]
    else:
        spec = np.exp(-((x - side * 0.51) ** 2 + (y + 0.245) ** 2) * 23) * day

    def frame(t):
        img = _view(sky, w, h, 1.22 + 0.035 * t, 2.8 * t)
        spin = t * 0.045
        xx = u + spin * albedo.shape[1]
        surface = cv.remap(albedo, xx, v, cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP).astype("f")
        shade = cv.remap(
            clouds,
            cloud_u + (spin * 1.24 + 0.13) * clouds.shape[1],
            cloud_v,
            cv.INTER_LINEAR,
            borderMode=cv.BORDER_WRAP,
        )
        alpha = (shade.astype("f") * (0.0028 if earth else 0.00235))[..., None]
        surface += (245 - surface) * alpha
        surface *= mul
        if earth:
            a = base["noite"]
            lights = cv.remap(
                a,
                xx * (a.shape[1] / albedo.shape[1]),
                v * (a.shape[0] / albedo.shape[0]),
                cv.INTER_LINEAR,
                borderMode=cv.BORDER_WRAP,
            )
            surface += lights * night * 0.92
        else:
            ocean = cv.remap(water, xx, v, cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP)
            surface += (ocean * spec)[..., None] * np.float32([0.87, 0.69, 0.5])
        xmove, ymove = t * shift[0], t * shift[1]
        cx, cy = start[0] + round(xmove), start[1] + round(ymove)
        left, top = cx + bx, cy + by
        sx, sy = max(0, -left), max(0, -top)
        right, bottom = min(w, cx + ex), min(h, cy + ey)
        roi = img[max(0, top) : bottom, max(0, left) : right]
        cut = np.s_[sy : sy + roi.shape[0], sx : sx + roi.shape[1]]
        if vista or earth:
            _sun(
                img,
                cx + radius * (0.21 - 0.16 * t) * side,
                cy - radius * (0.93 + 0.205 * t),
                0.028 * scale,
                not earth,
            )
        else:
            _sun(img, w * (0.5 + 0.33 * side) + 0.02 * t * w, h * (0.28 - 0.07 * t), 0.017 * scale)
        layer = cv.copyTo(rgb(surface[cut]), mask[cut])
        cv.add(layer, haze[cut], dst=layer)
        mat = np.float32([[1, 0, xmove - round(xmove)], [0, 1, ymove - round(ymove)]])
        pos = cv.warpAffine(layer, mat, (roi.shape[1], roi.shape[0]), borderMode=cv.BORDER_REPLICATE)
        a = cv.warpAffine(
            mask[cut] * 255, mat, (roi.shape[1], roi.shape[0]), borderMode=cv.BORDER_REPLICATE
        )
        roi[:] = cv.add(pos, cv.multiply(roi, cv.cvtColor(255 - a, cv.COLOR_GRAY2RGB), scale=1 / 255))
        return img

    return frame


def _escort(im, t):
    # Small escort craft seen through the viewport. Project individual hull panels,
    # radiator vanes and thrusters at depth, then draw from farthest to nearest.
    h, w = im.shape[:2]
    phase = 0.35 + 2.6 * t
    a, b = cos(phase) * 0.55, 0.15 + 0.26 * sin(phase)
    turn = np.float32([[cos(a), 0, -sin(a)], [0, 1, 0], [sin(a), 0, cos(a)]])
    bank = np.float32([[cos(b), -sin(b), 0], [sin(b), cos(b), 0], [0, 0, 1]])
    pitch = np.float32([[1, 0, 0], [0, 0.961, -0.276], [0, 0.276, 0.961]])
    rot = bank @ pitch @ turn
    origin = np.float32([w * (0.745 - 0.485 * t), h * (0.59 - 0.26 * t + 0.08 * sin(7 * t))])
    size = min(w, h) / (5.6 + 9 * t)
    plates = []
    lamps = []

    def project(points):
        v = np.asarray(points, dtype="f") @ rot.T
        q = origin + size * v[:, :2] / (1 + v[:, 2:] * 0.165)
        return float(v[:, 2].mean()), np.rint(q).astype("int32")

    def panel(points, color):
        z, v = project(points)
        plates.append((z, v, color))

    def body(x, y, z, r, length):
        def ring(at, radius):
            return [(x + radius * cos(i * pi / 4), y + radius * sin(i * pi / 4), at) for i in range(8)]

        prev = ring(z, r * 0.76)
        panel(prev, (18, 29, 41))
        for f, k, bright in (
            (0.10, 1.0, 0.53),
            (0.21, 1.0, 1.0),
            (0.27, 0.92, 0.38),
            (0.71, 0.86, 0.86),
            (0.85, 0.68, 0.43),
            (1.0, 0.18, 0.90),
        ):
            nxt = ring(z + f * length, r * k)
            for j in range(8):
                val = int(bright * (110 - 74 * sin((j + 0.5) * pi / 4)))
                panel([prev[j], prev[j - 1], nxt[j - 1], nxt[j]], (val, val + 8, val + 15))
            prev = nxt

    body(0, 0, -0.76, 0.166, 2.2)
    for side in (1, -1):
        for y, c in ((0.04, (10, 17, 25)), (-0.01, (116, 136, 146))):
            panel([(0, y, 0.88), (0.61 * side, y, -0.42), (0.68 * side, y, -0.9), (0, y, -0.48)], c)
        for i in range(5):
            x = (0.19 + 0.056 * i) * side
            panel(
                [
                    (x, -0.02, 0.29 - i * 0.107),
                    (x + 0.05 * side, -0.02, 0.18 - i * 0.107),
                    (x + 0.05 * side, -0.02, -0.54),
                    (x, -0.02, -0.53),
                ],
                (18, 42, 55),
            )
        body(0.53 * side, 0, -0.92, 0.109, 1.0)
        body(0.22 * side, 0.03, -0.98, 0.13, 1.6)
        panel(
            [
                (0.53 * side, 0, -0.28),
                (0.68 * side, -0.34, -0.98),
                (0.67 * side, -0.32, -1.17),
                (0.53 * side, 0, -0.83),
            ],
            (67, 90, 114),
        )
        for x, z in ((0.22, -1.0), (0.53, -0.94)):
            lamps.append(project([(x * side, 0.02, z)])[1][0])
    for _, v, c in sorted(plates, key=lambda o: -o[0]):
        cv.fillConvexPoly(im, v, c, cv.LINE_AA)
    from cosmos_orbita import brilho

    for x, y in lamps:
        brilho(im, x, y, int(size * 0.235), (92, 192, 246))
        cv.circle(im, (int(x), int(y)), max(1, int(size * 0.032)), (215, 255, 255), -1, cv.LINE_AA)


def preparar(p, w, h, cfg):
    kind = cfg["kind"]
    rng = np.random.default_rng(cfg["seed"] + 13)
    if kind in ("ponte", "limiar"):
        draw = _bridge(w, h, cfg)
    elif kind in ("astro", "aurora"):
        draw = _world(p, w, h, cfg)
    else:
        # Preserve the archive motion pass and add an independent viewpoint.
        from cosmos_render import movimento

        base = movimento(p, w, h)

        def draw(t):
            img = base(t)
            heading = 1 if kind == "partida" else -1
            img = _view(
                img,
                w,
                h,
                1.22 + heading * (0.14 - 0.28 * t),
                heading * (8.0 - 12 * t),
                0.045 * heading * (1.0 - t),
            )
            if kind == "partida":
                img = cv.convertScaleAbs(img, alpha=1.30)
            return img

    glass = _glass(w, h) if cfg["cockpit"] else None
    points = _stars(rng, w, h)

    def frame(t):
        image = draw(t)
        if glass:
            speed = 1.24 if kind == "ponte" else 0.65
            _drift(image, points, t * cfg["span"] + cfg["step"], speed)
            if kind in ("partida", "chegada"):
                _escort(image, 0.50 * t if kind == "partida" else 0.50 + 0.50 * t)
            indices, color = glass
            image.reshape(-1, 3)[indices] = color
        return image

    return frame


def planejar(plan, estilo, modo, efeitos, fixa, fontes):
    """Enable the flight treatment only on an explicitly requested point-of-view sequence."""
    import re

    from cosmos_catalogo import normal

    if estilo != "automatico" or modo != "automatico" or fixa or efeitos or fontes:
        return
    shots = plan["planos"]
    texts = [normal(p["texto"]) for p in shots]
    if not any(re.search(r"\b(cabine|cockpit|ponte de comando)\b", s) for s in texts):
        return
    if not any(p["motor"] == "tunel" for p in shots):
        return
    for i, p in enumerate(shots):
        text = texts[i]
        seed = p["semente"]
        start, end = i, i + 1
        glass = True
        kind = None
        if p["motor"] == "tunel":
            while start and shots[start - 1]["motor"] == "tunel":
                start -= 1
            while end < len(shots) and shots[end]["motor"] == "tunel":
                end += 1
            seed = shots[start]["semente"]
            kind = (
                "limiar"
                if end == start + 1 and re.search(r"\b(visto|vista|exterior|distant|view|seen)\b", text)
                else "ponte"
            )
        elif (
            p["motor"] == "nave_orbital"
            and p.get("mundo") == "terra"
            and re.search(r"\b(cabine|cockpit|ponte de comando)\b", text)
        ):
            kind = "astro"
        elif (
            p["motor"] == "globo"
            and p.get("mundo") == "exoplaneta"
            and 0 < float((p.get("exoplaneta") or {}).get("pl_rade") or 0) <= 1.65
        ):
            kind = "aurora" if re.search(r"\b(amanhecer|nascer|sunrise|dawn)\b", text) else "astro"
            glass = False
        elif (
            p["motor"] == "foto"
            and p["tema"] in ("via_lactea", "andromeda", "galaxia")
            and re.search(r"\b(cabine|cockpit|ponte de comando)\b", text)
        ):
            kind = (
                "partida"
                if re.search(r"\b(saindo|deixando|partindo|leaving|departing)\b", text)
                else "chegada"
            )
        if kind is None:
            continue
        count = p["quadros"]
        # Share one timeline for a run of tunnel shots, including unequal lengths.
        units = sum(s["quadros"] for s in shots[start:end])
        offset = sum(s["quadros"] for s in shots[start:i])
        factor = (end - start) / max(1, units - 1)
        p["viagem"] = {
            "kind": kind,
            "cockpit": glass,
            "seed": seed,
            "step": offset * factor,
            "span": (count - 1) * factor,
            "steps": end - start,
        }
        world = (p.get("exoplaneta") or {}).get("pl_name")
        if world:
            p["classe"] = world + "  /  Hipótese visual"
        elif p["motor"] == "nave_orbital":
            p["classe"] = "Terra  /  Simulação orbital"
        elif p["motor"] == "foto":
            p["classe"] = {"via_lactea": "Via Láctea", "galaxia": "Galáxia", "andromeda": "Andrômeda"}[
                p["tema"]
            ] + "  /  Simulação"
        else:
            p["classe"] = "Buraco de minhoca  /  Hipótese visual"
        p["avisos"].append(
            "Voo ilustrativo. A lente, a distância, o tempo e as superfícies imaginadas não são medições."
        )
