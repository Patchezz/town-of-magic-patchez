"""Pictures of the site: converted to WebP where that is smaller, with their size.

The pixel art (icons, sprites, maps) is stored as lossless WebP, so it is bit for bit
what the game draws. The large illustrations (the pages of the old PDF) may use lossy
WebP at quality 85 when that is smaller. A picture keeps its original file when WebP
would not make it smaller. The PDF edition does not use this: it prints the originals.

Encoding is the slow part of a build, so each result is cached in `.cache/pictures/`
(gitignored) under a hash of the source bytes and the encoder settings: a changed
picture or setting gets a new key, a stale result is never reused.
"""

import hashlib
import io
import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from townofmagic.paths import ROOT

LOSSY_DIRS = ("pdf/",)
LOSSY_QUALITY = 85
WORKERS = 8
CACHE = ROOT / ".cache" / "pictures"
CACHE_VERSION = f"webp-v1 lossless-q100-m4 lossy-q{LOSSY_QUALITY}-m4"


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


def choose(raw: bytes, *, lossy_ok: bool) -> tuple[int, int, bytes | None, bool]:
    """(width, height, WebP bytes or None to keep the original, lossy?) for a PNG."""
    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        width, height = im.size
        best: tuple[int, bytes | None, bool] = (len(raw), None, False)
        lossless = encode(im, lossy=False)
        if len(lossless) < best[0]:
            best = (len(lossless), lossless, False)
        if lossy_ok:
            lossy = encode(im, lossy=True)
            if len(lossy) < best[0]:
                best = (len(lossy), lossy, True)
    return width, height, best[1], best[2]


def write_atomic(path: Path, data: bytes) -> None:
    """Parallel builds share the cache: never leave a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def choose_cached(raw: bytes, *, lossy_ok: bool) -> tuple[int, int, bytes | None, bool]:
    key = hashlib.sha256(f"{CACHE_VERSION} {lossy_ok}\n".encode() + raw).hexdigest()
    meta_path, webp_path = CACHE / f"{key}.json", CACHE / f"{key}.webp"
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        data = webp_path.read_bytes() if meta["webp"] else None
        return meta["width"], meta["height"], data, meta["lossy"]
    except OSError, ValueError, KeyError:
        pass
    width, height, data, lossy = choose(raw, lossy_ok=lossy_ok)
    if data is not None:
        write_atomic(webp_path, data)  # before the meta file that points to it
    meta = {"width": width, "height": height, "webp": data is not None, "lossy": lossy}
    write_atomic(meta_path, json.dumps(meta).encode())
    return width, height, data, lossy


def convert_one(src: Path, dst: Path, rel: str, *, webp: bool) -> Picture:
    """Write the best version of `src` under `dst` (a folder) and describe it."""
    if webp and src.suffix.lower() == ".png":
        raw = src.read_bytes()
        width, height, data, lossy = choose_cached(
            raw, lossy_ok=rel.startswith(LOSSY_DIRS)
        )
    else:
        with Image.open(src) as im:  # the size is in the header: no decoding
            width, height = im.size
        data, lossy = None, False
    if data is None:
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        return Picture(rel, width, height, src.stat().st_size, "original")
    out_rel = Path(rel).with_suffix(".webp").as_posix()
    target = dst / out_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return Picture(out_rel, width, height, len(data), "lossy" if lossy else "lossless")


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
