#!/usr/bin/env python3
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""pre-push hook entry: run the game tests; FAIL (not skip) without a game.

Runs `uv run pytest mods -m game` with MCLG_REQUIRE_GAME=1.
"""

import os
import subprocess
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent

HELP = (
    "Town of Magic game folder not found. Set the environment variable "
    "TOM_GAME_DIR to the folder that contains TownOfMagic.exe, or create "
    "mods/mclg/tests/local.toml (gitignored) with:\n"
    '    game_dir = "<path to the game folder>"'
)


def game_dir() -> Path | None:
    cand = os.environ.get("TOM_GAME_DIR")
    local = HERE / "local.toml"
    if not cand and local.is_file():
        cand = tomllib.loads(local.read_text(encoding="utf-8")).get("game_dir")
    if not cand:
        return None
    p = Path(cand)
    return p if (p / "game").is_dir() and (p / "renpy").is_dir() else None


def main() -> int:
    if game_dir() is None:
        print("mod-game-tests: " + HELP, file=sys.stderr)
        return 1
    env = dict(os.environ, MCLG_REQUIRE_GAME="1")
    # parallel settings come from addopts in pyproject.toml; -m replaces its marker
    cmd = ["uv", "run", "pytest", "mods", "-m", "game", "-q"]
    return subprocess.call(cmd, cwd=HERE.parents[2], env=env)


if __name__ == "__main__":
    sys.exit(main())
