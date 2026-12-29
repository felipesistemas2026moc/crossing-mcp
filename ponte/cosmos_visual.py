"""Out-of-sample validation for the local science archive. No title or filename features."""

import numpy as np


def normalizar(v):
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-7)


def softmax(z):
    w = np.exp(z - z.max(axis=1, keepdims=True))
    return w / np.maximum(w.sum(axis=1, keepdims=True), 1e-8)


def ajustar(x, y, texto):
    """Balanced multinomial residuals on CLIP prompts plus a local RBF classifier."""
    n = len(x)
    mu = x.mean(0)
    a = x - mu
    prior = np.log((y.sum(axis=0) + 0.2) / n)
    # A missing prompt must not be treated as an unrelated zero-similarity class.
    text = texto.astype("f", copy=True)
    known = np.linalg.norm(text, axis=0) > 1e-7
    if known.any():
        text[:, ~known] = text[:, known].mean(axis=1, keepdims=True)
    w = np.zeros_like(text)
    v = w.copy()
    fixed = 100 * (x @ text) + prior
    # Shrink the step for large libraries and highly repetitive inputs.
    direction = a[np.argmax(np.linalg.norm(a, axis=1))]
    for _ in range(8):
        z = a.T @ (a @ direction)
        direction = z / max(float(np.linalg.norm(z)), 1e-7)
    step = min(0.32, 8.0 / max(float(np.dot(z, direction)), 1.0))
    for j in range(95):
        residual = softmax(a @ v + fixed) - y
        update = v - step * (a.T @ residual + 0.01 * v)
        v = update + (update - w) * (j / (j + 3))
        w = update
    # Bound the dense solve. Keep a deterministic stratified set of exemplars.
    if n > 3072:
        classes = y.argmax(1)
        ids = np.concatenate([np.flatnonzero(classes == i) for i in range(y.shape[1])])
        ids = ids[np.linspace(0, n - 1, 3072, dtype=int)]
        x, y = x[ids], y[ids]
    gram = np.exp(4 * (x @ x.T - 1))
    gram.flat[:: len(x) + 1] += 0.25
    return dict(pesos=w + 200 * text, vies=0.6 * prior - mu @ w, centros=x, local=np.linalg.solve(gram, y))


def prever(x, modelo):
    out = x @ modelo["pesos"] + modelo["vies"]
    for i in range(0, len(x), 256):
        kernel = np.exp(4 * (x[i : i + 256] @ modelo["centros"].T - 1))
        out[i : i + 256] += 10 * (kernel @ modelo["local"])
    return softmax(out / 3)


def confianca(scores):
    """A routing threshold, not an estimate of the probability of correctness."""
    if scores.shape[1] < 2:
        return np.zeros(len(scores), bool)
    top = np.partition(scores, -2, axis=1)[:, -2:]
    return (top[:, 1] - top[:, 0]) >= 0.65


def cobertura(rows, meta, temas=(), minimo=0):
    """Count independent groups. Views, repeated files and video frames add no votes."""
    valid, keys, _, _ = grupos(rows, meta)
    seen = {k: set() for k in temas}
    hashes = set()
    for row, key, eligible in zip(rows, keys, valid, strict=True):
        if not eligible or row["sha"] in hashes:
            continue
        hashes.add(row["sha"])
        seen.setdefault(row["tema"], set()).add(key)
    totals = {k: len(v) for k, v in sorted(seen.items())}
    missing = {k: v for k, v in totals.items() if v < minimo}
    if missing or minimo < 0:
        raise ValueError(f"COSMOS_COBERTURA: minimum {minimo}, insufficient independent examples {missing}")
    return totals


def avaliar(y, scores, labels, grupos, confiavel):
    """Report coverage, top-k and per-topic recall, including rejected predictions."""
    order = np.argsort(-scores, axis=1, kind="stable")
    hit = order[:, 0] == y
    near = (order[:, :3] == y[:, None]).any(axis=1)

    def contar(mask):
        return dict(total=int(mask.sum()), acertos=int(hit[mask].sum()), top3=int(near[mask].sum()))

    per_label = {k: contar(y == j) for j, k in enumerate(labels) if (y == j).any()}
    report = {k: contar(mask) for k, mask in grupos.items()}
    report.update(
        confiaveis=contar(confiavel),
        por_tema=per_label,
        media_por_tema=round(
            sum(d["acertos"] / d["total"] for d in per_label.values()) / max(1, len(per_label)), 5
        ),
    )
    return report


def grupos(rows, meta):
    # Keep siblings together. A film is represented by exactly one sample.
    from collections import Counter

    valid = np.array(
        [
            r["classe"] != "textura" and r["status"] in ("revisado", "validado_auto", "referencia_visual")
            for r in rows
        ],
        dtype=bool,
    )
    keys = [m.get("phash", r["sha"]) for r, m in zip(rows, meta)]
    split = np.array([int(g[:16], 16) % 5 for g in keys])
    counts = Counter(r["tema"] for i, r in enumerate(rows) if valid[i])
    masks = dict(
        raros=np.array([counts[r["tema"]] <= 5 for r in rows], dtype=bool),
        unicos=np.array([counts[r["tema"]] == 1 for r in rows], dtype=bool),
        filmagens=np.array([r["classe"] == "filmagem" for r in rows], dtype=bool),
        revisados=np.array([r["status"] == "revisado" for r in rows], dtype=bool),
        referencias=np.array([r["status"] == "referencia_visual" for r in rows], dtype=bool),
        acervo=np.array([r["status"] != "referencia_visual" for r in rows], dtype=bool),
        triagem=np.array([r["status"] == "validado_auto" for r in rows], dtype=bool),
    )
    return valid, keys, split, masks


def descrever(scores, labels, revisao, original):
    """The source topic always stays unchanged. A suggestion cannot grant approval."""
    best = np.argsort(-scores, kind="stable")[:3]
    return dict(
        sugestoes=[labels[j] for j in best],
        margem=round(float(scores[best[0]] - scores[best[1]]), 5) if len(best) > 1 else 0.0,
        revisar=bool(revisao or labels[best[0]] != original),
        motivo=(
            "divergencia" if labels[best[0]] != original else ("incerteza" if revisao else "concordancia")
        ),
    )
