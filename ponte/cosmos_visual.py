"""Out-of-sample validation for the local science archive. No title or filename features."""

import numpy as np

DEFAULT_CENTERS = 3072
MAX_CENTERS = 5120


def normalizar(v):
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-7)


def softmax(z):
    w = np.exp(z - z.max(axis=1, keepdims=True))
    return w / np.maximum(w.sum(axis=1, keepdims=True), 1e-8)


def preparar_siglip2(arquivo):
    """Use a local ONNX vision tower. This never downloads or executes model code."""
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    opts.inter_op_num_threads = 1
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    sess = ort.InferenceSession(str(arquivo), sess_options=opts, providers=["CPUExecutionProvider"])
    if [i.name for i in sess.get_inputs()] != ["pixel_values"] or "pooler_output" not in [
        o.name for o in sess.get_outputs()
    ]:
        raise ValueError("COSMOS_SIGLIP: expected pixel_values and pooler_output")
    return sess


def amostra_siglip(sess, path, filmagem=False):
    """Each clip produces exactly one descriptor, matching the CLIP timestamps."""
    import cv2 as cv
    from PIL import Image, ImageOps

    def frames():
        if filmagem:
            cap = cv.VideoCapture(str(path))
            try:
                n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
                if not 0 < n <= 100000:
                    raise ValueError("COSMOS_SIGLIP: invalid film")
                targets = set(np.linspace(0, n - 1, min(n, 8), dtype=int))
                for i in range(n):
                    if not cap.grab():
                        raise ValueError("COSMOS_SIGLIP: unreadable frame")
                    if i in targets:
                        ok, frame = cap.retrieve()
                        if not ok:
                            raise ValueError("COSMOS_SIGLIP: decode error")
                        yield Image.fromarray(frame[:, :, ::-1])
            finally:
                cap.release()
        else:
            with Image.open(path, formats=["JPEG", "PNG"]) as im:
                if im.width * im.height > 48_000_000:
                    raise ValueError("COSMOS_SIGLIP: dimensions")
                im.draft("RGB", (448, 448))
                im.thumbnail((768, 768))
                photo = ImageOps.exif_transpose(im)
                if "A" in photo.getbands() or "transparency" in photo.info:
                    photo = Image.alpha_composite(
                        Image.new("RGBA", photo.size, "white"), photo.convert("RGBA")
                    )
                yield photo.convert("RGB")

    vectors = []
    for img in frames():
        pix = np.asarray(img.resize((224, 224), Image.Resampling.BILINEAR), dtype="f") / 127.5 - 1
        batch = np.ascontiguousarray(pix.transpose(2, 0, 1)[None])
        v = sess.run(["pooler_output"], {"pixel_values": batch})[0]
        if v.shape != (1, 768) or not np.isfinite(v).all() or np.linalg.norm(v) < 1e-7:
            raise ValueError("COSMOS_SIGLIP: invalid descriptor")
        vectors.append(normalizar(v)[0])
    return normalizar(np.mean(vectors, axis=0, keepdims=True))[0]


def combinar(features, text, siglip):
    """Add visual features while keeping the text prior in the original CLIP space."""
    if siglip is None:
        return features, text
    if siglip.shape != (len(features), 768) or not np.isfinite(siglip).all():
        raise ValueError("COSMOS_SIGLIP: incompatible matrix")
    combined = np.hstack((np.float32(0.7**0.5) * features, np.float32(0.3**0.5) * normalizar(siglip)))
    prompts = np.vstack((text / np.float32(0.7**0.5), np.zeros((768, text.shape[1]), dtype="f")))
    return combined, prompts


def ajustar(x, y, texto, *, max_centros=DEFAULT_CENTERS):
    """Combine a global residual with two scales of RBF and per-topic exemplars."""
    n = len(x)
    if type(max_centros) is not int or not 1 <= max_centros <= MAX_CENTERS:
        raise ValueError(f"COSMOS_CENTROS: expected an integer between 1 and {MAX_CENTERS}")
    if max_centros < np.count_nonzero(y.sum(axis=0)):
        raise ValueError("COSMOS_CENTROS: need at least one center per represented topic")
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
    if n > max_centros:
        classes = y.argmax(1)
        # Reserve a center per represented topic before sampling the rest.
        # Even a singleton between two large classes must survive the cap.
        groups = [np.flatnonzero(classes == i) for i in np.unique(classes)]
        first = [g[0] for g in groups]
        rest = np.concatenate([g[1:] for g in groups])
        take = np.linspace(0, len(rest) - 1, max_centros - len(first), dtype=int)
        ids = np.concatenate([first, rest[take]])
        x, y = x[ids], y[ids]
    similarity = x @ x.T

    def solve(scale):
        gram = np.exp(scale * (similarity - 1))
        gram.flat[:: len(x) + 1] += 0.25
        return np.linalg.solve(gram, y)

    # Counter the frequency advantage of common topics in nearest-example matching.
    represented = y.sum(axis=0) > 0
    return dict(
        pesos=w + 200 * text,
        vies=np.where(represented, -0.4, 0.6).astype("f") * prior - mu @ w,
        centros=x,
        local=solve(4),
        detalhe=solve(12),
        classes_centros=y.argmax(axis=1),
    )


def prever(x, modelo):
    out = x @ modelo["pesos"] + modelo["vies"]
    extended = "detalhe" in modelo
    if extended:
        groups = modelo["classes_centros"]
        indices = [(j, np.flatnonzero(groups == j)) for j in np.unique(groups)]
    for i in range(0, len(x), 256):
        similarity = x[i : i + 256] @ modelo["centros"].T
        kernel = np.exp(4 * (similarity - 1))
        block = out[i : i + 256]
        block += 10 * (kernel @ modelo["local"])
        if extended:
            block += 15 * ((kernel**3) @ modelo["detalhe"])
            for j, ids in indices:
                block[:, j] += 17.5 * similarity[:, ids].max(axis=1)
    # Preserve the calibration of saved single-scale classifiers.
    return softmax(out / (4 if extended else 3))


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
