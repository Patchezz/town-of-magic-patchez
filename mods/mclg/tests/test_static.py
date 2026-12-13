"""Tier 1: checks the patch file against the facts snapshot. No game needed."""

import ast
import re
import textwrap
from pathlib import Path
from typing import Any

import pytest

from townofmagic.mclg.sim import Env, fmt, run_item_block

type Target = dict[str, Any]
type Snapshot = dict[str, Any]

PATCH = Path(__file__).resolve().parents[1] / "game" / "zz_mclg_patch.rpy"
TEXT = PATCH.read_text(encoding="utf-8")
LINES = TEXT.split("\n")


def block_after(header: str, indent: int) -> str:
    """Body (lines indented deeper than `indent`) after the line starting `header`."""
    i = next(k for k, ln in enumerate(LINES) if ln.startswith(header))
    out = []
    for ln in LINES[i + 1 :]:
        if ln.strip() and len(ln) - len(ln.lstrip()) <= indent:
            break
        out.append(ln)
    return textwrap.dedent("\n".join(out))


INIT = block_after("init 999 python:", 0)
CLOTHES = block_after(
    "    python:", 4
)  # first python: block (inside the clothes label)


@pytest.fixture(scope="module")
def env() -> Env:
    """Namespace with the patch's tables and helper functions loaded."""
    e = Env()
    for node in ast.parse(INIT).body:
        if isinstance(node, (ast.Import, ast.FunctionDef, ast.Assign)):
            exec(compile(ast.Module([node], []), "<patch>", "exec"), e)
    return e


def targets(snapshot: Snapshot, kind: str) -> list[Target]:
    return [t for t in snapshot["targets"] if t["kind"] == kind]


def test_patch_parses() -> None:
    ast.parse(INIT)
    ast.parse(CLOTHES)
    for m in re.finditer(r"^\s+\$ (.*)$", TEXT, re.MULTILINE):
        ast.parse(m.group(1))


def test_snapshot_has_no_missing_targets(snapshot: Snapshot) -> None:
    bad = [
        t
        for t in snapshot["targets"]
        if t["original"] == "<missing>" or t.get("count", 1) is None
    ]
    assert not bad, (
        "targets missing from this game version (renamed/removed?): "
        + ", ".join(f"{t['kind']}:{t['object']}" for t in bad)
    )


def test_rewards(snapshot: Snapshot, env: Env) -> None:
    tgt = {t["object"]: t for t in targets(snapshot, "reward")}
    assert set(tgt) == set(env["MCLG_REWARD_ENEMIES"]), (
        "patch and snapshot disagree on which enemies change"
    )
    for name, t in tgt.items():
        original = eval(t["original"], env)
        got = env["mclg_scale_reward"](original, env["MCLG_SOUL_GEMS"].get(name))
        assert fmt(got) == t["expected"], name
    assert set(env["MCLG_SOUL_GEMS"]) <= set(tgt)


def test_new_items(snapshot: Snapshot, env: Env) -> None:
    items: dict[str, dict[str, Any]] = {}
    for t in targets(snapshot, "new_item"):
        items.setdefault(t["object"], {})[t["attribute"]] = t["expected"]
    got = run_item_block(CLOTHES, list(items))
    assert set(got) == set(items)
    for name, attrs in items.items():
        assert set(got[name]) == set(attrs), f"{name}: attributes differ"
        for attr, expected in attrs.items():
            assert fmt(got[name][attr]) == expected, f"{name}.{attr}"
    assert all(t["original"] == "<undefined>" for t in targets(snapshot, "new_item"))


def test_constants(snapshot: Snapshot, env: Env) -> None:
    want = {
        (t["object"], int(t["original"]), int(t["expected"]), t["count"])
        for t in targets(snapshot, "const")
    }
    assert {tuple(x) for x in env["MCLG_CONST_PATCHES"]} == want


def test_const_helper_works(env: Env) -> None:
    def f(a: int) -> list[int]:
        return [(10000 - a), 5]

    helper = env["mclg_patch_int_const"]
    env["renpy"] = type("R", (), {"write_log": staticmethod(lambda m: None)})
    assert helper(f, 10000, 4000, 1)
    assert f(1) == [3999, 5]
    assert not helper(f, 7, 8, 1)  # wrong count: left alone


def test_about(snapshot: Snapshot, env: Env) -> None:
    (t,) = targets(snapshot, "about")
    assert env["MCLG_ABOUT_ANCHOR"] == t["anchor"]
    assert t["expected"] in env["MCLG_ABOUT_INSERT"]


def test_reset_day(snapshot: Snapshot, env: Env) -> None:
    want: dict[str, list[tuple[Any, Any]]] = {}
    for t in snapshot["targets"]:
        if t["kind"] == "reset_day_guard":
            want[t["object"]] = []
        elif t["kind"] == "reset_day_op":
            want[t["attribute"]].append((t["expected"], t["object"]))
    got = {g: [tuple(o) for o in ops] for g, ops in env["MCLG_RESET_DAY"]}
    assert got == want


def test_label_overrides_cover_wrapped_labels() -> None:
    for label in (
        "initialize_variables_enemies",
        "initialize_variables_clothes",
        "reset_day",
    ):
        assert f'"{label}": "mclg_{label}"' in TEXT
        assert re.search(rf"^label mclg_{label}\b", TEXT, re.MULTILINE)


def test_patch_targets_exist_in_snapshot(snapshot: Snapshot, env: Env) -> None:
    known = {t["object"] for t in snapshot["targets"]} | {
        t["attribute"] for t in snapshot["targets"] if t["kind"] == "reset_day_op"
    }
    used = (
        set(env["MCLG_REWARD_ENEMIES"])
        | set(env["MCLG_SOUL_GEMS"])
        | {c[0] for c in env["MCLG_CONST_PATCHES"]}
    )
    for guard, ops in env["MCLG_RESET_DAY"]:
        used |= {guard} | {n for _, n in ops}
    assert not (used - known), (
        f"patch touches names that are not in the snapshot: {sorted(used - known)}"
    )
