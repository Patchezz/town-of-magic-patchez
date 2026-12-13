"""Write fixtures/game-<version>-targets.json: the facts the MCLG patch touches.

    uv run python -m townofmagic.mclg.snapshot --game <decompiled game dir> \\
        --reference <dir with the ported mod .rpy files> \\
        --out fixtures/game-0.77.5-targets.json
    uv run python -m townofmagic.mclg.snapshot --game <new game dir> \\
        --from-snapshot fixtures/game-0.77.5-targets.json \\
        --out fixtures/game-0.78-targets.json

--game must hold the game's .rpy sources (the clean game ships them inside
scripts.rpa; unpack and decompile with walkthrough/tools/rpa.py + unrpyc). The
snapshot stores facts only (names, attribute names and values as text), never
blocks of game code.

With --from-snapshot the expected values of an older snapshot are kept and only
the "original" values are re-read from the new game. A target whose object is
gone is written as "<missing>": the tests then fail and name it (renamed or
removed by the game update).
"""

import argparse
import difflib
import json
import re
import sys
from pathlib import Path
from typing import Any
lazy from collections.abc import Sequence

from townofmagic.mclg.sim import Env, fmt, has_expr, run_item_block

MISSING, UNDEFINED = "<missing>", "<undefined>"
REWARD_RX = re.compile(r"^\s*(e_\w+)\.reward\s*=\s*(.*?)\s*$")
COMPARABLE_ATTRS = (
    "order",
    "properties",
    "rarity",
    "cost",
    "extra",
    "equip_extra",
    "equip_attribure_dict",
)

type Target = dict[str, Any]
type Snapshot = dict[str, Any]


def read(p: Path) -> list[str]:
    return (
        p.read_text(encoding="utf-8", errors="replace")
        .replace("\r\n", "\n")
        .split("\n")
    )


def canon(expr: str) -> str:
    """Canonical text of a Python literal expression (evaluated on symbols only)."""
    return fmt(eval(expr, Env()))  # noqa: S307 - the Env holds only symbolic stand-ins


def rewards(lines: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for ln in lines:
        m = REWARD_RX.match(ln)
        if m:
            out[m.group(1)] = canon(m.group(2))
    return out


def all_text(game: Path) -> str:
    return "\n".join("\n".join(read(p)) for p in sorted(game.glob("*.rpy")))


def function_consts(game: Path, func: str, const: int) -> int | None:
    """Times int `const` appears in the body of `def func` (None: no such def)."""
    for p in sorted(game.glob("*.rpy")):
        lines = read(p)
        for i, ln in enumerate(lines):
            m = re.match(r"^(\s*)def\s+" + re.escape(func) + r"\(", ln)
            if m:
                ind, n = len(m.group(1)), 0
                for body in lines[i + 1 :]:
                    if body.strip() and len(body) - len(body.lstrip()) <= ind:
                        break
                    n += len(
                        re.findall(r"(?<![\w.])" + str(const) + r"(?![\w.])", body)
                    )
                return n
    return None


def opcodes(a: list[str], b: list[str]) -> Sequence[tuple[str, int, int, int, int]]:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()


# --- targets read from the original game and the reference port ------------------


def reward_targets(game: Path, ref: Path) -> list[Target]:
    """Enemy rewards: coin/xp/sp x1.5 and soul gem counts."""
    orig = rewards(read(game / "initialize_variables_enemies.rpy"))
    new = rewards(read(ref / "initialize_variables_enemies.rpy"))
    return [
        {
            "kind": "reward",
            "object": e,
            "attribute": "reward",
            "original": orig[e],
            "expected": new[e],
            "game": True,
        }
        for e in orig
        if orig[e] != new.get(e)
    ]


def item_targets(game: Path, ref: Path) -> list[Target]:
    """New items: everything the reference adds to the clothes file."""
    a = read(game / "initialize_variables_clothes.rpy")
    b = read(ref / "initialize_variables_clothes.rpy")
    added: list[str] = []
    for op, _i1, _i2, j1, j2 in opcodes(a, b):
        if op == "insert":
            added += b[j1:j2]
    code = "\n".join(added)
    names = re.findall(r"^\s*try:\s*(i_\w+)\s*$", code, re.MULTILINE)
    return [
        {
            "kind": "new_item",
            "object": name,
            "attribute": attr,
            "original": UNDEFINED,
            "expected": fmt(val),
            "game": attr in COMPARABLE_ATTRS and not has_expr(val),
        }
        for name, attrs in run_item_block(code, names).items()
        for attr, val in attrs.items()
    ]


def changed_constant(x: str, y: str) -> tuple[int, int] | None:
    """(old, new) for two lines that differ only in an integer, else None."""
    nx, ny = re.findall(r"\d+", x), re.findall(r"\d+", y)
    if re.sub(r"\d+", "#", x) != re.sub(r"\d+", "#", y) or nx == ny:
        return None
    return next((int(p), int(q)) for p, q in zip(nx, ny, strict=False) if p != q)


def enclosing_function(lines: list[str], start: int) -> str | None:
    for k in range(start, -1, -1):
        mm = re.match(r"^    def (\w+)\(", lines[k])
        if mm:
            return mm.group(1)
    return None


def const_targets(game: Path, ref: Path) -> list[Target]:
    """Integer constants changed inside functions."""
    out: list[Target] = []
    for fname in ("procedures.rpy", "location.rpy"):
        a, b = read(game / fname), read(ref / fname)
        for op, i1, i2, j1, j2 in opcodes(a, b):
            if op != "replace" or i2 - i1 != j2 - j1:
                continue
            for x, y in zip(a[i1:i2], b[j1:j2], strict=False):
                change = changed_constant(x, y)
                if change is None:
                    continue
                func = enclosing_function(a, i1)
                out.append(
                    {
                        "kind": "const",
                        "object": func,
                        "attribute": "int_constant",
                        "original": str(change[0]),
                        "expected": str(change[1]),
                        "count": function_consts(game, func or "", change[0]),
                        "game": True,
                    }
                )
    return out


def about_targets(game: Path, ref: Path) -> list[Target]:
    """The credit line the reference adds to the About text."""
    a, b = read(game / "options.rpy"), read(ref / "options.rpy")
    return [
        {
            "kind": "about",
            "object": "gui.about",
            "attribute": "credit_line",
            "anchor": next(x for x in b[j2:] if x.strip())[
                : len("{b}French Translations by{/b}")
            ],
            "expected": next(x for x in b[j1:j2] if x.strip()).strip(),
            "original": UNDEFINED,
            "game": True,
        }
        for op, _i1, _i2, j1, j2 in opcodes(a, b)
        if op == "insert"
    ]


def reset_day_targets(game: Path, ref: Path) -> list[Target]:
    """Daily reset: items added to / removed from the inventory."""
    a, b = read(game / "renpy_reset_day.rpy"), read(ref / "renpy_reset_day.rpy")
    out: list[Target] = []
    guard: str | None = None
    for op, _i1, _i2, j1, j2 in opcodes(a, b):
        if op != "insert":
            continue
        for ln in b[j1:j2]:
            mg = re.match(r"^\s*if item_exists\((i_\w+)\):", ln)
            mo = re.match(r"^\s*\$\s*inventory_(add|rem)\(inventory,(i_\w+)\)", ln)
            if mg:
                guard = mg.group(1)
                out.append(
                    {
                        "kind": "reset_day_guard",
                        "object": guard,
                        "attribute": "item_exists",
                        "original": "",
                        "expected": "",
                        "game": False,
                    }
                )
            elif mo:
                out.append(
                    {
                        "kind": "reset_day_op",
                        "object": mo.group(2),
                        "attribute": guard,
                        "original": "",
                        "expected": mo.group(1),
                        "game": False,
                    }
                )
    return out


SKIPPED: Target = {
    "kind": "skipped",
    "object": "location_get_treasure_tuple",
    "attribute": "easy_treasures_multiplier",
    "original": "",
    "expected": "no-op in 0.77.5: flag_chlist_has() always returns False",
    "game": False,
}


def build_from_reference(game: Path, ref: Path) -> list[Target]:
    return [
        *reward_targets(game, ref),
        *item_targets(game, ref),
        *const_targets(game, ref),
        *about_targets(game, ref),
        *reset_day_targets(game, ref),
        SKIPPED,
    ]


# --- targets refreshed from a newer game ------------------------------------------


def refresh_target(old_t: Target, game: Path, text: str) -> Target:
    """Keep the expected value; re-read the original value from the new game."""
    t = dict(old_t)
    k, o = t["kind"], t["object"]
    if k == "reward":
        m = re.search(r"^\s*" + o + r"\.reward\s*=\s*(.*?)\s*$", text, re.MULTILINE)
        t["original"] = canon(m.group(1)) if m else MISSING
    elif k == "new_item":
        defined = re.search(r"^\s*" + o + r"\s*=", text, re.MULTILINE)
        t["original"] = "<now defined by game>" if defined else UNDEFINED
    elif k == "const":
        n = function_consts(game, o, int(t["original"]))
        t["count"] = n
        if n is None:
            t["original"] = MISSING
    elif k == "about" and t["anchor"] not in text:
        t["original"] = MISSING
    elif k == "reset_day_guard":
        found = re.search(r"^\s*(try:\s*)?" + o + r"\b", text, re.MULTILINE)
        t["original"] = "" if found else MISSING
    return t


def build(game: Path, ref: Path | None, old: Snapshot | None) -> Snapshot:
    if old is None:
        assert ref is not None
        return {"game_version": "0.77.5", "targets": build_from_reference(game, ref)}
    text = all_text(game)
    return {
        "game_version": old.get("game_version", "0.77.5"),
        "targets": [refresh_target(t, game, text) for t in old["targets"]],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--game",
        required=True,
        type=Path,
        help="folder with the game's decompiled .rpy files",
    )
    ap.add_argument(
        "--reference", type=Path, help="folder with the ported mod's .rpy files"
    )
    ap.add_argument(
        "--from-snapshot",
        type=Path,
        help="older snapshot whose expected values are kept",
    )
    ap.add_argument("--game-version", default=None)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(argv)
    old = (
        json.loads(a.from_snapshot.read_text(encoding="utf-8"))
        if a.from_snapshot
        else None
    )
    if not old and not a.reference:
        ap.error("give --reference or --from-snapshot")
    snap = build(a.game, a.reference, old)
    if a.game_version:
        snap["game_version"] = a.game_version
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(
        json.dumps(snap, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    bad = [
        t
        for t in snap["targets"]
        if t["original"] == MISSING or t.get("count", 1) is None
    ]
    print(f"wrote {a.out} ({len(snap['targets'])} targets)")
    for t in bad:
        print(f"MISSING in this game: {t['kind']} {t['object']}.{t['attribute']}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
