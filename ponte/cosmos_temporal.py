"""Small motion classifier and reference bank. All training happens offline."""
from functools import lru_cache
import json
from pathlib import Path

import numpy as np

EFEITOS = ("ejecta", "arcos_coronais", "disco_relativistico", "jatos_polares", "binarias")
RITMOS = ("espiral", "fluxo", "plasma", "nebulosa")
ARQUIVO = "temporal-v1.json"
DIM = 38


def assinatura(lum):
    """A coarse grayscale layout for matching plates to studied shots."""
    import cv2 as cv

    f = cv.resize(lum, (8, 8), interpolation=cv.INTER_AREA).astype(float).ravel()
    return f / max(1., np.linalg.norm(f))


def _softmax(z):
    a = np.exp(z - z.max(axis=1, keepdims=True))
    return a / a.sum(axis=1, keepdims=True)


def _fit(rows, labels):
    if all("sim" in r for r in rows):
        # Calibrate frozen CLIP similarities using a regularized residual head.
        # This fold has no access to examples from the held-out video family.
        x = _visual([i["sim"] for i in rows], labels)
        h = np.column_stack([np.ones(len(x)), x*.22])
        p = np.zeros((h.shape[1], len(labels)))
        y = np.eye(len(labels))[[labels.index(i["efeito"]) for i in rows]]
        for _ in range(240):
            grad = h.T @ (_softmax(x + h @ p) - y) / len(y)
            p -= .22 * (grad + .05*p)
        return dict(classes=labels, calibracao=p.tolist())
    x = np.asarray([i["sinal"] for i in rows], dtype=float)
    if x.shape != (len(rows), DIM) or not np.isfinite(x).all():
        raise ValueError("Invalid flow features")
    y = np.eye(len(labels))[[labels.index(i["efeito"]) for i in rows]]
    # Each class has equal weight. A longer recording cannot outvote short sources.
    pairs = [(i["efeito"], i["familia"]) for i in rows]
    w = np.array([1 / (pairs.count((k, g)) * sum(a == k for a, _ in set(pairs))) for k, g in pairs])
    w = w[:, None] / w.sum()
    mu = (x*w).sum(0)
    std = np.maximum(1e-5, np.sqrt(((x-mu)**2*w).sum(0)))
    x = np.clip((x-mu)/std, -3, 3)
    rng = np.random.default_rng(35)
    a = rng.normal(0, .16, (x.shape[1], 16))
    b = np.zeros(16)
    c = rng.normal(0, .18, (16, len(labels)))
    bias = np.zeros(len(labels))
    for _ in range(420):
        h = np.tanh(x @ a + b)
        delta = (_softmax(h @ c + bias) - y) * w
        dh = (delta @ c.T) * (1-h*h)
        a -= .11 * (x.T @ dh + .006*a)
        b -= .11 * dh.sum(0)
        c -= .11 * (h.T @ delta + .006*c)
        bias -= .11 * delta.sum(0)
    return dict(classes=labels, pesos=[t.tolist() for t in (mu, std, a, b, c, bias)])


def _visual(scores, labels):
    raw = np.asarray(scores, dtype=float)
    if raw.shape != (len(raw), len(EFEITOS)) or not np.isfinite(raw).all():
        raise ValueError("Invalid visual references")
    x = 100 * raw[:, [EFEITOS.index(k) for k in labels]]
    return x-x.mean(axis=1, keepdims=True)


def prever(modelo, sinal, sim=None):
    if "calibracao" in modelo:
        x = _visual([sim], modelo["classes"])
        h = np.column_stack([np.ones(1), .22*x])
        out = _softmax(x+h@np.asarray(modelo["calibracao"]))[0]
        return modelo["classes"][int(out.argmax())], float(out.max())
    mu, std, a, b, c, bias = map(np.asarray, modelo["pesos"])
    x = np.clip((np.asarray(sinal) - mu)/std, -3, 3)
    out = _softmax((np.tanh(x @ a + b) @ c + bias)[None, :])[0]
    return modelo["classes"][int(out.argmax())], float(out.max())


def ajustar(rows):
    grupos = {k: {r["familia"] for r in rows if r["efeito"] == k} for k in EFEITOS}
    labels = [k for k in EFEITOS if len(grupos[k]) >= 3]
    if len(labels) < 2:
        raise ValueError("Need two or more classes with at least three independent sources each")
    data = [r for r in rows if r["efeito"] in labels]
    familias = sorted({r["familia"] for r in data})
    testes = []
    for grupo in familias:
        treino = [r for r in data if r["familia"] != grupo]
        net = _fit(treino, labels)
        for r in data:
            if r["familia"] == grupo:
                pred, score = prever(net, r["sinal"], r.get("sim"))
                testes.append(dict(familia=grupo, alvo=r["efeito"], previsto=pred, score=score,
                                   acerto=pred == r["efeito"], sha256=r["sha256"]))
    acc = float(np.mean([i["acerto"] for i in testes]))
    baseline = max(sum(r["efeito"] == k for r in data) for k in labels) / len(data)
    ok = set()
    for k in labels:
        # Only enable a class if recall and precision clear the gate on unseen families.
        hit = [t for t in testes if t["alvo"] == k and t["acerto"]]
        total = max(sum(t[key] == k for t in testes) for key in ("alvo", "previsto"))
        if acc > baseline and len(hit) >= .75 * total and len({t["familia"] for t in hit}) >= 3:
            ok.add(k)
    resumo = dict(clipes=len(rows), avaliados=len(data), familias_avaliadas=len(familias),
                  classificador="clip_calibrado" if "calibracao" in net else "fluxo_mlp",
                  acertos=sum(t["acerto"] for t in testes), acuracia=acc, maioria=baseline,
                  habilitados=sorted(ok), familias={k: len(v) for k, v in grupos.items()})
    modelo = dict(versao=1, resumo=resumo, banco=[], **_fit(data, labels))
    for r in rows:
        # No file names, source URLs or frames in the runtime bank.
        modelo["banco"].append({k:r[k] for k in ("efeito", "visual", "curva", "sinal", "sim") if k in r})
    for serie in sorted({r.get("serie") for r in rows if r.get("serie")}):
        trecho = sorted([r for r in rows if r.get("serie") == serie], key=lambda r:r["inicio"])
        if (len({r["fonte_sha256"] for r in trecho}) == 1
                and [r["efeito"] for r in trecho] == ["binarias", "jatos_polares", "ejecta"]
                and all(a["fim"] <= b["inicio"] for a, b in zip(trecho, trecho[1:]))):
            limites = np.cumsum([r["fim"]-r["inicio"] for r in trecho])
            modelo["sequencia"] = dict(limites=(limites/limites[-1]).tolist(),
                                       ritmos=[r["curva"] for r in trecho])
            break
    return modelo, dict(resumo=resumo, testes=testes)


@lru_cache(maxsize=2)
def _ler(path, mtime):
    obj = json.loads(path.read_text("utf-8"))
    if (obj["versao"] != 1 or not 1 <= len(obj["banco"]) <= 4096
            or not isinstance(obj.get("resumo"), dict)):
        raise ValueError("Invalid reference bank")
    for ref in obj["banco"]:
        if ref["efeito"] not in EFEITOS + RITMOS:
            raise ValueError("Unknown reference")
        for key, n in (("visual", 64), ("curva", 9), ("sinal", DIM)):
            a = np.asarray(ref[key], dtype=float)
            if a.shape != (n,) or not np.isfinite(a).all():
                raise ValueError("Invalid reference dimensions")
        curve = np.asarray(ref["curva"])
        if curve[0] != 0 or curve[-1] != 1 or np.min(np.diff(curve)) <= 0:
            raise ValueError("Invalid motion curve")
    return obj


def banco():
    from cosmos_catalogo import modelos

    path = Path(modelos()) / ARQUIVO
    try:
        st = path.stat()
        if st.st_size > 16_000_000:
            return None
        return _ler(path, st.st_mtime_ns)
    except (OSError, KeyError, TypeError, ValueError, IndexError):
        return None


def sequencia():
    """Use only an explicitly curated, contiguous, single-source merger study."""
    seq = (banco() or {}).get("sequencia")
    if isinstance(seq, dict):
        try:
            limites = np.asarray(seq["limites"], dtype=float)
            ritmos = np.asarray(seq["ritmos"], dtype=float)
            if (limites.shape == (3,) and limites[-1] == 1 and np.min(np.diff(np.r_[0., limites])) > .08
                    and ritmos.shape == (3, 9) and np.all(ritmos[:, 0] == 0)
                    and np.all(ritmos[:, -1] == 1) and np.min(np.diff(ritmos)) > 0):
                return dict(criterio="sequencia_curada", limites=limites.tolist(), ritmos=ritmos.tolist())
        except (KeyError, ValueError, TypeError):
            pass
    return {}


def buscar(lum, aceitos, explicito=False):
    """Choose a compatible demonstration, then score its motion, never invent video from a still."""
    obj = banco()
    if not obj:
        return None
    try:
        v = assinatura(lum)
        cand = [r for r in obj["banco"] if r["efeito"] in aceitos]
        if not cand:
            return None
        score, idx = max((float(v @ r["visual"] / max(.001, np.linalg.norm(r["visual"]))), j)
                         for j, r in enumerate(cand))
        ref = cand[idx]
        k = ref["efeito"]
        if not explicito:
            if score < .53 or k not in obj["resumo"]["habilitados"]:
                return None
            pred, prob = prever(obj, ref["sinal"], ref.get("sim"))
            if pred != k or not .70 <= prob <= 1:
                return None
        return dict(efeito=k, curva=ref["curva"],
                    criterio="pedido" if explicito else "referencia_temporal",
                    similaridade=round(score, 4))
    except (ValueError, KeyError, TypeError, IndexError, FloatingPointError):
        return None
