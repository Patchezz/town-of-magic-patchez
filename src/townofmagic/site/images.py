"""Pictures of the site: converted to WebP where that is smaller, with their size.

The pixel art (icons, sprites, maps) is stored as lossless WebP, so it is bit for bit
what the game draws. The large illustrations (the pages of the old PDF) may use lossy
WebP at quality 85 when that is smaller. A picture keeps its original file when WebP
would not make it smaller. The PDF edition does not use this: it prints the originals.
"""

import io
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

LOSSY_DIRS = ("pdf/",)
LOSSY_QUALITY = 85
WORKERS = 8


@dataclass(frozen=True)
class Picture:
    """A picture as it is served: its path under assets/, pixel size and file size."""

    rel: str
    width: int
    height: int
    size: int
    kind: str  # "original", "lossless" or "lossy"


def encode(im: Image.Image, *, lossy: bool) -> bytes:
    buf = io.BytesIO()
    if lossy:
        im.save(buf, "WEBP", quality=LOSSY_QUALITY, method=4)
    else:
        im.save(buf, "WEBP", lossless=True, quality=100, method=4)
    return buf.getvalue()


def convert_one(src: Path, dst: Path, rel: str, *, webp: bool) -> Picture:
    """Write the best version of `src` under `dst` (a folder) and describe it."""
    original = src.stat().st_size
    with Image.open(src) as im:
        im.load()
        width, height = im.size
        best: tuple[int, bytes | None, bool] = (original, None, False)
        if webp and src.suffix.lower() == ".png":
            lossless = encode(im, lossy=False)
            if len(lossless) < best[0]:
                best = (len(lossless), lossless, False)
            if rel.startswith(LOSSY_DIRS):
                lossy = encode(im, lossy=True)
                if len(lossy) < best[0]:
                    best = (len(lossy), lossy, True)
    size, data, lossy_win = best
    if data is None:
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        return Picture(rel, width, height, size, "original")
    out_rel = Path(rel).with_suffix(".webp").as_posix()
    target = dst / out_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return Picture(out_rel, width, height, size, "lossy" if lossy_win else "lossless")


def convert_all(
    root: Path, out: Path, rels: set[str], *, webp: bool
) -> dict[str, Picture]:
    """Copy (or convert) every picture of `rels` (paths under `root`/assets) into
    `out`/assets. Returns what is served for each."""
    names = sorted(rels)

    def one(rel: str) -> Picture:
        return convert_one(root / "assets" / rel, out / "assets", rel, webp=webp)

    with ThreadPoolExecutor(WORKERS) as pool:
        return dict(zip(names, pool.map(one, names), strict=True))
