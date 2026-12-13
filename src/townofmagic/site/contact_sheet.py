"""Write an HTML contact sheet of every image tracked in the repo (for the SFW review).

    uv run tom-contact-sheet --out <file.html>

Images are referenced by relative path, so the sheet works when opened from disk.
Folders named EVENT come first. Nothing personal is written into the sheet.
"""

import argparse
import html
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from townofmagic.paths import ROOT

EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


def tracked_images() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [ROOT / p for p in out if Path(p).suffix.lower() in EXT]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    groups: dict[str, list[Path]] = defaultdict(list)
    for p in tracked_images():
        groups[p.parent.relative_to(ROOT).as_posix()].append(p)
    order = sorted(groups, key=lambda g: (Path(g).name != "EVENT", g))
    out_dir = a.out.resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)
    total = sum(len(v) for v in groups.values())
    parts = [
        "<!DOCTYPE html><meta charset=utf-8><title>Image review</title>",
        (
            "<style>body{font:13px sans-serif;background:#222;color:#ddd;margin:16px}"
            "h2{margin:28px 0 6px;border-bottom:1px solid #555}"
            ".g{display:flex;flex-wrap:wrap;gap:8px}"
            ".c{width:150px;text-align:center;word-break:break-all;font-size:11px}"
            ".c img{max-width:150px;max-height:150px;background:#888;display:block;"
            "margin:0 auto 2px}</style>"
        ),
        f"<h1>{total} images in the repository</h1>",
        (
            "<p>EVENT images come first. Check every image is SFW and every character"
            " looks clearly adult.</p>"
        ),
    ]
    for g in order:
        parts.append(f"<h2>{html.escape(g)} ({len(groups[g])})</h2><div class=g>")
        for p in sorted(groups[g]):
            rel = p.relative_to(out_dir, walk_up=True).as_posix()
            name = html.escape(p.relative_to(ROOT).as_posix())
            parts.append(
                f'<div class=c><a href="{html.escape(rel)}"><img loading=lazy '
                f'src="{html.escape(rel)}"></a>{name}</div>'
            )
        parts.append("</div>")
    a.out.write_text("\n".join(parts), encoding="utf-8", newline="\n")
    print(f"{total} images -> {a.out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
