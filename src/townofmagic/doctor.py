"""Check that this machine can build, test and update the guide.

    uv run tom-doctor

Prints one line per requirement (OK / MISSING / optional) and exits 1 when something
needed for everyday work is missing. Nothing is installed or changed.
"""

import os
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from townofmagic.paths import ROOT


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    required: bool = True
    fix: str = ""


def _git(*args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=False
    )
    return done.stdout.strip()


def game_dir() -> str | None:
    """The game folder for extraction and game tests (env, else local.toml)."""
    if env := os.environ.get("TOM_GAME_DIR"):
        return env
    local = ROOT / "mods" / "mclg" / "tests" / "local.toml"
    if local.exists():
        data = tomllib.loads(local.read_text(encoding="utf-8"))
        return str(data.get("game_dir")) if data.get("game_dir") else None
    return None


def chromium_installed() -> bool:
    try:
        from playwright.sync_api import sync_playwright  # noqa: PLC0415

        with sync_playwright() as p:
            return Path(p.chromium.executable_path).exists()
    except Exception:  # any failure means "not usable"
        return False


def checks() -> list[Check]:
    py = sys.version_info
    game = game_dir()
    hooks = ROOT / ".git" / "hooks" / "pre-push"
    return [
        Check("Python 3.15+", py >= (3, 15), f"{py.major}.{py.minor}", fix="uv sync"),
        Check("uv", bool(shutil.which("uv")), shutil.which("uv") or "not on PATH"),
        Check("git", bool(shutil.which("git")), shutil.which("git") or "not on PATH"),
        Check(
            "Chromium for the PDF and browser tests",
            chromium_installed(),
            "playwright browser",
            fix="uv run playwright install chromium",
        ),
        Check(
            "branch",
            _git("branch", "--show-current") in ("dev", "main"),
            _git("branch", "--show-current") or "detached",
            required=False,
            fix="work on `dev`; `main` is written by tom-release",
        ),
        Check("git hooks installed", hooks.exists(), str(hooks.name), required=False),
        Check(
            "game folder (extraction, game tests)",
            bool(game) and Path(game or "").is_dir(),
            game or "TOM_GAME_DIR / mods/mclg/tests/local.toml not set",
            required=False,
            fix="set TOM_GAME_DIR, or game_dir in mods/mclg/tests/local.toml",
        ),
    ]


def main() -> int:
    results = checks()
    for c in results:
        mark = "OK" if c.ok else ("MISSING" if c.required else "optional")
        extra = f"  -> {c.fix}" if not c.ok and c.fix else ""
        print(f"{mark:9}{c.name}: {c.detail}{extra}")
    bad = [c for c in results if c.required and not c.ok]
    print("ready" if not bad else f"{len(bad)} required item(s) missing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
