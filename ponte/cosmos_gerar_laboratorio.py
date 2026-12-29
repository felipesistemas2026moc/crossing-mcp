"""Operator CLI. Render demonstration clips locally, then import after inspection."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from cosmos_biblioteca import ITENS, PREFIXO
from cosmos_importar import conectar, normal, registrar

W, H, FPS, SECONDS = 1280, 720, 24, 6
FRAMES = FPS * SECONDS


def _render(key, path):
    import cosmos_laboratorio
    import midia

    fn = cosmos_laboratorio.preparar({"tema": key, "semente": 42}, W, H)
    args = midia.BASE + [
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "15",
        "-threads",
        "3",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-n",
        str(path),
    ]
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as proc:
        try:
            for i in range(FRAMES):
                proc.stdin.write(fn(i / (FRAMES - 1)).tobytes())
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Video encoding failed")


def validar(path, frames=FRAMES):
    import cv2 as cv

    stream = cv.VideoCapture(str(path))
    try:
        if not stream.isOpened() or abs(stream.get(cv.CAP_PROP_FPS) - FPS) > 0.001:
            raise ValueError("Invalid clip or frame rate")
        digests = set()
        for _ in range(frames):
            ok, frame = stream.read()
            if not ok or frame.shape != (H, W, 3):
                raise ValueError("Invalid frame")
            digests.add(hashlib.sha256(frame).digest())
        if stream.read()[0] or len(digests) < frames * 0.9:
            raise ValueError("Unexpected length or too many repeated frames")
        return len(digests)
    finally:
        stream.release()


def produzir(dst, key):
    path = dst / (key + ".mp4")
    if path.exists():
        raise FileExistsError(path)
    with tempfile.TemporaryDirectory(dir=dst) as temp:
        tmp = Path(temp) / path.name
        _render(key, tmp)
        unique = validar(tmp)
        sha = hashlib.sha256(tmp.read_bytes()).hexdigest()
        tmp.replace(path)
    return {"id": key, "sha": sha, "distintos": unique}


def importar(dst, root, keys):
    # Verify against the operator's reviewed manifest before changing the archive.
    from contextlib import closing

    records = json.loads((dst / "manifest.json").read_text(encoding="utf-8"))
    checks = {row["id"]: row["sha"] for row in records}
    for k in keys:
        path = dst / (k + ".mp4")
        if path.is_symlink() or path.stat().st_size > 400 * 1024**2:
            raise ValueError("Invalid clip")
        if hashlib.sha256(path.read_bytes()).hexdigest() != checks[k]:
            raise ValueError("Clip changed after rendering")
        validar(path)
    with closing(conectar(root)) as db:
        # A read-only service must be able to open the catalog without WAL side files.
        db.execute("PRAGMA journal_mode=DELETE")
        for k in keys:
            row = db.execute("SELECT sha FROM itens WHERE id=?", (PREFIXO + k,)).fetchone()
            if row and row[0] != checks[k]:
                raise ValueError("Existing ID differs. Review before replacing.")
        for k in keys:
            group, pt, en, terms = ITENS[k]
            info = {
                "id": PREFIXO + k,
                "tema": k,
                "classe": "animacao",
                "titulo": pt,
                "autor": "Crossing · CPU lab v1 · seed 42",
                "status": "revisado",
                "termos": normal(f"{group} {pt} {en} {terms} {k}"),
            }
            blob = (dst / (k + ".mp4")).read_bytes()
            if hashlib.sha256(blob).hexdigest() != checks[k]:
                raise ValueError("Clip changed during import")
            registrar(db, root, info, blob, ".mp4", W, H, SECONDS)
            if not db.execute(
                "SELECT 1 FROM itens WHERE sha=? AND id=?", (checks[k], PREFIXO + k)
            ).fetchone():
                raise ValueError("Conflicting duplicate in archive")


def main():
    import cv2 as cv

    cv.setNumThreads(1)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", type=Path)
    cli.add_argument("--only", nargs="+", choices=ITENS)
    cli.add_argument("--import-reviewed", type=Path, metavar="ARCHIVE")
    args = cli.parse_args()
    keys = list(dict.fromkeys(args.only or ITENS))
    if args.import_reviewed:
        importar(args.stage, args.import_reviewed, keys)
        return
    args.stage.mkdir(parents=True, exist_ok=False)
    records = []
    for k in keys:
        row = produzir(args.stage, k)
        print(k, row["distintos"], flush=True)
        records.append(row)
        (args.stage / "manifest.json").write_text(json.dumps(records, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
