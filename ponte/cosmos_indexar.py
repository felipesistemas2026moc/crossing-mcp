"""Build an offline search index. Source media and their review status are immutable."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import cv2 as cv
import numpy as np
import cosmos_atlas as atlas
import cosmos_catalogo as cat


# The camera atlas handles stills. Here a film has multiple observations per asset.
def amostras_video(path):
    cap = cv.VideoCapture(str(path))
    try:
        n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv.CAP_PROP_FPS)
        if not 0 < n <= 100000 or not 0 < fps <= 240:
            raise ValueError("COSMOS_VIDEO: invalid duration or frame rate")
        targets = set(np.linspace(0, n - 1, min(n, 8), dtype=int))
        times, pixels, delta = [], [], []
        last = None
        for k in range(n):
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f"COSMOS_VIDEO: unreadable frame {k}")
            gray = cv.cvtColor(cv.resize(frame, (96, 54), interpolation=cv.INTER_AREA), cv.COLOR_BGR2GRAY)
            if last is not None:
                delta.append(float(cv.absdiff(last, gray).mean()))
            last = gray
            if k in targets:
                h, w = frame.shape[:2]
                j, i = (h - min(h, w)) // 2, (w - min(h, w)) // 2
                crop = frame[j : j + min(w, h), i : i + min(w, h)]
                rgb = cv.resize(crop, (224, 224), interpolation=cv.INTER_AREA)[:, :, ::-1]
                rgb = np.float32(rgb) / 255
                rgb -= np.float32([0.48145466, 0.4578275, 0.40821073])
                rgb /= np.float32([0.26862954, 0.26130258, 0.27577711])
                pixels.append(np.ascontiguousarray(rgb.transpose(2, 0, 1)))
                times.append(round(k / fps, 3))
        return pixels, dict(
            fps=round(fps, 4),
            quadros=n,
            tempos=times,
            delta_medio=round(sum(delta) / max(1, len(delta)), 3),
            repetidos=sum(x == 0.0 for x in delta),
        )
    finally:
        cap.release()


def extrair(modelos, arquivo):
    """Compute temporary features once, including native cadence and integrity checks."""
    cv.setNumThreads(2)
    pred = atlas.encoder(modelos / "clip.onnx", modelos / "tokenizer.json")
    items = cat.ler("SELECT * FROM itens ORDER BY sha")
    if not items:
        raise ValueError("COSMOS_VAZIO")
    vectors, meta, ids = [], [], []
    keys = list(atlas.CENAS)
    for i, row in enumerate(items, 1):
        source = cat.caminho(row)
        if row["classe"] == "filmagem":
            pixels, data = amostras_video(source)
        else:
            pix, data = atlas.amostra(source)
            pixels = [pix]
        features, sims = pred(pixels)
        if not np.isfinite(features).all() or not np.isfinite(sims).all():
            raise ValueError("COSMOS_VETORES")
        v = features.mean(axis=0)
        vectors.append(v / max(1e-7, np.linalg.norm(v)))
        ids.append(row["sha"])
        data["visuais"] = [keys[k] for k in np.argsort(-sims.mean(axis=0))[:4]]
        if len(pixels) > 1:
            data["por_amostra"] = [[keys[k] for k in np.argsort(-s)[:2]] for s in sims]
        meta.append(json.dumps(data, ensure_ascii=False))
        if i % 100 == 0 or i == len(items):
            print(i, len(items), flush=True)
    with arquivo.open("xb") as out:
        np.savez_compressed(out, ids=ids, x=np.stack(vectors), metadados=meta)


def classificar(x, y, x_test):
    # Linear discriminative head on frozen visual embeddings, no model fine-tuning.
    weights = np.linalg.solve(x.T @ x + np.eye(x.shape[1], dtype="f") * 0.15, x.T @ y)
    return x_test @ weights, weights


def treinar(x, rows, meta):
    labels = sorted({r["tema"] for r in rows})
    target = np.array([labels.index(r["tema"]) for r in rows])
    y = np.eye(len(labels), dtype="f")[target]
    valid = np.array(
        [r["classe"] != "textura" and r["status"] in ("revisado", "validado_auto") for r in rows]
    )
    # Hold identical perceptual hashes together. No frame from a film crosses splits.
    groups = [m.get("phash", r["sha"]) for r, m in zip(rows, meta)]
    fold = np.array([int(g[:16], 16) % 5 for g in groups])
    hits = total = prior = 0
    scores = np.zeros_like(y)
    for k in range(5):
        train, test = valid & (fold != k), valid & (fold == k)
        if not train.any() or not test.any():
            continue
        scores[test], _ = classificar(x[train], y[train], x[test])
        hits += int((scores[test].argmax(axis=1) == target[test]).sum())
        prior += int((target[test] == y[train].sum(axis=0).argmax()).sum())
        total += int(test.sum())
    if not valid.any():
        raise ValueError("COSMOS_TREINO: missing eligible labels")
    _, weights = classificar(x[valid], y[valid], x[:1])
    return (
        labels,
        scores,
        weights,
        dict(
            amostras=int(valid.sum()),
            classes=int(len(set(target[valid]))),
            avaliadas=total,
            acertos=hits,
            frequente=prior,
            grupos=len(set(groups)),
            dobras=5,
        ),
    )


def montar(arquivo, destino):
    from cosmos_busca import registro

    rows = cat.ler("SELECT * FROM itens ORDER BY sha")
    with np.load(arquivo, allow_pickle=False) as src:
        if src["ids"].tolist() != [r["sha"] for r in rows]:
            raise ValueError("COSMOS_INDICE: archive changed during analysis")
        x = src["x"]
        meta = [json.loads(m) for m in src["metadados"]]
    if len(x) != len(rows) or len(meta) != len(rows) or not np.isfinite(x).all():
        raise ValueError("COSMOS_INDICE: malformed features")
    labels, scores, weights, report = treinar(x, rows, meta)
    counts = Counter()
    values = []
    for r, m, v in zip(rows, meta, scores):
        d = registro(r, m)
        counts[d["colecao"]] += 1
        d["afinidade"] = round(float(v[labels.index(r["tema"])]), 5)
        values.append((r["sha"], json.dumps(d, ensure_ascii=False, allow_nan=False)))
    report.update(
        arquivos=len(values),
        colecoes=len(counts),
        quadros=sum(m.get("quadros", 0) for m in meta),
        amostras_video=sum(len(m.get("tempos", [])) for m in meta),
    )
    destino.touch(exist_ok=False)
    try:
        with closing(sqlite3.connect(destino)) as db, db:
            db.execute("PRAGMA user_version=2")
            db.execute("CREATE TABLE busca (sha TEXT PRIMARY KEY, dados TEXT NOT NULL)")
            db.executemany("INSERT INTO busca VALUES (?,?)", values)
            db.execute("CREATE TABLE classificador (temas TEXT, avaliacao TEXT, pesos BLOB)")
            db.execute(
                "INSERT INTO classificador VALUES (?,?,?)",
                (json.dumps(labels), json.dumps(report), weights.astype("<f4").tobytes()),
            )
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("COSMOS_INDICE: integrity check failed")
    except BaseException:
        destino.unlink(missing_ok=True)
        raise
    return report


if __name__ == "__main__":
    from tempfile import TemporaryDirectory

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelos", type=Path, required=True)
    parser.add_argument("--destino", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        features = Path(temp) / "features.npz"
        extrair(args.modelos, features)
        print(json.dumps(montar(features, args.destino)))
