"""Operator-only, offline extraction of curated motion studies. Never fetch URLs."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import cv2 as cv
import imageio_ffmpeg
import numpy as np


def digest(p):
    with p.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def recortar(manifesto, destino):
    from cosmos_temporal import EFEITOS, RITMOS

    entradas = json.loads(manifesto.read_text("utf-8"))
    if not entradas:
        raise ValueError("Empty manifest")
    raiz = manifesto.parent.resolve()
    destino.mkdir(exist_ok=False, mode=0o700)
    vistos, familias, arquivos, linhas = set(), {}, {}, []
    for item in entradas:
        path = (raiz / item["arquivo"]).resolve()
        if not path.is_relative_to(raiz) or path.suffix.lower() not in (".mp4", ".mov", ".webm"):
            raise ValueError("Expected local footage below the manifest directory")
        if item["efeito"] not in EFEITOS + RITMOS or not all(
            str(item[k]).strip() for k in ("origem", "credito", "familia", "natureza", "descricao")
        ):
            raise ValueError("Missing attribution or invalid motion label")
        a, b = float(item["inicio"]), float(item["fim"])
        if not (math.isfinite(a) and 0 <= a and 0.8 <= b - a <= 12):
            raise ValueError("Expected a single shot lasting 0.8 to 12 seconds")
        if path not in arquivos:
            arquivos[path] = digest(path)
        origem = arquivos[path]
        if familias.setdefault(origem, item["familia"]) != item["familia"]:
            raise ValueError("One source must stay in one validation group")
        key = (origem, a, b)
        if key in vistos:
            raise ValueError("Duplicate source interval")
        vistos.add(key)
        out = destino / f"{len(linhas)+1:04d}.mp4"
        subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-nostdin", "-n",
             "-protocol_whitelist", "file", "-ss", str(a), "-threads", "2", "-i", str(path),
             "-t", str(b-a), "-map", "0:v:0", "-map_metadata", "-1", "-map_chapters", "-1",
             "-an", "-sn", "-dn", "-vf",
             "scale=w='max(2,2*trunc(min(960,min(ih,960)*dar)/2))':"
             "h='max(2,2*trunc(min(ih,min(960,960/dar))/2))':flags=lanczos,setsar=1",
             "-fps_mode", "passthrough",
             "-c:v", "libx264", "-crf", "16", "-threads", "3", "-preset", "veryfast",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
            check=True, timeout=180,
        )
        cap = cv.VideoCapture(str(out))
        try:
            fps = cap.get(cv.CAP_PROP_FPS)
            n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
            if fps <= 0 or n < 10 or abs(n / fps - (b-a)) > max(0.15, 2 / fps):
                raise ValueError(f"Truncated clip {out.name}")
        finally:
            cap.release()
        sha = digest(out)
        if sha in vistos:
            raise ValueError("Duplicate encoded clip")
        vistos.add(sha)
        linhas.append(dict(item, arquivo=out.name, fonte_sha256=origem, sha256=sha, fps=fps, quadros=n))
    (destino / "clipes.json").write_text(json.dumps(linhas, ensure_ascii=False, indent=2), "utf-8")
    return linhas


def descrever(path):
    """Uniformly sample the shot with aspect preserved for optical flow."""
    from cosmos_temporal import assinatura

    cap = cv.VideoCapture(str(path))
    frames = []
    try:
        n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        if not 10 <= n <= 3600:
            raise ValueError("Clip outside frame limits")
        indices = set(np.linspace(0, n-1, min(33, n)).round().astype(int))
        for i in range(n):
            if not cap.grab():
                raise ValueError("Truncated frame stream")
            if i in indices:
                ok, frame = cap.retrieve()
                if not ok:
                    raise ValueError("Undecodable frame")
                h, w = frame.shape[:2]
                k = 144 / max(h, w)
                small = cv.resize(frame, (max(1, round(w*k)), max(1, round(h*k))), interpolation=cv.INTER_AREA)
                frames.append(cv.cvtColor(small, cv.COLOR_BGR2GRAY))
    finally:
        cap.release()
    h, w = frames[0].shape
    y, x = np.mgrid[:h, :w].astype("f")
    x -= (w-1)/2
    y -= (h-1)/2
    r = np.maximum(1, np.hypot(x, y))
    series, shapes = [], []
    for p, q in zip(frames, frames[1:]):
        u, v = cv.split(cv.calcOpticalFlowFarneback(p, q, None, .5, 3, 15, 3, 5, 1.1, 0))
        vel = np.hypot(u, v)
        diff = cv.absdiff(p, q)
        radial, tan = (u*x+v*y)/r, (u*y-v*x)/r
        # Dimensionless statistics separate a moving camera from an expanding shell.
        spread = np.hypot(u-np.median(u), v-np.median(v))
        energy = np.sum(vel) + 1e-4
        norm = np.hypot(x/w, y/h)
        inside = norm < .16
        shapes.append([radial.sum()/energy, np.abs(tan).sum()/energy,
                       abs(tan.sum())/energy, spread.sum()/energy,
                       np.sum(vel*norm)/energy, np.sum(vel[inside])/energy])
        series.append([vel.mean(), np.percentile(vel, 95), radial.mean(), np.abs(radial).mean(),
                       np.abs(tan).mean(), abs(tan.mean()), np.mean(vel > .2),
                       diff.mean()/255, q.mean()/255, q.std()/255, np.mean(q > 170),
                       np.mean(np.abs(v)), np.mean(np.abs(u))])
    a = np.asarray(series)
    if a[:, 7].max() < .00012 or not np.isfinite(a).all():
        raise ValueError(f"No usable motion in {path.name}")
    # Keep changes in pace, bound isolated flash/cut spikes and enforce a positive speed.
    speed = a[:, 0] + 4*a[:, 7]
    speed = np.clip(speed / max(speed.mean(), 1e-6), .35, 2)
    curve = np.r_[0., np.cumsum(speed)]
    curve = np.interp(np.linspace(0, 1, 9), np.linspace(0, 1, len(curve)), curve / curve[-1])
    visual = np.median([assinatura(f) for f in frames[::4]], axis=0)
    shape = np.asarray(shapes)
    return dict(sinal=np.r_[a.mean(0), a.std(0), shape.mean(0), shape.std(0)].tolist(), curva=curve.tolist(),
                visual=visual.tolist(), amostras=len(frames), variacao=float(a[:, 7].max()))


ROTULOS = [
    "an expanding spherical shell of a supernova explosion in space",
    "bright solar flares and magnetic loops erupting on the Sun",
    "a black hole with a swirling glowing accretion disk around it",
    "narrow relativistic plasma jets shooting out of two poles into space",
    "two separate stars orbiting each other in a binary system",
    "an exploding star expanding into a colorful cloud of stellar debris",
    "the sun with coronal loops and prominences at its edge",
    "a bright disk of matter around a dark central hole",
    "bipolar jets of light from an energetic star in space",
    "two massive objects spiraling towards each other in space"
]


def treinar(indice, saida, modelos=None):
    from cosmos_temporal import ajustar

    if modelos is not None:
        from cosmos_atlas import encoder
        from cosmos_indexar import amostras_video

        analisar = encoder(modelos/"clip.onnx", modelos/"tokenizer.json", classes=dict(enumerate(ROTULOS)))
    rows = json.loads(indice.read_text("utf-8"))
    atribuidos = {}
    for it in rows:
        it.pop("sim", None)
        p = (indice.parent / it["arquivo"]).resolve()
        if p.parent != indice.parent.resolve() or digest(p) != it["sha256"]:
            raise ValueError("Unexpected clip path or SHA-256 mismatch")
        if atribuidos.setdefault(it["fonte_sha256"], it["familia"]) != it["familia"]:
            raise ValueError("Inconsistent source family")
        it.update(descrever(p))
        if modelos is not None:
            frames = []
            amostras_video(p, completas=frames)
            _, scores = analisar(frames)
            it["sim"] = scores.mean(0).reshape(2, 5).mean(0).tolist()
    model, report = ajustar(rows)
    saida.mkdir(mode=0o700, exist_ok=False)
    for name, value in [("temporal-v1.json", model), ("estudos.json", rows), ("validacao.json", report)]:
        (saida / name).write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=1), "utf-8")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=["cut", "train"])
    cli.add_argument("input", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--modelos", type=Path, help="Offline directory with clip.onnx and tokenizer.json")
    args = cli.parse_args()
    cv.setNumThreads(1)
    if args.operation == "cut":
        print(len(recortar(args.input, args.output)), "clips")
    else:
        print(treinar(args.input, args.output, args.modelos)["resumo"])
