"""Fit two small advisory MLPs on source-disjoint clips with controlled transforms."""

from pathlib import Path
import json
import sys
import hashlib
import cv2 as cv
import numpy as np
from cosmos_qualidade import classify, features, proxy


def extract(path):
    cap = cv.VideoCapture(str(path))
    try:
        n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        ids = set(range(max(0, (n - 10) // 2), max(0, (n - 10) // 2) + 10))
        frames = []
        for j in range(max(ids) + 1):
            if not cap.grab():
                raise ValueError("decode")
            if j in ids:
                ok, img = cap.retrieve()
                if not ok:
                    raise ValueError("decode")
                frames.append(proxy(img[:, :, ::-1]))
        if len(frames) != 10:
            raise ValueError("clip too short")
        return frames
    finally:
        cap.release()


def variant(frames, label, rng):
    strength = rng.uniform(0.82, 1.21)
    sign = rng.choice([-1, 1])
    for i, src in enumerate(frames):
        dx = dy = 0
        z = 1.22
        if label == "lateral":
            dx = sign * (i - 4.5) * 2.8 * strength
        if label == "vertical":
            dy = sign * (i - 4.5) * 1.75 * strength
        if label == "aproximacao":
            z += 0.046 * i * strength
        if label == "afastamento":
            z += 0.046 * (9 - i) * strength
        if label == "tremor":
            dx = 5 * strength * (-1) ** i
            dy = rng.uniform(-3, 3)
        if label == "pausa" and 1 < i < 8:
            src = frames[1]
        M = cv.getRotationMatrix2D((80, 45), 0, z)
        M[:, 2] += [dx, dy]
        y = cv.warpAffine(src, M, (160, 90), borderMode=cv.BORDER_REFLECT)
        if label == "desfoque":
            y = cv.GaussianBlur(y, (0, 0), strength * 2.55)
        if label == "cintilacao":
            y = cv.convertScaleAbs(y, alpha=0.45 if i % 2 else 1.42, beta=(i % 2) * 24)
        yield y


def fit(x, y, labels):
    mu = x.mean(0)
    sd = np.maximum(1.0e-5, x.std(0))
    x = np.clip((x - mu) / sd, -4, 4)
    rng = np.random.default_rng(36)
    w = rng.normal(0, 0.16, (x.shape[1], 32))
    b = np.zeros(32)
    v = rng.normal(0, 0.16, (32, len(labels)))
    c = np.zeros(len(labels))
    target = np.eye(len(labels))[y]
    for _ in range(1050):
        h = np.tanh(x @ w + b)
        z = h @ v + c
        a = np.exp(z - z.max(axis=1, keepdims=True))
        e = (a / a.sum(axis=1, keepdims=True) - target) / len(y)
        g = (e @ v.T) * (1 - h * h)
        w -= 0.14 * (x.T @ g + 0.0006 * w)
        b -= 0.14 * g.sum(0)
        v -= 0.14 * (h.T @ e + 0.0006 * v)
        c -= 0.14 * e.sum(0)
    return dict(labels=labels, weights=[z.tolist() for z in (mu, sd, w, b, v, c)])


def run(studies, output):
    cv.setNumThreads(1)
    rows = json.loads((studies / "estudos.json").read_text("utf8"))
    labels = {
        "camera": ["controle", "lateral", "vertical", "aproximacao", "afastamento"],
        "qualidade": ["controle", "pausa", "tremor", "cintilacao", "desfoque"],
    }
    split = sorted({r["familia"] for r in rows})
    if len(split) < 6:
        raise ValueError("At least six independent families needed")
    test = set(split[::4])
    feats = []
    targets = []
    family = []
    rng = np.random.default_rng(87)
    for row in rows:
        file = (studies / "clipes" / row["arquivo"]).resolve(strict=True)
        if (
            file.parent != (studies / "clipes").resolve()
            or hashlib.sha256(file.read_bytes()).hexdigest() != row["sha256"]
        ):
            raise ValueError(file.name)
        sample = extract(file)
        for category in labels.values():
            for label in category:
                feats.append(features(list(variant(sample, label, rng))))
                targets.append(label)
                family.append(row["familia"])
    out = dict(
        version=1,
        models={},
        evaluation={},
        sources=len(rows),
        augmented=len(feats),
        held_out_families=len(test),
        families=len(split),
    )
    for key, options in labels.items():
        inds = [
            i
            for i, k in enumerate(targets)
            if k in options and (k != "controle" or i % 10 == (0 if key == "camera" else 5))
        ]
        x = np.asarray(feats)[inds]
        y = np.array([options.index(targets[i]) for i in inds])
        hold = np.array([family[i] in test for i in inds])
        net = fit(x[~hold], y[~hold], options)
        matrix = np.zeros((len(options), len(options)), int)
        for u, v in zip(x[hold], y[hold]):
            matrix[v, options.index(classify(net, u)[0])] += 1
        out["evaluation"][key] = dict(
            correct=int(matrix.trace()),
            total=int(matrix.sum()),
            confusion=matrix.tolist(),
            classes=options,
        )
        if (
            matrix.trace() >= 0.80 * matrix.sum()
            and matrix[0, 0] >= 0.8 * matrix[0].sum()
            and np.min(np.diag(matrix) / matrix.sum(1)) >= 0.6
        ):
            out["models"][key] = net
    print(out["evaluation"], list(out["models"]))
    with output.open("x", encoding="utf8") as f:
        json.dump(out, f, allow_nan=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
