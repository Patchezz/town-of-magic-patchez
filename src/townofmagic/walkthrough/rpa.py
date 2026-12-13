"""Minimal, safe RPA-3.0 reader and extractor.

The archive index is a pickle; it is loaded with an Unpickler that refuses to
resolve any class, so only plain containers/str/bytes/int can be produced.
"""

import argparse
import io
import pickle
import re
import zlib
from pathlib import Path
from typing import override

type RpaIndex = dict[str, tuple[int, int, bytes]]
"""name -> (offset, length, prefix bytes)"""


class SafeUnpickler(pickle.Unpickler):
    @override
    def find_class(self, module: str, name: str) -> type:
        msg = f"blocked class {module}.{name}"
        raise pickle.UnpicklingError(msg)


def read_index(path: Path) -> RpaIndex:
    with path.open("rb") as f:
        header = f.readline().decode("latin-1").split()
        if header[0] != "RPA-3.0":
            raise SystemExit(f"unsupported archive {header[0]}")
        offset, key = int(header[1], 16), int(header[2], 16)
        f.seek(offset)
        index = SafeUnpickler(io.BytesIO(zlib.decompress(f.read()))).load()
    out: RpaIndex = {}
    for raw_name, parts in index.items():
        name = raw_name.decode("utf-8") if isinstance(raw_name, bytes) else raw_name
        p = parts[0]
        off, ln = p[0] ^ key, p[1] ^ key
        prefix = p[2] if len(p) > 2 else b""
        if isinstance(prefix, str):
            prefix = prefix.encode("latin-1")
        out[name] = (off, ln, prefix)
    return out


def read_member(f: io.BufferedReader, entry: tuple[int, int, bytes]) -> bytes:
    """The full contents of one archive member."""
    off, ln, prefix = entry
    f.seek(off)
    return prefix + f.read(ln - len(prefix))


def safe_target(root: Path, name: str) -> Path | None:
    """`root/name`, or None when the member would land outside `root`."""
    dest = (root / name).resolve()
    return dest if dest.is_relative_to(root.resolve()) else None


def extract_all(
    archive: Path,
    outdir: Path,
    *,
    exts: tuple[str, ...] | None = None,
    match: re.Pattern[str] | None = None,
) -> int:
    """Write the selected members under `outdir`; returns how many were written."""
    count = 0
    with archive.open("rb") as f:
        for name, entry in read_index(archive).items():
            if (exts and not name.endswith(exts)) or (match and not match.search(name)):
                continue
            dest = safe_target(outdir, name)
            if dest is None:
                print("skip unsafe path", name)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(read_member(f, entry))
            count += 1
    return count


def main() -> None:
    ap = argparse.ArgumentParser(description="Extract or list an RPA-3.0 archive.")
    ap.add_argument("archive", type=Path)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--ext", help="comma separated suffixes, e.g. .rpy,.rpyc")
    ap.add_argument("--match", help="regular expression for member names")
    a = ap.parse_args()
    exts = tuple(a.ext.split(",")) if a.ext else None
    rx: re.Pattern[str] | None = re.compile(a.match) if a.match else None
    if a.list:
        for name, (_, ln, _) in sorted(read_index(a.archive).items()):
            if exts is None or name.endswith(exts):
                print(ln, name)
        return
    print("extracted", extract_all(a.archive, a.outdir, exts=exts, match=rx))


if __name__ == "__main__":
    main()
