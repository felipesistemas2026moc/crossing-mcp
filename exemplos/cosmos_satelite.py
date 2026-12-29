"""Offline operator tool. Build a four-second shot and optionally register it after review."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

import cv2 as cv
import numpy as np

sys.path[:0] = [
    str(Path(__file__).resolve().parents[1] / "ponte"),
    str(Path(__file__).resolve().parents[1]),
]
import cosmos_catalogo as catalog
import midia
from cosmos_gerar_laboratorio import validar
from cosmos_importar import conectar, normal, registrar

FRAMES = 96
TITLE = "Satélite 3D sobre a Terra"
ID = "crossing-orbit-v1-earth"


def compose(d, out):
    plate = cv.imread(str(d / "plate00.png"))
    if plate is None or plate.shape != (720, 1408, 3):
        raise ValueError("Invalid overscan")
    cmd = midia.BASE + [
        "-f",
        "rawvideo",
        "-s",
        "1280x720",
        "-pix_fmt",
        "bgr24",
        "-r",
        "24",
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        "3",
        "-preset",
        "veryfast",
        "-crf",
        "14",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-n",
        str(out),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            for i in range(FRAMES):
                lo, hi = json.loads((d / f"rect{i}.json").read_text(encoding="utf-8"))
                x, y = lo[0], 720 - hi[1]
                fg = cv.imread(str(d / f"crop{i:02d}.png"), cv.IMREAD_UNCHANGED)
                if (
                    fg is None
                    or fg.shape[2] != 4
                    or np.any(fg[[0, -1], :, 3])
                    or np.any(fg[:, [0, -1], 3])
                ):
                    raise ValueError("Missing or clipped satellite")
                h, w = fg.shape[:2]
                # Camera sensor shift in pixels. Sample pixel centres with a half-pixel offset.
                offset = 16 + i
                frame = cv.addWeighted(
                    plate[:, offset : offset + 1280], 0.5, plate[:, offset + 1 : offset + 1281], 0.5, 0
                )
                roi = frame[y : y + h, x : x + w]
                alpha = fg[:, :, 3:].astype("f") / 255
                roi[:] = np.rint(roi * (1 - alpha) + fg[:, :, :3] * alpha)
                proc.stdin.write(frame.tobytes())
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Encoding failed")
    return validar(out, FRAMES)


def build(stage, blender):
    stage.mkdir(exist_ok=False, parents=True)
    maps = catalog.mapas()
    paths = {k: str(catalog.caminho(maps[k])) for k in ("terra", "nuvens")}
    with tempfile.TemporaryDirectory() as temp:
        d = Path(temp)
        (d / "maps.json").write_text(json.dumps(paths), encoding="utf-8")
        renderer = Path(__file__).with_name("cosmos_satelite_blender.py").resolve()
        for mode, frames in [("plate", ["0"]), ("crop", list(map(str, range(FRAMES))))]:
            subprocess.run(
                [
                    blender,
                    "-b",
                    "--factory-startup",
                    "-t",
                    "4",
                    "--python-exit-code",
                    "1",
                    "-P",
                    str(renderer),
                    "--",
                    mode,
                    str(d),
                    *frames,
                ],
                check=True,
            )
        compose(d, stage / "orbit.mp4")
    return {k: maps[k]["sha"] for k in paths}


def register(stage):
    path = stage / "orbit.mp4"
    manifest = json.loads((stage / "source.json").read_text(encoding="utf-8"))
    maps = catalog.mapas()
    if manifest["sources"] != {k: maps[k]["sha"] for k in ("terra", "nuvens")}:
        raise ValueError("Source maps have changed")
    if path.is_symlink() or path.stat().st_size > 400 * 1024**2:
        raise ValueError("Invalid file")
    validar(path, FRAMES)
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != manifest["sha"]:
        raise ValueError("Clip changed after rendering")
    root = catalog.raiz()
    credits = " / ".join(dict.fromkeys(maps[k]["autor"] for k in ("terra", "nuvens")))
    terms = normal(
        TITLE + " 3D satellite over earth orbita nave sonda orbital planet planeta espaco space"
    )
    info = {
        "id": ID,
        "tema": "satelite",
        "classe": "animacao",
        "titulo": TITLE,
        "termos": terms,
        "autor": f"Crossing · Blender Cycles · Textures reprojected and combined: {credits}",
        "pagina": maps["terra"]["pagina"],
        "status": "revisado",
    }
    with closing(conectar(root)) as db:
        # A read-only service must be able to open the catalog without WAL side files.
        db.execute("PRAGMA journal_mode=DELETE")
        registrar(db, root, info, raw, ".mp4", 1280, 720, 4.0)
        if not db.execute("SELECT 1 FROM itens WHERE id=? AND sha=?", (ID, sha)).fetchone():
            raise ValueError("Archive ID conflict")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--import-reviewed", action="store_true")
    a = parser.parse_args()
    if a.import_reviewed:
        register(a.stage)
    else:
        sources = build(a.stage, a.blender)
        digest = hashlib.sha256((a.stage / "orbit.mp4").read_bytes()).hexdigest()
        (a.stage / "source.json").write_text(
            json.dumps({"sha": digest, "sources": sources}), encoding="utf-8"
        )
