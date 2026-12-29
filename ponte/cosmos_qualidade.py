"""Stream low-resolution luma before compositing. Optional audited MLPs are advisory only."""

from functools import lru_cache
import json
import cv2 as cv
import numpy as np


def proxy(img):
    return cv.cvtColor(cv.resize(img, (160, 90), interpolation=cv.INTER_AREA), cv.COLOR_RGB2GRAY)


def features(frames):
    steps = []
    for a, b in zip(frames, frames[1:]):
        diff = cv.absdiff(a, b)
        points = cv.goodFeaturesToTrack(a, 75, 0.012, 5)
        scale, dx, dy, inliers, scatter = 0, 0, 0, 0, 0
        if points is not None and len(points) > 5:
            q, ok, _ = cv.calcOpticalFlowPyrLK(a, b, points, None, winSize=(15, 15), maxLevel=2)
            valid = ok[:, 0] != 0
            src = points[valid, 0]
            dst = q[valid, 0]
            if len(src) >= 5:
                M, mask = cv.estimateAffinePartial2D(
                    src, dst, method=cv.RANSAC, ransacReprojThreshold=1.4, maxIters=50
                )
                if M is not None:
                    scale = 100 * (np.hypot(*M[0, :2]) - 1)
                    dx, dy = M @ np.array([80.0, 45.0, 1.0]) - [80.0, 45.0]
                    inliers = mask.mean()
                    scatter = np.median(np.linalg.norm(dst - src, axis=1))
        lap = cv.Laplacian(b, cv.CV_32F)
        steps.append(
            [
                dx,
                dy,
                scale,
                inliers,
                scatter,
                diff.mean(),
                (diff > 4).mean(),
                np.log1p(lap.var()),
                b.mean(),
                b.std(),
            ]
        )
    z = np.asarray(steps)
    return np.concatenate([z.mean(0), z.std(0), np.abs(z).mean(0), np.abs(np.diff(z, axis=0)).mean(0)])


@lru_cache(maxsize=2)
def weights(path, stamp):
    if path.stat().st_size > 500000:
        raise ValueError("Invalid audit weights")
    data = json.loads(path.read_text("utf8"))
    if data["version"] != 1:
        raise ValueError("Unknown audit weights")
    return data["models"]


def classify(net, x):
    mu, sd, w, b, v, c = map(np.asarray, net["weights"])
    z = np.tanh(np.clip((x - mu) / sd, -4, 4) @ w + b) @ v + c
    probs = np.exp(z - z.max())
    return net["labels"][int(z.argmax())], float(probs.max() / probs.sum())


class Audit:
    def __init__(self, n):
        self.samples = []
        self.count = 0
        self.indices = set(range(max(0, (n - 10) // 2), max(0, (n - 10) // 2) + 10))
        self.previous = None
        self.same = 0
        self.longest = 0
        self.streak = 0
        self.delta = 0.0
        self.detail = 0.0

    def add(self, img):
        gray = proxy(img)
        if self.previous is not None:
            val = float(cv.absdiff(gray, self.previous).mean())
            self.streak = self.streak + 1 if val == 0 else 0
            self.longest = max(self.longest, self.streak)
            self.same += int(val == 0)
            self.delta += val
        if self.count in self.indices:
            self.samples.append(gray)
            self.detail += float(cv.Laplacian(gray, cv.CV_32F).var())
        self.previous = gray
        self.count += 1

    def report(self, p):
        from cosmos_catalogo import raiz

        if self.count != p["quadros"]:
            raise ValueError("COSMOS_QA: contagem de quadros inconsistente.")
        dynamic = p["motor"] == "cinema" or p.get("movimento")
        if dynamic and self.count > 2 and self.same == self.count - 1:
            raise ValueError("COSMOS_QA: plano congelado antes das legendas.")
        out = dict(
            quadros=self.count,
            iguais_na_amostra_160x90=self.same,
            maior_sequencia=self.longest,
            diferenca_media=round(self.delta / max(1, self.count - 1), 4),
            detalhe=round(self.detail / max(1, len(self.samples)), 3),
            revisar=[],
        )
        if self.longest > self.count * 0.32:
            out["revisar"].append("Pausa longa")
        if len(self.samples) == 10:
            try:
                path = raiz() / "cinema-v1" / "auditoria.json"
                models = weights(path, path.stat().st_mtime_ns)
                vec = features(self.samples)
                for key, net in models.items():
                    label, score = classify(net, vec)
                    out[key] = {
                        "janela": "10 quadros centrais",
                        "hipotese": label,
                        "score": round(score, 3),
                    }
                    if (
                        key == "qualidade"
                        and label != "controle"
                        and score >= 0.9
                        and (label != "pausa" or self.longest >= 3)
                    ):
                        out["revisar"].append("Indício experimental: " + label)
            except (OSError, ValueError, TypeError, KeyError, IndexError, cv.error):
                out["modelo"] = "indisponível"
        return out
