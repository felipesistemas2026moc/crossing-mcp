"""Prepare a new read-only local asset pack after the offline GLB bake. No downloads."""

import hashlib, json, shutil, sys
from pathlib import Path
import cv2 as cv
import numpy as np


def build(root, out):
    out.mkdir(parents=True, exist_ok=False)
    (out / "fontes").mkdir()
    idx = {}

    def add(f):
        idx[str(f.relative_to(out).as_posix())] = hashlib.sha256(f.read_bytes()).hexdigest()

    for model in ("iss", "juno"):
        (out / model).mkdir()
        src = root / (model + ".glb")
        if src.read_bytes()[:4] != b"glTF":
            raise ValueError(model)
        shutil.copyfile(src, out / "fontes" / src.name)
        add(out / "fontes" / src.name)
        for i in range(96):
            f = root / model / f"{i:03}.png"
            img = cv.imread(str(f), -1)
            assert_size = img is not None and img.shape == (720, 720, 4) and img.dtype == np.uint8
            if (
                not assert_size
                or np.count_nonzero(img[:, :, 3]) < 500
                or np.any(img[[0, -1], :, 3])
                or np.any(img[:, [0, -1], 3])
            ):
                raise ValueError(f"Invalid or cropped frame: {f}")
            shutil.copyfile(f, out / model / f.name)
            add(out / model / f.name)
    moon = cv.imread(str(root / "luna.tif"), -1)
    mars = np.fromfile(root / "mola.img", ">i2").reshape(2880, 5760)
    for name, arr in [
        ("lua", moon),
        ("marte", np.roll((mars.astype(np.int32) + 32768).astype("uint16"), 2880, axis=1)),
    ]:
        if arr is None or arr.shape != (2880, 5760) or arr.dtype != np.uint16:
            raise ValueError(name)
        f = out / (name + ".png")
        if not cv.imwrite(str(f), arr) or not np.array_equal(cv.imread(str(f), -1), arr):
            raise ValueError(name)
        add(f)
    (out / "index.json").write_text(json.dumps(idx, sort_keys=True), "utf-8")
    print(len(idx), "verified files")


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]))
