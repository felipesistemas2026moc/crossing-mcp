"""Illustrative optics, ejecta and matter. No GR or hydrodynamics solver."""

from math import sin, cos, pi
import cv2 as cv
import numpy as np
from cosmos_orbita import rgb, brilho
from cosmos_geometria import ramp


def preparar(p, w, h, bg, maps, rng):
    from cosmos_cena3d import globe, rock_face

    d = p["direcao"]
    mode = d["cena"]
    if mode in ("interferometro", "bancada", "chip", "molecula3d", "bose", "camara", "fusao"):
        from cosmos_experimentos import bancada

        return bancada(p, w, h, bg, rng)
    m = min(w, h)
    y, x = np.mgrid[:h, :w].astype("f")
    x = (x - w * 0.5) / m
    y = (y - h * 0.5) / m
    grains = rng.random((4700, 5)).astype("f")
    phi = grains[:, 0] * 2 * pi
    z = grains[:, 1] * 2 - 1
    radial = np.sqrt(1 - z * z)
    dust = rng.standard_normal((480, 960), dtype=np.float32)
    dust = cv.GaussianBlur(dust, (15, 3), 3.0, 0.75)
    cool = np.float32([71, 156, 255])
    flame = np.float32([255, 149, 62])

    def frame(t):
        img = bg.copy()
        if mode == "curvatura":
            u = x + 0.19 * cos(2 * t + 0.41)
            r = np.sqrt(u * u + y * y + 0.001)
            field = 1 - 0.018 / (r * r + 0.008)
            img = cv.remap(
                img,
                m * u * (field - 1) + x * m + w * 0.5,
                m * y * field + h * 0.5,
                cv.INTER_LINEAR,
                borderMode=cv.BORDER_REFLECT,
            )
            offsets = np.linspace(-1.7, 1.7, 145)
            for side in (0, 1):
                for coord in np.linspace(-1.4, 1.4, 41):
                    xx, zz = (offsets, np.full_like(offsets, coord))[:: 1 if not side else -1]
                    pos = xx + 0.19 * cos(2 * t + 0.41)
                    drop = 0.208 / np.sqrt(1 + 28 * (pos**2 + zz**2))
                    pts = np.int32(
                        np.stack([w * 0.5 + m * xx, h * 0.48 + m * (drop + 0.31 * zz)], axis=1)
                    )
                    cv.polylines(img, [pts], False, (31, 106, 159), 1, cv.LINE_AA)
            brilho(img, w * 0.5 - 0.19 * cos(2 * t + 0.41) * m, h * 0.46, 0.225 * m, (615, 340, 139))
            return img
        if mode == "fotosfera":
            yy = y + 0.133 - x * x * 0.51
            plasma = np.zeros_like(y)
            for i, k in enumerate((69, 181, 340, 783)):
                a = x * k + t * k * 0.26 + 2 * np.sin(y * 19 + 3 * t)
                b = np.sqrt(np.maximum(0, yy)) * k + 2.8 * np.cos(x * 18 + 4 * t)
                plasma += cv.remap(dust, a, b, cv.INTER_LINEAR, borderMode=cv.BORDER_WRAP) / (
                    1 + 0.32 * i
                )
            glow = np.exp(-np.abs(yy) * 12)
            star = np.clip(0.80 + plasma * 0.87, 0.16, 1.9) * (yy > 0)
            img = rgb(
                img
                + star[..., None] * np.float32([246, 109, 27])
                + glow[..., None] * np.float32([132, 56, 11])
            )
            for n in range(39):
                a = np.linspace(0.04, pi, 80)
                u = 0.06 + 0.17 * np.cos(a) - 0.26 * t + 0.018 * sin(n * 0.78 + 5 * t)
                v = (
                    -0.13
                    + 0.51 * u * u
                    - (0.14 + 0.04 * sin(4 * t + n)) * (0.76 + 0.22 * sin(1.6 * n)) * np.sin(a)
                )
                path = np.int32(np.stack([w * 0.5 + m * u, h * 0.5 + m * v], axis=-1))
                cv.polylines(img, [path], False, (255, 83 + n * 3, 32), 1, cv.LINE_AA)
                brilho(img, *path[int(79 * ((n * 0.17 + t) % 1))], m * 0.028, (126, 76, 33))
            return img
        if mode == "lente":
            tilt = {"perfil": 0.095, "topo": 0.94, "baixo": -0.45}.get(
                d["camera"], 0.26 + 0.39 * ramp(0.03, 0.95, t)
            )
            u = x + 0.025 * sin(t * 3)
            v = y - 0.018 * cos(t * 2)
            r = np.sqrt(u * u + v * v) + 1e-5
            impact = 0.123
            # Bend the background and project two images of the far side of the disk.
            bend = 1 - (impact / r) ** 2
            img = cv.remap(
                bg,
                w * 0.5 + m * u * bend,
                h * 0.5 + m * v * bend,
                cv.INTER_LINEAR,
                borderMode=cv.BORDER_REFLECT,
            )
            field = img.astype("f")
            for sign in (1, -1):
                arc = np.exp(-((u / 0.31) ** 2)) * (0.206 - 0.17 * abs(tilt)) * sign
                perp = (v + arc) / tilt
                rho = np.hypot(u, perp)
                angle = np.arctan2(perp, u)
                omega = (0.21 / np.maximum(rho, 0.155)) ** 1.5
                fleck = cv.remap(
                    dust,
                    (angle - t * omega * 5) * (960 / (2 * pi)),
                    rho * 892,
                    cv.INTER_LINEAR,
                    borderMode=cv.BORDER_WRAP,
                )
                emission = np.clip(
                    1.07 + fleck * 1.48 + 0.114 * np.sin(419 * rho + angle * 3 - t * omega * 8),
                    0.05,
                    2.1,
                )
                disk = (
                    emission
                    * np.clip((rho - 0.145) * 93, 0, 1)
                    * np.exp(-5.3 * np.maximum(rho - 0.17, 0))
                    * np.clip(1.12 - u * 1.6, 0.3, 2)
                )
                disk *= np.clip(0.52 - sign * perp * 6, 0, 1)
                field += disk[..., None] * flame
            field *= np.clip((r - impact) * 400, 0, 1)[..., None]
            field += np.exp(-np.abs(r - impact) * 170)[..., None] * np.float32([255, 229, 160])
            if d["jatos"]:
                field += (
                    np.exp(-((u / (0.01 + 0.15 * np.abs(v))) ** 2))
                    * np.clip((np.abs(v) - 0.15) * 9, 0, 1)
                )[..., None] * cool
            return rgb(field)
        if mode == "geiser":
            ice = np.float32([148, 193, 224])
            border = 0.245 + 0.037 * np.sin(17 * x) + 0.014 * np.cos(52 * x)
            ground = y > border
            img[ground] = rgb(ice * (0.38 + 0.13 * np.cos(88 * y[ground] + 39 * x[ground]))[:, None])
            for k in range(4):
                center = (k - 1.5) * 0.167
                level = 0.25 + 0.037 * sin(17 * center) + 0.014 * cos(52 * center)
                dy = level - y
                plume = np.exp(-(((x - center - 0.074 * dy) / (0.014 + 0.145 * abs(dy))) ** 2))
                plume *= (
                    np.exp(-4 * np.maximum(0, dy))
                    * (dy > 0)
                    * (0.87 + 0.13 * np.sin(dy * 59 - 18 * t + k))
                )
                img = rgb(img + plume[..., None] * ice)
            age = (grains[:, 3] + t * 1.54) % 1
            xx = (np.floor(4 * grains[:, 0]) - 1.5) * 0.167
            return particles(
                img,
                xx + (grains[:, 1] - 0.5) * age * 0.31,
                0.25
                + 0.037 * np.sin(17 * xx)
                + 0.014 * np.cos(52 * xx)
                - age * (0.98 - 0.5 * age) * grains[:, 2],
                (1 - age) * grains[:, 4],
                ice,
            )
        if mode == "viagem":
            a = phi * 0.26 + np.floor(grains[:, 1] * 4) * pi / 2 + 6 * grains[:, 3]
            r = 0.31 + grains[:, 3] * 1.1
            u = r * np.cos(a) - 0.42 * t
            depth = r * np.sin(a) + 1.73 - 2 * t
            v = z * (0.06 + 0.32 * grains[:, 4] ** 4) + 0.09 * u
            mask = depth > 0.038
            col = grains[:, 2] ** 2 / (0.64 + np.abs(depth))
            img = particles(
                img, u[mask] / depth[mask], v[mask] / depth[mask], col[mask], np.float32([243, 219, 195])
            )
            brilho(img, w * 0.5 - 0.31 * w * t, h * 0.47, m * 0.39, (162, 111, 77))
            return cv.addWeighted(img, 1, cv.GaussianBlur(img, (0, 0), max(1, m * 0.02)), 0.83, 0)
        moment = 0.34 if mode == "remanescente" else 0.57
        f = min(1, t / moment)
        age = max(0, (t - moment) / (1 - moment))
        if mode == "binario" and t <= moment:
            angle = 4 * f + 6 * f**3
            for s in [-1, 1]:
                r = 0.31 * (1 - f) + 0.017
                for i in range(35):
                    a = angle - i * 0.029
                    pt = (int(w * 0.5 + s * m * r * cos(a)), int(h * 0.5 + s * m * r * sin(a) * 0.51))
                    cv.circle(
                        img, pt, max(1, int(0.021 * m * (1 - i / 35))), (104, 181, 255), -1, cv.LINE_AA
                    )
                brilho(
                    img,
                    w * 0.5 + s * m * r * cos(angle),
                    h * 0.5 + s * m * r * sin(angle) * 0.51,
                    0.19 * m,
                    (195, 243, 255),
                )
        elif mode == "remanescente" and t < moment:
            radius = 0.117 - 0.08 * f**3
            r = np.hypot(x, y)
            core = np.exp(-np.maximum(0, r - radius) * 41) * (
                1.3 + 0.11 * np.cos(x * 350 - t * 7) * np.cos(y * 170 + t * 4)
            )
            img = rgb(img + core[..., None] * flame)
        elif mode in ("impacto", "planetas"):
            for sign, label in [(-1, "terra"), (1, "marte")]:
                r = m * (0.163 if sign == -1 else 0.099)
                xx = w * 0.5 + sign * (r + m * (0.34 * (1 - f) - 0.12 * age))
                yy = h * 0.47 + 0.072 * sign * m * (1 - f)
                size = max(0.001, r * (1 - age**0.75 * 0.94))
                if mode == "planetas":
                    globe(img, maps, label, xx, yy, size, t)
                else:
                    rock_face(img, xx, yy, size, sign * t * 1.8, 185)
            if mode == "planetas":
                globe(img, maps, "lua", w * 0.46, 3.23 * h, 2.36 * h, 0.08 * t)
        flash = np.exp(-abs(t - moment) * 29)
        brilho(img, w * 0.5, h * 0.5, m * 0.74, (255 * flash, 210 * flash, 155 * flash))
        if age <= 0:
            return img
        rr = age**0.73
        # Advect filaments in a non-spherical shell. Project near and far debris separately.
        u = x - 0.024 * age
        v = y * 1.16
        r = np.hypot(u, v)
        angle = np.arctan2(v, u)
        shaped = r * (
            1
            + 0.134 * np.cos(3 * angle)
            + 0.037 * np.cos(angle * 11 + age * 3)
            + 0.02 * np.sin(28 * angle)
        )
        bands = cv.remap(
            dust,
            angle * 960 / (2 * pi),
            shaped * 480 / (0.14 + rr),
            cv.INTER_CUBIC,
            borderMode=cv.BORDER_WRAP,
        )
        shock = np.exp(-np.abs(shaped + 0.044 * rr * bands - 0.456 * rr) * 73)
        emission = np.exp(-np.abs(shaped - 0.349 * rr) * 21) * np.maximum(0, bands + 0.07) * 2.2
        if mode == "binario":
            jet = np.exp(-np.abs(u - 0.22 * v) * 58) * np.exp(-np.maximum(0, np.abs(v) - rr) * 31)
            img = rgb(
                img
                + jet[..., None] * cool
                + shock[..., None] * flame * 0.24
                + emission[..., None] * cool
            )
        elif mode == "remanescente":
            img = rgb(img + shock[..., None] * cool * 0.62 + emission[..., None] * flame)
        else:
            debris = np.exp(-5 * (u * u + v * v) / (0.0005 + rr**2)) * (0.67 + 0.64 * bands)
            img = rgb(img + debris[..., None] * flame * 0.6)
        dist = rr * (0.17 + 0.51 * grains[:, 4]) * (1 + 0.176 * np.cos(phi * 3))
        radius = radial * dist / (1 + 0.61 * z * dist)
        stretch = {"binario": 0.33, "impacto": 1.31, "planetas": 1.1}.get(mode, 0.86)
        img = particles(
            img,
            radius * np.cos(phi),
            radius * np.sin(phi) * stretch,
            (1 - 0.7 * age) * grains[:, 2],
            cool if mode == "binario" else flame,
        )
        if mode in ("impacto", "planetas"):
            for i in range(64):
                rock_face(
                    img,
                    w * 0.5 + m * radius[i] * cos(phi[i]),
                    h * 0.5 + m * stretch * radius[i] * sin(phi[i]),
                    m * 0.023 * grains[i, 4],
                    phi[i] + age * 4,
                    202,
                )
        brilho(img, w * 0.5, h * 0.5, m * 0.43, (208 * (1 - age), 173 * (1 - age), 144 * (1 - age)))
        return img

    return frame


def particles(img, x, y, energy, tint):
    h, w = img.shape[:2]
    u = (w * 0.5 + min(h, w) * x).astype("i")
    v = (h * 0.5 + min(h, w) * y).astype("i")
    good = (u >= 0) & (u < w) & (v >= 0) & (v < h)
    layer = np.zeros((h, w), "f")
    np.add.at(layer, (v[good], u[good]), energy[good])
    layer += 3 * cv.GaussianBlur(layer, (7, 7), 1.3)
    return rgb(img + layer[..., None] * tint)
