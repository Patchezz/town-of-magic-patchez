"""Tier 2 (local only, `-m game`): boot the real game with the patch.

Compares the in-game values with the snapshot.

Needs the clean game: env TOM_GAME_DIR or mods/mclg/tests/local.toml (see conftest.py).
Never run in CI. The game is copied to a temp folder; the original is not touched.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
MOD_GAME = HERE.parent / "game"
OLD_FILES = [
    "initialize_variables_clothes",
    "initialize_variables_enemies",
    "location",
    "options",
    "procedures",
    "renpy_reset_day",
]

# each xdist worker boots its own copy of the game (the lint run and the value probe
# are independent, so they run side by side)
pytestmark = pytest.mark.game


def launcher(root: Path) -> list[str]:
    win = root / "lib" / "py3-windows-x86_64" / "python.exe"
    if sys.platform == "win32" and win.exists():
        return [str(win), "-O", "TownOfMagic.py", "."]
    sh = root / "TownOfMagic.sh"
    assert sh.exists(), "cannot find a launcher in the game folder"
    return ["bash", "TownOfMagic.sh"]


def run(root: Path, extra: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    env = dict(
        os.environ,
        SDL_VIDEODRIVER="dummy",
        SDL_AUDIODRIVER="dummy",
        RENPY_RENDERER="sw",
    )
    p = subprocess.Popen(
        launcher(root) + extra,
        cwd=root,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(p.pid)],
                capture_output=True,
                check=False,
            )
        else:
            p.kill()
        out, _ = p.communicate()
        pytest.fail(
            f"game did not finish within {timeout}s; output tail:\n{out[-2000:]}",
            pytrace=False,
        )
    return subprocess.CompletedProcess(p.args, p.returncode, out)


@pytest.fixture(scope="module")
def sandbox(
    game_dir: Path, tmp_path_factory: pytest.TempPathFactory, snapshot: dict[str, Any]
) -> Path:
    for n in OLD_FILES:
        f = game_dir / "game" / f"{n}.rpy"
        if f.exists() and "MCLG" in f.read_text(encoding="utf-8", errors="replace"):
            pytest.fail(
                f"{game_dir} already has the old full-copy MCLG mod installed "
                f"({n}.rpy). "
                "Point TOM_GAME_DIR at a clean game.",
                pytrace=False,
            )
    root = tmp_path_factory.mktemp("tom") / "game"
    shutil.copytree(
        game_dir,
        root,
        ignore=shutil.ignore_patterns(
            "saves", "log.txt", "errors.txt", "traceback.txt"
        ),
    )
    (root / "game" / "saves").mkdir(exist_ok=True)
    shutil.copytree(MOD_GAME, root / "game", dirs_exist_ok=True)
    shutil.copy(HERE / "zz_test_probe.rpy", root / "game")
    shutil.copy(
        HERE / "fixtures" / "game-0.77.5-targets.json",
        root / "game" / "zz_test_targets.json",
    )
    return root


@pytest.fixture(scope="module")
def result(sandbox: Path) -> dict[str, Any]:
    p = run(sandbox, [], timeout=180)
    out = sandbox / "zz_test_result.json"
    assert out.exists(), (
        "probe wrote no result (game crashed?). Output tail:\n" + p.stdout[-3000:]
    )
    loaded: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    return loaded


def test_game_values(snapshot: dict[str, Any], result: dict[str, Any]) -> None:
    problems = []
    for t in snapshot["targets"]:
        if not t.get("game"):
            continue
        key = f"{t['kind']}:{t['object']}.{t['attribute']}"
        got = result.get(key)
        if t["kind"] == "const":
            m = re.fullmatch(r"old=(\d+),new=(\d+)", str(got))
            ok = m is not None and int(m[1]) == 0 and int(m[2]) >= 1
        elif t["kind"] == "about":
            ok = got is True
        else:
            ok = got == t["expected"]
        if not ok:
            problems.append(f"{key}: expected {t['expected']!r}, in game {got!r}")
    assert not problems, "patch targets that did not take effect:\n" + "\n".join(
        problems[:40]
    )


def test_label_overrides(result: dict[str, Any]) -> None:
    for label in (
        "initialize_variables_enemies",
        "initialize_variables_clothes",
        "reset_day",
    ):
        assert result["overrides"].get(label) == f"mclg_{label}"


def test_lint(sandbox: Path) -> None:
    p = run(sandbox, ["lint"], timeout=300)
    assert p.returncode == 0, p.stdout[-2000:]
    mine = [
        ln
        for ln in p.stdout.splitlines()
        if "zz_mclg_patch" in ln or "zz_test_probe" in ln
    ]
    bad = [
        ln
        for ln in p.stdout.splitlines()
        if "Traceback" in ln or ln.startswith("Error") or "error:" in ln.lower()
    ]
    assert not mine and not bad, "\n".join((mine + bad)[:20])
