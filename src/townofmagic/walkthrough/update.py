"""Refresh everything that comes from the game files, for a new game version.

    uv run tom-update --game "D:/Games/Town_of_Magic-pc/game" --unrpyc path/to/unrpyc

Steps
  1. unpack scripts.rpa (only .rpyc)        -> <work>/game/
  2. decompile with unrpyc                  -> <work>/game/*.rpy
  3. tom-extract                            -> data/generated/*.yaml (+ versions/<v>/)
  4. extract_images                         -> assets/game, assets/char

unrpyc: https://github.com/CensoredUsername/unrpyc (git clone it once; stock, v2.0.4).
After updating, run `uv run tom-build --check`: links to things the new version renamed
or removed are reported, so you know which content files need attention.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from townofmagic.paths import GENERATED, GUIDE, ROOT
from townofmagic.walkthrough import extract, extract_images
from townofmagic.walkthrough.rpa import extract_all


def unpack_scripts(game: Path, dest: Path) -> int:
    """Unpack the compiled scripts of `scripts.rpa` into `dest`."""
    n = extract_all(game / "scripts.rpa", dest, exts=(".rpyc",))
    print(f"unpacked {n} compiled scripts")
    return n


def decompile(unrpyc: Path, work: Path, python: str | None = None) -> None:
    """Run unrpyc (a separate checkout, never imported) on the unpacked scripts.

    Works on this project's Python 3.15 through `unrpyc_site/sitecustomize.py`, which
    fixes unrpyc's import hook without editing the checkout; `python` can name another
    interpreter if you prefer one.
    """
    env = {
        **os.environ,
        "PYTHONPATH": str(Path(__file__).parent / "unrpyc_site"),
        "TOM_UNRPYC_CHECKOUT": str(unrpyc.resolve()),
    }
    cmd = [
        python or sys.executable,
        "-s",
        str(unrpyc / "unrpyc.py"),
        "-c",
        str(work),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, env=env)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", required=True, type=Path, help="the game's game/ folder")
    ap.add_argument("--unrpyc", required=True, type=Path, help="unrpyc checkout")
    ap.add_argument("--unrpyc-python", default=None, help="interpreter for unrpyc")
    ap.add_argument("--work", type=Path, default=ROOT / "work" / "game")
    ap.add_argument(
        "--game-version", default=None, help="e.g. 0.77.5 (else from the game)"
    )
    ap.add_argument(
        "--allow-modded", action="store_true", help="accept loose scripts (a mod)"
    )
    ap.add_argument("--skip-images", action="store_true")
    a = ap.parse_args(argv)
    source = extract.check_not_modded(a.game, allow_modded=a.allow_modded)
    a.work.mkdir(parents=True, exist_ok=True)
    unpack_scripts(a.game, a.work)
    decompile(a.unrpyc, a.work, a.unrpyc_python)
    extract.run(a.work, GENERATED, version=a.game_version, snapshot=True, source=source)
    if not a.skip_images:
        extract_images.game_assets(a.game, GUIDE / "assets")
    print("done - now run: uv run tom-build --check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
