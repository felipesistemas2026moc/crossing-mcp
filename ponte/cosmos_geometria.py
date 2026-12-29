"""Small perspective renderer for articulated solids. Camera looks in the +Z direction."""

from math import cos, sin, pi
import cv2 as cv
import numpy as np
from cosmos_orbita import rgb, brilho

AXES = {
    "perfil": (1.44, 0.05),
    "topo": (0.12, 1.29),
    "baixo": (-0.18, -0.89),
    "tras": (pi, 0.09),
    "frente": (0, 0),
    "tres_quartos": (-0.55, 0.36),
}


def rotate(a, b):
    return np.array(
        [
            [cos(a), 0, sin(a)],
            [-sin(a) * sin(b), cos(b), cos(a) * sin(b)],
            [-sin(a) * cos(b), -sin(b), cos(a) * cos(b)],
        ]
    )


def ramp(a, b, t):
    f = max(0, min(1, (t - a) / (b - a)))
    return f * f * (3 - 2 * f)


class Mesh:
    def __init__(self, img, x, y, r, a, b):
        self.img = img
        self.o = np.array((x, y))
        self.r = r
        self.mat = rotate(a, b)
        self.faces = []

    def screen(self, xyz):
        v = np.asarray(xyz) @ self.mat.T
        return self.o + self.r * v[..., :2] * np.array([1, -1]) / (1 + v[..., 2:3] * 0.115)

    def face(self, pts, c, gloss=0.24):
        v = np.asarray(pts) @ self.mat.T
        n = np.cross(v[1] - v[0], v[2] - v[0])
        n = n / max(np.linalg.norm(n), 1e-6)
        if n[2] > 0:
            n = -n
        light = max(0, n @ [-0.53, 0.72, -0.44])
        sheen = max(0, n @ [-0.31, 0.42, -0.85]) ** 18
        shade = rgb(
            np.array(c) * (0.31 + 0.91 * light)
            + np.array([75.0, 112.0, 155.0]) * max(0, n[0]) * 0.39
            + 235 * gloss * sheen
        )
        self.faces.append((v[:, 2].mean(), np.int32(self.screen(pts).round()), shade.tolist()))

    def block(self, o, sz, color, rot=0):
        points = (
            np.array(
                [
                    [-1, -1, -1],
                    [1, -1, -1],
                    [1, 1, -1],
                    [-1, 1, -1],
                    [-1, -1, 1],
                    [1, -1, 1],
                    [1, 1, 1],
                    [-1, 1, 1],
                ]
            )
            * np.array(sz)
            / 2
            @ rotate(rot, 0).T
            + o
        )
        for ids in [[0, 1, 2, 3], [4, 5, 6, 7], [1, 5, 6, 2], [0, 4, 7, 3], [2, 6, 7, 3], [0, 4, 5, 1]]:
            self.face(points[ids], color)

    def barrel(self, x, y, z, r, s, length, c, n=12):
        def ring(Y, R):
            return np.array(
                [(x + R * cos(i * 2 * pi / n), Y, z + R * sin(i * 2 * pi / n)) for i in range(n)]
            )

        aa = ring(y, r)
        bb = ring(y + length, s)
        if r:
            self.face(aa, c)
        if s:
            self.face(bb, c)
        for j in range(n):
            self.face([aa[j - 1], aa[j], bb[j], bb[j - 1]], c)

    def draw(self):
        for _, pts, color in sorted(self.faces, key=lambda f: -f[0]):
            cv.fillConvexPoly(self.img, pts, color, cv.LINE_AA)
            cv.polylines(self.img, [pts], True, [round(i * 0.73) for i in color], 1, cv.LINE_AA)


steel = (168, 186, 207)
gold = (249, 167, 51)
dark = (46, 58, 80)


def ship(img, x, y, r, a, b, kind, t):
    m = Mesh(img, x, y, r, a, b)
    if kind == "desdobrar":
        opened = 0.18 + 0.82 * ramp(0.02, 0.52, t)
        for k in range(5):
            m.face(
                [
                    (j * opened, -0.59 - k * 0.053, z * opened)
                    for j, z in [
                        (-1.61, 0),
                        (-0.7, 1.12),
                        (0.7, 1.12),
                        (1.61, 0),
                        (0.62, -1.38),
                        (-0.62, -1.38),
                    ]
                ],
                (148 + 17 * k, 161 + 11 * k, 205 + 8 * k),
                0.95,
            )
        m.block((0, -0.44, 0.13), (0.42, 0.47, 0.33), steel)
        phi = 1.38 * (1 - ramp(0.43, 0.94, t))
        for col in range(-2, 3):
            for row in range(-2, 3):
                if (row, col) == (0, 0) or abs(col + row) > 2:
                    continue
                xx = col * 0.322
                yy = 0.43 + (row + col * 0.5) * 0.368
                hinge = 0.477 * np.sign(col)

                def fold(u, v):
                    if abs(col) == 2:
                        return [hinge + (u - hinge) * cos(phi), v, 0.16 + abs(u - hinge) * sin(phi)]
                    return [u, v, 0.16]

                m.face(
                    [fold(xx + 0.205 * cos(i * pi / 3), yy + 0.205 * sin(i * pi / 3)) for i in range(6)],
                    (249, 185 + (col + row) * 8, 73),
                    0.92,
                )
        m.draw()
        for pt in ((0, 1.08, 0.15), (0.58, 0.02, 0.15), (-0.58, 0.02, 0.15)):
            cv.line(
                img,
                tuple(np.int32(m.screen(pt))),
                tuple(np.int32(m.screen((0, 0.43, -0.84)))),
                steel,
                max(1, int(0.019 * r)),
                cv.LINE_AA,
            )
        cv.circle(
            img,
            tuple(np.int32(m.screen((0, 0.43, -0.84)))),
            max(1, int(0.071 * r)),
            dark,
            -1,
            cv.LINE_AA,
        )
        return
    if kind == "decolagem":
        m.barrel(0, -0.9, 0, 0.145, 0.145, 1.55, steel)
        m.barrel(0, 0.65, 0, 0.145, 0.001, 0.37, (243, 244, 241))
        for k in [-0.75, 0.21, 0.5]:
            m.barrel(0, k, 0, 0.148, 0.148, 0.07, dark)
        for j in [-0.205, 0.205]:
            m.barrel(j, -0.94, 0, 0.063, 0.062, 0.84, (217, 138, 67))
            m.barrel(j, -0.1, 0, 0.063, 0.003, 0.17, steel)
        m.draw()
        coord = lambda k: tuple(np.int32(m.screen((0, k, 0))))
        length = 0.07 + (0.95 + 0.09 * sin(t * 164)) * ramp(0.01, 0.2, t)
        for f, col in [(1, (255, 129, 43)), (0.74, (255, 220, 122)), (0.42, (255, 255, 246))]:
            cv.fillConvexPoly(
                img,
                np.int32(
                    [
                        m.screen((-0.15 * f, -0.91, 0)),
                        m.screen((0.15 * f, -0.91, 0)),
                        coord(-0.91 - length * f),
                    ]
                ),
                col,
                cv.LINE_AA,
            )
        brilho(img, *coord(-1), r * 0.59, (250, 146, 66))
        return
    if kind == "aterrissagem":
        m.barrel(0, -0.21, 0, 0.46, 0.46, 0.32, gold, 8)
        m.barrel(0, 0.11, 0, 0.39, 0.28, 0.39, steel, 8)
        m.block((0, 0.29, -0.35), (0.38, 0.15, 0.03), dark)
        m.block((0.14, 0.65, 0), (0.018, 0.4, 0.018), steel)
        for i in range(4):
            q = i * pi * 0.5 + 0.68
            foot = (
                0.74 * sin(q),
                -0.64 + 0.047 * np.exp(-max(t - 0.77, 0) * 28) * sin(max(t - 0.77, 0) * 65),
                0.74 * cos(q),
            )
            m.barrel(*foot, 0.122, 0.053, 0.06, steel, 8)
            for dy in (-0.17, 0.07):
                cv.line(
                    img,
                    tuple(np.int32(m.screen(foot))),
                    tuple(np.int32(m.screen((foot[0] * 0.44, dy, foot[2] * 0.44)))),
                    gold,
                    max(1, int(0.039 * r)),
                    cv.LINE_AA,
                )
        m.draw()
        if t < 0.77:
            brilho(img, x, y + 0.38 * r, 0.47 * r, (255, 170, 75))
        return
    m.block((0, 0, 0), (0.67, 0.51, 0.66), gold)
    m.block((0, 0, -0.34), (0.57, 0.39, 0.062), dark)
    m.barrel(0, 0.252, 0, 0.14, 0.37, 0.21, steel)
    m.block((0, 0.53, 0), (0.024, 0.29, 0.024), gold)
    for side in (-1, 1):
        m.block((0.47 * side, 0, 0), (0.38, 0.056, 0.055), steel)
        for j in range(5):
            m.block(((0.67 + j * 0.225) * side, 0, 0), (0.216, 0.55, 0.037), (48, 101 + 9 * j, 209))
    m.draw()
