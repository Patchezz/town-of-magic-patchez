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

from townofmagic.mclg.sim import Env, fmt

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
    # Ren'Py keeps saves and the persistent file in the user's profile (%APPDATA% / ~),
    # not in the game folder: point that at the sandbox so a test can never touch the
    # real saves of the person running it
    profile = root.parent / "profile"
    profile.mkdir(exist_ok=True)
    env = dict(
        os.environ,
        SDL_VIDEODRIVER="dummy",
        SDL_AUDIODRIVER="dummy",
        RENPY_RENDERER="sw",
        APPDATA=str(profile),
        HOME=str(profile),
        XDG_DATA_HOME=str(profile),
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
    (root / "game" / "zz_test_targets.json").write_text(
        json.dumps(snapshot), encoding="utf-8"
    )
    return root


@pytest.fixture(scope="module")
def booted(sandbox: Path) -> subprocess.CompletedProcess[str]:
    return run(sandbox, [], timeout=120)


@pytest.fixture(scope="module")
def result(sandbox: Path, booted: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    out = sandbox / "zz_test_result.json"
    assert out.exists(), (
        "probe wrote no result (game crashed?). Output tail:\n" + booted.stdout[-3000:]
    )
    loaded: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    return loaded


@pytest.fixture(scope="module")
def more(sandbox: Path, result: dict[str, Any]) -> dict[str, Any]:
    """Second probe file: switches, outfits, screens, save."""
    out = sandbox / "zz_test_result2.json"
    assert out.exists(), "probe wrote no second result (crashed after the first?)"
    loaded: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    return loaded


# which switch controls which target kind
def reverted(t: dict[str, Any], off: set[str]) -> bool:
    return (
        (t["kind"] == "const" and "treasure" in off)
        or (t["kind"] == "extra_value" and "glace" in off)
        or (t["kind"] == "lust" and "lust" in off)
    )


def expected_reward(t: dict[str, Any], off: set[str]) -> str:
    """The reward list with the switches in `off` undone (coin/xp/sp or soul gems)."""
    orig, new = eval(t["original"], Env()), eval(t["expected"], Env())
    out = []
    for (item, o), (_item, n) in zip(orig, new, strict=True):
        gem = fmt(item) == "i_soul_gem"
        out.append((item, o if ("soul_gems" if gem else "rewards") in off else n))
    return fmt(out)


def check_target(t: dict[str, Any], got: object, off: set[str]) -> str | None:
    """None if the in-game value `got` is right with the switches `off`, else why."""
    kind = t["kind"]
    undone = reverted(t, off)
    if kind in ("reward", "reward_shared"):
        want: Any = expected_reward(t, off)
    elif kind == "const":
        m = re.fullmatch(r"old=(\d+),new=(\d+)", str(got))
        ok = m is not None and (
            (int(m[1]) >= 1 and int(m[2]) == 0)
            if undone
            else (int(m[1]) == 0 and int(m[2]) >= 1)
        )
        return None if ok else f"constants {got!r}, switches off: {sorted(off)}"
    elif kind == "about":
        return None if got is True else f"credit line missing ({got!r})"
    elif kind == "lust":
        # the same attack can be listed twice (two branches of the game's script); the
        # enemy only has the branch that is active
        values = set(t["original" if undone else "expected"].split(","))
        have = str(got).split(",") if got else []
        # (an attack that exists only in some game states is empty here: see
        # test_lust_attacks_that_need_a_game_state)
        ok = set(have) <= values
        return None if ok else f"lust {got!r}, wanted one of {sorted(values)}"
    else:
        want = t["original"] if undone else t["expected"]
    return None if got == want else f"expected {want!r}, in game {got!r}"


def check_lust_runtime(
    snapshot: dict[str, Any], runtime: list[list[str]], off: set[str]
) -> list[str]:
    """No enemy move may have a lust value other than the vanilla or doubled one: this
    catches attacks the rule hits that the snapshot (the game scan) does not list."""
    allowed: dict[str, set[str]] = {}
    for t in snapshot["targets"]:
        if t["kind"] == "lust":
            vals = t["original" if "lust" in off else "expected"].split(",")
            allowed.setdefault(t["attribute"], set()).update(vals)
    return [
        f"{enemy} {attack} = {value}"
        for enemy, attack, value in runtime
        if value not in allowed.get(attack, set())
    ]


def test_game_values(snapshot: dict[str, Any], result: dict[str, Any]) -> None:
    problems = []
    for t in snapshot["targets"]:
        if not t.get("game"):
            continue
        key = f"{t['kind']}:{t['object']}.{t['attribute']}"
        why = check_target(t, result.get(key), set())
        if why:
            problems.append(f"{key}: {why}")
    problems += check_lust_runtime(snapshot, result["lust_runtime"], set())
    assert not problems, "patch targets that did not take effect:\n" + "\n".join(
        problems[:40]
    )


def test_every_switch_undoes_exactly_its_change(
    snapshot: dict[str, Any], more: dict[str, Any]
) -> None:
    """All off, each one off, all on again: values follow the switches, nothing else."""
    scenarios = more["scenarios"]
    assert "error" not in scenarios, scenarios
    keys: list[str] = more["features"]
    plan = {"all_off": set(keys), "all_on": set()} | {f"off_{k}": {k} for k in keys}
    assert set(plan) == set(scenarios)
    problems: list[str] = []
    for name, off in plan.items():
        values = scenarios[name]
        for t in snapshot["targets"]:
            if not t.get("game"):
                continue
            key = f"{t['kind']}:{t['object']}.{t['attribute']}"
            why = check_target(t, values.get(key), off)
            if why:
                problems.append(f"[{name}] {key}: {why}")
        problems += [
            f"[{name}] unexpected lust move: {x}"
            for x in check_lust_runtime(snapshot, values["lust_runtime"], off)
        ]
    assert not problems, "\n".join(problems[:40])


def test_most_lust_attacks_are_live_in_a_new_game(
    snapshot: dict[str, Any], result: dict[str, Any]
) -> None:
    """Guards the check above (an empty value passes it): the rule must reach them."""
    lust = [t for t in snapshot["targets"] if t["kind"] == "lust"]
    live = [t for t in lust if result.get(f"lust:{t['object']}.{t['attribute']}")]
    assert len(live) >= len(lust) - 6 and len(live) >= 10, (
        f"only {len(live)} of {len(lust)} lust attacks exist in a new game"
    )


def test_lust_attacks_that_need_a_game_state(
    snapshot: dict[str, Any], result: dict[str, Any], more: dict[str, Any]
) -> None:
    """Attacks that exist only in some game states (Liam while possessed, Master
    Cyclopus after the mind flayer): proven with the state forced and the enemies
    re-initialised."""
    forced = more["forced"]
    assert "error" not in forced, forced
    problems = []
    for t in snapshot["targets"]:
        if t["kind"] != "lust" or result.get(f"lust:{t['object']}.{t['attribute']}"):
            continue
        orig, new = set(t["original"].split(",")), set(t["expected"].split(","))
        for state, want in (
            ("on", new),
            ("off", orig),
            ("on_again", new),
            ("reinit", new),
        ):
            have = {
                v for a, v in forced[state].get(t["object"], []) if a == t["attribute"]
            }
            if not have or not have <= want:
                who = f"{t['object']} {t['attribute']} [{state}]"
                problems.append(f"{who}: {sorted(have)}, wanted {sorted(want)}")
    assert not problems, "\n".join(problems)


def test_outfits_switch(more: dict[str, Any]) -> None:
    o = more["outfits"]
    assert "error" not in o, o
    assert o["off"] == [], "switch off still gave the outfits"
    ops = {tuple(x) for x in o["on"]}
    assert ("add", "i_topless") in ops
    assert ("add", "i_speedster") in ops
    assert ("add", "i_demonicpantiesonly") in ops
    assert ("rem", "i_nude") in ops  # the original's add-then-remove trick is kept
    assert len(o["on"]) == 16


def test_mod_screens_render_and_the_button_appears(
    sandbox: Path, more: dict[str, Any]
) -> None:
    s = more["screens"]
    assert "error" not in s, s
    assert s["button_after_preferences"], "no MCLG button in the game menu"
    assert s["menu_shown"]
    assert s["button_after_menu"]
    assert s["lust_after_toggles"] is True
    shots = {  # for a human to look at (work/ is gitignored) and for tom-mclg-shots
        "zz_test_screen.png": "last-menu-screenshot.png",
        "zz_shot_menu.png": "shot-menu.png",
        "zz_shot_menu_plain.png": "shot-menu-plain.png",
    }
    for name, target in shots.items():
        if (sandbox / name).exists():
            out = HERE.parents[2] / "work" / target
            out.parent.mkdir(exist_ok=True)
            shutil.copy(sandbox / name, out)


def test_right_click_menu_gets_the_button_and_the_button_opens_the_page(
    more: dict[str, Any],
) -> None:
    """The game's real `_game_menu` (what a right-click runs): the button is there on
    the first screen, pressing it shows the mod's page, and the button stays there."""
    r = more["rightclick"]
    assert "error" not in r, r
    assert "never_opened" not in r, "the game menu never came up"
    assert r["screens"], "no known game menu screen was showing"
    assert r["button_first"], (
        f"no MCLG button on the menu's first screen {r['screens']}"
    )
    assert r["page_shown"], "pressing the button did not show the mod's page"
    assert r["button_still"]


def test_tests_never_touch_the_real_save_folder(
    sandbox: Path, result: dict[str, Any]
) -> None:
    where = Path(result["savedir"]).resolve()
    assert sandbox.parent.resolve() in where.parents, f"saves go to {where}"


def test_save_works_with_the_mod_state(more: dict[str, Any]) -> None:
    s = more["save"]
    assert "error" not in s, s
    assert s["saved"], "the game could not write a save"
    assert s["state_keys"] > 0, "the mod recorded nothing to undo"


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
