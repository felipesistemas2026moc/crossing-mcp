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
from cosmos_visual import DEFAULT_CENTERS, MAX_CENTERS


# The camera atlas handles stills. Here a film has multiple observations per asset.
def amostras_video(path, *, completas=None):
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
                rgb = cv.resize(crop, (224, 224), interpolation=cv.INTER_AREA)
                pixels.append(atlas.pixel_clip(rgb[:, :, ::-1]))
                if completas is not None:
                    resized = cv.resize(frame, (224, 224), interpolation=cv.INTER_AREA)
                    completas.append(atlas.pixel_clip(resized[:, :, ::-1]))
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


def referencias(root=None):
    """Optional, private learning examples. They never enter the render catalog."""
    import hashlib
    import re
    from PIL import Image
    from cosmos_descricoes import DESCRICOES

    if root is None:
        return []
    root = root.resolve()
    manifesto = root / "manifesto.json"
    if manifesto.resolve() != manifesto or not manifesto.is_file():
        raise ValueError("COSMOS_REFERENCIA: expected manifesto.json")
    rows = []
    seen = set()
    for entry in json.loads(manifesto.read_text(encoding="utf-8")):
        sha = entry["sha"]
        name = entry["arquivo"]
        if (
            entry["tema"] not in DESCRICOES
            or sha in seen
            or not re.fullmatch(r"[a-f0-9]{64}\.(jpg|png)", name)
            or sha != name[:-4]
            or not all(str(entry.get(k) or "").strip() for k in ("autor", "pagina", "licenca", "titulo"))
        ):
            raise ValueError("COSMOS_REFERENCIA: invalid or repeated record")
        path = root / name
        if path.resolve() != path or not path.is_file() or path.stat().st_size > 32 * 1024**2:
            raise ValueError("COSMOS_REFERENCIA: invalid file")
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != sha:
                raise ValueError("COSMOS_REFERENCIA: digest mismatch")
        with Image.open(path, formats=["JPEG", "PNG"]) as im:
            if im.width * im.height > 48_000_000:
                raise ValueError("COSMOS_REFERENCIA: dimensions")
            rows.append(
                dict(
                    sha=sha,
                    tema=entry["tema"],
                    classe="referencia",
                    status="referencia_visual",
                    titulo=entry["titulo"],
                    termos=entry.get("termos") or "",
                    largura=im.width,
                    altura=im.height,
                    fonte=path,
                )
            )
        seen.add(sha)
    return sorted(rows, key=lambda r: r["sha"])


def entradas(root=None):
    # Keep synthetic demonstrations out of the reference classifier.
    rows = cat.ler("SELECT * FROM itens WHERE classe != 'animacao' ORDER BY sha")
    if not rows:
        raise ValueError("COSMOS_VAZIO")
    all_rows = rows + referencias(root)
    if len({r["sha"] for r in all_rows}) != len(all_rows):
        raise ValueError("COSMOS_REFERENCIA: duplicate of production media")
    return all_rows


def extrair(modelos, arquivo, refs=None, siglip2=None):
    """Compute temporary features once, including native cadence and integrity checks."""
    cv.setNumThreads(2)
    pred = atlas.encoder(modelos / "clip.onnx", modelos / "tokenizer.json")
    items = entradas(refs)
    import cosmos_visual as vis

    aux = vis.preparar_siglip2(siglip2) if siglip2 is not None else None
    extra_features = []
    vectors, full, meta, ids = [], [], [], []
    keys = list(atlas.CENAS)
    for i, row in enumerate(items, 1):
        source = row["fonte"] if row["status"] == "referencia_visual" else cat.caminho(row)
        video = row["classe"] == "filmagem"
        if aux is not None:
            extra_features.append(
                vis.amostra_siglip(aux, source, video)
                if row["classe"] != "textura"
                else np.zeros(768, dtype="f")
            )
        both = row["classe"] != "textura" and max(row["largura"], row["altura"]) >= 1.1 * min(
            row["largura"], row["altura"]
        )
        if video:
            extra = []
            pixels, data = amostras_video(source, completas=extra)
            features, sims = pred(pixels)
            v2 = pred(extra)[0].mean(axis=0)
        else:
            pix, data = atlas.amostra(source, completa=both)
            features, sims = pred(pix if both else [pix])
            v2 = features[-1]
            features, sims = features[:1], sims[:1]
        if not np.isfinite(features).all() or not np.isfinite(sims).all() or not np.isfinite(v2).all():
            raise ValueError("COSMOS_VETORES")
        v = features.mean(axis=0)
        vectors.append(v / max(1e-7, np.linalg.norm(v)))
        full.append(v2 / max(1e-7, np.linalg.norm(v2)))
        ids.append(row["sha"])
        data["visuais"] = [keys[k] for k in np.argsort(-sims.mean(axis=0))[:4]]
        if video:
            data["por_amostra"] = [[keys[k] for k in np.argsort(-s)[:2]] for s in sims]
        meta.append(json.dumps(data, ensure_ascii=False))
        if i % 100 == 0 or i == len(items):
            print(i, len(items), flush=True)
    del pred
    from cosmos_descricoes import vetores
    import cosmos_planos_visuais as planos

    temas, textos = vetores(modelos)
    with arquivo.open("xb") as out:
        np.savez_compressed(
            out,
            ids=ids,
            **({"siglip2": np.stack(extra_features)} if aux is not None else {}),
            x=np.stack(vectors),
            inteira=np.stack(full),
            temas=temas,
            textos=textos,
            planos=list(planos.PLANOS),
            contrastes=planos.vetores(modelos),
            metadados=meta,
        )


def classificar(x, y, x_test):
    # Linear discriminative head on frozen visual embeddings, no model fine-tuning.
    weights = np.linalg.solve(x.T @ x + np.eye(x.shape[1], dtype="f") * 0.15, x.T @ y)
    return x_test @ weights, weights


def treinar(x, rows, meta, inteira=None, termos=None, siglip2=None, *, max_centros=DEFAULT_CENTERS):
    import cosmos_visual as vis

    valid, keys, fold, masks = vis.grupos(rows, meta)
    if not valid.any():
        raise ValueError("COSMOS_TREINO: missing eligible labels")
    labels = sorted({r["tema"] for i, r in enumerate(rows) if valid[i]})
    target = np.array([labels.index(r["tema"]) if valid[i] else -1 for i, r in enumerate(rows)])
    y = np.eye(len(labels), dtype="f")[target]
    if x.ndim != 2 or not x.shape[1] or not np.isfinite(x).all():
        raise ValueError("COSMOS_VETORES")
    if inteira is not None and (inteira.shape != x.shape or not np.isfinite(inteira).all()):
        raise ValueError("COSMOS_VETORES")
    features = vis.normalizar(x if inteira is None else x + inteira)
    termos = termos or {}
    text = np.stack([termos.get(k, np.zeros(x.shape[1], "f")) for k in labels], axis=1)
    if text.shape != (x.shape[1], len(labels)) or not np.isfinite(text).all():
        raise ValueError("COSMOS_TEXTO: incompatible embeddings")
    features, text = vis.combinar(features, text, siglip2)
    scores = np.zeros_like(y)
    baseline = np.zeros_like(y)
    prior = 0
    assessed = np.zeros(len(rows), bool)
    for k in range(5):
        train, test = valid & (fold != k), valid & (fold == k)
        if not train.any() or not test.any():
            continue
        # Both methods use the same targets and test files. Only pixels enter prediction.
        baseline[test], _ = classificar(x[train], y[train], x[test])
        model = vis.ajustar(features[train], y[train], text, max_centros=max_centros)
        scores[test] = vis.prever(features[test], model)
        prior += int((target[test] == y[train].sum(axis=0).argmax()).sum())
        assessed |= test
    model = vis.ajustar(features[valid], y[valid], text, max_centros=max_centros)
    # Unreviewed candidates get suggestions only. Do not use in-sample predictions for reviewed media.
    pending = (~valid) & np.array([r["classe"] != "textura" for r in rows])
    if pending.any():
        scores[pending] = vis.prever(features[pending], model)
    result = {}
    for name, values in (("referencia", baseline), ("visual", scores)):
        eligible = assessed.copy()
        stats = vis.avaliar(
            target[eligible],
            values[eligible],
            labels,
            {k: m[eligible] for k, m in {**masks, "todos": valid, "reserva": fold == 4}.items()},
            vis.confianca(values[eligible]) if name == "visual" else np.zeros(int(eligible.sum()), bool),
        )
        if name == "referencia":
            stats.pop("confiaveis")
        result[name] = stats
    return (
        labels,
        scores,
        model,
        dict(
            amostras=int(valid.sum()),
            classes=len(labels),
            avaliadas=int(assessed.sum()),
            acertos=result["visual"]["todos"]["acertos"],
            frequente=prior,
            grupos=len({k for i, k in enumerate(keys) if valid[i]}),
            dobras=5,
            max_centros=max_centros,
            centros_visuais=len(model["centros"]),
            **result,
        ),
    )


def exigir_acerto(report, minimo, canal="contexto"):
    """Check top-1 on all eligible items and on the original archive independently."""
    if not 0 <= minimo <= 100:
        raise ValueError("COSMOS_META: percentage must be between 0 and 100")
    if not minimo:
        return
    for subset in ("acervo", "todos"):
        result = report[canal][subset]
        n, hits = result["total"], result["acertos"]
        if not n or hits * 100 < minimo * n or (subset == "todos" and n != report["amostras"]):
            raise ValueError(f"COSMOS_META: {canal} top-1 {subset} {hits}/{n}, required {minimo}% with full coverage")


def montar(
    arquivo, destino, *, refs=None, minimo_por_tema=0, acerto_minimo=0, acerto_visual_minimo=0,
    max_centros=DEFAULT_CENTERS,
):
    from cosmos_busca import registro
    from cosmos_descricoes import DESCRICOES
    import cosmos_planos_visuais as planos

    rows = entradas(refs)
    with np.load(arquivo, allow_pickle=False) as src:
        if src["ids"].tolist() != [r["sha"] for r in rows]:
            raise ValueError("COSMOS_INDICE: archive changed during analysis")
        x = src["x"]
        inteira = src["inteira"] if "inteira" in src else None
        siglip2 = src["siglip2"] if "siglip2" in src else None
        termos = dict(zip(src["temas"].tolist(), src["textos"], strict=True)) if "temas" in src else {}
        meta = [json.loads(m) for m in src["metadados"]]
        contrastes = None
        if "contrastes" in src or "planos" in src:
            if "planos" not in src or src["planos"].tolist() != list(planos.PLANOS) or "contrastes" not in src:
                raise ValueError("COSMOS_PLANOS: descriptor order changed")
            contrastes = src["contrastes"]
    if len(x) != len(rows) or len(meta) != len(rows) or not np.isfinite(x).all():
        raise ValueError("COSMOS_INDICE: malformed features")
    from io import BytesIO
    import cosmos_visual as vis

    counts_per_class = vis.cobertura(rows, meta, DESCRICOES, minimo_por_tema)
    labels, scores, model, report = treinar(x, rows, meta, inteira, termos, siglip2, max_centros=max_centros)
    if contrastes is not None:
        features = vis.normalizar(x if inteira is None else x + inteira)
        planos.medir(features, contrastes, rows, meta)
    report["codificadores"] = ["clip", "siglip2"] if siglip2 is not None else ["clip"]
    report.update(exemplos=counts_per_class, minimo=min(counts_per_class.values()))
    import cosmos_evidencias as ev

    pixels = scores
    scores, has_source, source_model, channels = ev.treinar(rows, meta, labels, pixels)
    confident = vis.confianca(scores)
    visual_confident = vis.confianca(pixels)
    payload = BytesIO()
    np.savez_compressed(payload, **model, **{"fonte_" + k: v for k, v in source_model.items()})
    report.update(modelo="cosmos-v5", descricoes=len(set(labels) & set(termos)), **channels)
    report["planos_visuais"] = len(planos.PLANOS) if contrastes is not None else 0
    exigir_acerto(report, acerto_minimo)
    exigir_acerto(report, acerto_visual_minimo, "visual")
    counts = Counter()
    values = []
    for i, (r, m, v, conf) in enumerate(zip(rows, meta, scores, confident, strict=True)):
        if r["status"] == "referencia_visual":
            continue
        d = registro(r, m)
        counts[d["colecao"]] += 1
        d["afinidade"] = round(float(v[labels.index(r["tema"])]), 5) if r["tema"] in labels else 0
        if r["classe"] != "textura" and v.sum() > 0:
            info = vis.descrever(v, labels, not conf, r["tema"])
            info["canal"] = "imagem_e_fonte" if has_source[i] else "imagem"
            info["visual"] = vis.descrever(pixels[i], labels, not visual_confident[i], r["tema"])
            if visual_confident[i] and info["sugestoes"][0] != info["visual"]["sugestoes"][0]:
                info["revisar"] = True
                if info["motivo"] == "concordancia":
                    info["motivo"] = "conflito_visual"
            d["classificacao"] = info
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
            db.execute("PRAGMA user_version=5")
            db.execute("CREATE TABLE busca (sha TEXT PRIMARY KEY, dados TEXT NOT NULL)")
            db.executemany("INSERT INTO busca VALUES (?,?)", values)
            db.execute("CREATE TABLE classificador (temas TEXT, avaliacao TEXT, pesos BLOB)")
            db.execute(
                "INSERT INTO classificador VALUES (?,?,?)",
                (json.dumps(labels), json.dumps(report), payload.getvalue()),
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
    parser.add_argument("--referencias", type=Path, help="Private labeled stills with manifesto.json")
    parser.add_argument(
        "--max-centros", type=int, default=DEFAULT_CENTERS, choices=range(1, MAX_CENTERS + 1),
        metavar=f"1..{MAX_CENTERS}",
        help="Upper bound on visual centers in each fold and the final model (default %(default)s)",
    )
    parser.add_argument(
        "--minimo-por-tema", type=int, default=10, help="Minimum independent samples for each topic"
    )
    parser.add_argument("--siglip2", type=Path, help="Optional SigLIP 2 base patch16 224 ONNX vision model")
    parser.add_argument(
        "--acerto-minimo",
        type=int,
        default=0,
        choices=range(101),
        metavar="0..100",
        help="Required cross-fitted combined top-1 percentage for archive and all samples",
    )
    parser.add_argument(
        "--acerto-visual-minimo",
        type=int,
        default=0,
        choices=range(101),
        metavar="0..100",
        help="Independent minimum for image-only top-1 on the archive and all samples",
    )
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        features = Path(temp) / "features.npz"
        extrair(args.modelos, features, args.referencias, args.siglip2)
        print(
            json.dumps(
                montar(
                    features,
                    args.destino,
                    refs=args.referencias,
                    max_centros=args.max_centros,
                    minimo_por_tema=args.minimo_por_tema,
                    acerto_minimo=args.acerto_minimo,
                    acerto_visual_minimo=args.acerto_visual_minimo,
                )
            )
        )
