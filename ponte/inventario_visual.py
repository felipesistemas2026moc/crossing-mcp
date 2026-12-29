"""Private, per-workspace discovery. Never grant review, cast roles or file access."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import cv2 as cv
import numpy as np
from PIL import Image
import filme as f

GRUPOS = f.CANAIS + ("direcao", "estudos")
TEMAS = {
    "espaco": "a planet, star or galaxy in outer space",
    "sonda": "a real spacecraft or satellite in orbit",
    "atmosfera": "the atmosphere and clouds from a spacecraft",
    "floresta": "an illustrated forest landscape without characters",
    "cidade": "a city scene with buildings",
    "paisagem": "an empty mountain, river or beach background",
    "prancha": "a grid of multiple anime poses, a character sheet",
    "luta": "two animated characters fighting in an action scene",
    "corrida": "a running anime character in profile",
    "retrato": "a close-up of the face of an animated character",
    "personagem": "an isolated full body illustration of a character",
    "maos": "a close up of hand gestures",
    "energia": "anime magic energy, flames or electric sparks",
    "diagrama": "technical drawing, diagram or text document",
    "pessoa": "photograph of a real person",
    "outros": "an everyday object or a graphic design",
}


def pixel(rgb):
    rgb = np.float32(cv.resize(rgb, (224, 224), interpolation=cv.INTER_AREA)) / 255
    rgb -= np.float32([0.48145466, 0.4578275, 0.40821073])
    rgb /= np.float32([0.26862954, 0.26130258, 0.27577711])
    return np.ascontiguousarray(rgb.transpose(2, 0, 1))


def observar(path, model):
    batch = []
    if path.suffix.lower() in f.FOTOS:
        with Image.open(path, formats=["PNG", "JPEG", "WEBP"]) as im:
            if im.width * im.height > 48_000_000:
                raise ValueError("INVENTARIO_DIMENSOES")
            d = dict(tipo="foto", largura=im.width, altura=im.height)
            im.thumbnail((768, 768))
            batch.append(pixel(np.asarray(im.convert("RGB"))))
    else:
        cap = cv.VideoCapture(str(path))
        try:
            n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
            fps = cap.get(cv.CAP_PROP_FPS)
            if n <= 0 or not 0 < fps <= 240:
                raise ValueError("INVENTARIO_CADENCIA")
            d = dict(tipo="video", quadros=n, fps=round(fps, 3), segundos=round(n / fps, 3))
            for k in np.linspace(0, n - 1, min(n, 5), dtype=int):
                cap.set(cv.CAP_PROP_POS_FRAMES, int(k))
                ok, frame = cap.read()
                if not ok:
                    raise ValueError("INVENTARIO_AMOSTRA")
                d.update(altura=frame.shape[0], largura=frame.shape[1])
                batch.append(pixel(frame[:, :, ::-1]))
        finally:
            cap.release()
    _, scores = model(batch)
    keys = list(TEMAS)
    d.update(
        visual=keys[int(np.argmax(scores.mean(axis=0)))],
        amostras=[keys[int(i)] for i in scores.argmax(axis=1)],
    )
    return d


def relacionar(rows):
    """Join atlas names and previously documented study cues by digest, never by a guess."""
    from collections import defaultdict
    import curadoria as c

    tags = defaultdict(set)

    def add(sha, *words):
        if isinstance(sha, str) and len(sha) == 64:
            tags[sha].update(w[:160] for w in words if isinstance(w, str) and w)

    for base, mask in (("atlas", "*.json"), ("estudos", "*/licao.json")):
        for path in sorted((f.HOME / base).glob(mask)):
            try:
                rec = c.read(path)
            except (ValueError, OSError):
                continue
            if not isinstance(rec, dict):
                continue
            if base == "atlas":
                terms = rec.get("etiquetas", [])
                for key in ["original_sha256", "sha256"]:
                    add(
                        rec.get(key),
                        rec.get("nome"),
                        rec.get("categoria"),
                        *(terms if isinstance(terms, list) else []),
                    )
            elif isinstance(rec.get("quadros"), list):
                for shot in rec["quadros"]:
                    if isinstance(shot, dict):
                        add(shot.get("sha"), shot.get("acao"), shot.get("contexto"))
    for r in rows:
        if not r.get("impedimento") and r["sha256"] in tags:
            r["marcas"] = sorted(tags[r["sha256"]])[:32]
    return rows


def gerar(modelos, destino):
    from cosmos_atlas import encoder

    cv.setNumThreads(2)
    pred = encoder(modelos / "clip.onnx", modelos / "tokenizer.json", TEMAS)
    by_sha, rows = {}, []
    for g in GRUPOS:
        for p in sorted((f.HOME / g).rglob("*")):
            if p.suffix.lower() not in f.FOTOS + f.VIDEOS or not p.is_file() or p.resolve() != p:
                continue
            st = p.stat()
            with p.open("rb") as handle:
                sha = hashlib.file_digest(handle, "sha256").hexdigest()
            if sha not in by_sha:
                try:
                    by_sha[sha] = observar(p, pred)
                except (OSError, Image.DecompressionBombError, cv.error, ValueError) as exc:
                    by_sha[sha] = dict(
                        tipo="foto" if p.suffix.lower() in f.FOTOS else "video",
                        visual="ilegivel",
                        amostras=[],
                        impedimento=type(exc).__name__,
                    )
            if st.st_mtime_ns != p.stat().st_mtime_ns:
                raise ValueError("INVENTARIO_ALTERADO")
            rows.append(
                dict(
                    arquivo=p.relative_to(f.HOME).as_posix(),
                    sha256=sha,
                    bytes=st.st_size,
                    modificado_ns=st.st_mtime_ns,
                    **by_sha[sha],
                )
            )
            if len(rows) % 250 == 0:
                print(len(rows), flush=True)
    with destino.open("x", encoding="utf8") as h:
        json.dump(relacionar(rows), h, ensure_ascii=False, allow_nan=False)
    print(len(rows), len(by_sha), Counter(r["tipo"] for r in rows))


def buscar(busca, estado, inicio, quantidade, categoria, grupo, tipo):
    import curadoria as c

    rows = c.read(f.pasta("direcao") / "inventario-v2.json", [], limit=32 * 1024**2)
    c.require(grupo in (*GRUPOS, "todos") and tipo in ("foto", "video", "todos"), "FILTRO")
    reg = c.index()
    result = []
    tokens = [t for t in (c.terms(word) for word in busca.split()) if t]
    for row in rows:
        rel = row["arquivo"]
        area = rel.split("/")[0]
        if area not in GRUPOS or grupo not in ("todos", area) or tipo not in ("todos", row["tipo"]):
            continue
        p = f.HOME / rel
        if not p.is_relative_to(f.HOME) or p.resolve() != p or not p.is_file():
            continue
        st = p.stat()
        if (st.st_size, st.st_mtime_ns) != (row["bytes"], row["modificado_ns"]):
            continue
        review = reg.get(rel, {})
        if (review.get("sha256"), review.get("bytes"), review.get("modificado_ns")) != (
            row["sha256"],
            row["bytes"],
            row["modificado_ns"],
        ):
            review = {}
        status = "refazer" if row.get("impedimento") else review.get("estado", "sem_revisao")
        if estado not in ("todos", status) or (categoria and categoria != review.get("categoria")):
            continue
        name = review.get("nome", p.stem)
        keys = c.terms(
            " ".join(
                [
                    name,
                    rel,
                    row["tipo"],
                    row["visual"],
                    *row["amostras"],
                    *row.get("marcas", []),
                    *review.get("etiquetas", []),
                ]
            )
        )
        if any(t.isdisjoint(keys) for t in tokens):
            continue
        result.append(
            dict(
                **{k: v for k, v in row.items() if k not in ("bytes", "modificado_ns")},
                estado=status,
                nome=name,
                colecao=area,
                categoria=review.get("categoria"),
                apenas_estudo=area not in f.CANAIS or bool(row.get("impedimento")),
            )
        )
    page = result[inicio : inicio + quantidade]
    return dict(
        itens=page,
        total=len(result),
        proximo=inicio + len(page) if inicio + len(page) < len(result) else None,
        uso="Busca por metadados e rótulos visuais estimados. Estudos internos não são entradas de render. Respeite o estado e a finalidade de cada item.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelos", type=Path, required=True)
    parser.add_argument("--destino", type=Path, required=True)
    args = parser.parse_args()
    gerar(args.modelos, args.destino)
