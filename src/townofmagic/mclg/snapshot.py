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

from townofmagic.mclg import lust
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


# --- targets derived from the game itself (rules, not a reference port) ---------------
#
# These are recomputed from the game's scripts every time, also with --from-snapshot,
# so a game update that adds or removes an attack shows up as a changed snapshot.

DERIVED_KINDS = ("reward_shared", "extra_value", "lust")
SHARED_REWARD_RX = re.compile(r"^\s*(e_\w+)\.reward\s*=\s*(e_\w+)\.reward\s*$")

# (enemy, key of its extra dict, new value): Fantasmic lowered Glace's HP on purpose
EXTRA_VALUES = (("e_icearmorglace", "maxhp_multi", "1.1"),)


def shared_reward_targets(text: str, targets: list[Target]) -> list[Target]:
    """Colour variants that reuse a changed enemy's reward list (`e_slime_B.reward =
    e_slime_A.reward`) get the same change, as in the original mod, which edited the
    file."""
    base = {t["object"]: t for t in targets if t["kind"] == "reward"}
    alias = {
        m.group(1): m.group(2)
        for ln in text.split("\n")
        if (m := SHARED_REWARD_RX.match(ln))
    }
    out: list[Target] = []
    for name in sorted(alias):
        src = alias[name]
        while src in alias:  # chains: low = high, high = base
            src = alias[src]
        if src in base and name not in base:
            out.append(
                {
                    "kind": "reward_shared",
                    "object": name,
                    "attribute": "reward",
                    "source": src,
                    "original": base[src]["original"],
                    "expected": base[src]["expected"],
                    "game": True,
                }
            )
    return out


def extra_value_targets(text: str) -> list[Target]:
    out: list[Target] = []
    for enemy, key, new in EXTRA_VALUES:
        m = re.search(
            rf"^\s*{enemy}\.extra\s*=\s*\{{.*?\"{key}\"\s*:\s*([-\d.]+)",
            text,
            re.MULTILINE,
        )
        out.append(
            {
                "kind": "extra_value",
                "object": enemy,
                "attribute": f"extra[{key}]",
                "original": m.group(1) if m else MISSING,
                "expected": new,
                "game": True,
            }
        )
    return out


def lust_targets(game: Path) -> list[Target]:
    """Every enemy attack with the lust field (see townofmagic.mclg.lust)."""
    out: list[Target] = []
    for (enemy, attack), values in sorted(lust.grouped(lust.scan(game)).items()):
        out.append(
            {
                "kind": "lust",
                "object": enemy,
                "attribute": attack,
                "original": ",".join(values),
                "expected": ",".join(lust.scaled(v) for v in values),
                "game": True,
            }
        )
    return out


def derived_targets(game: Path, targets: list[Target], text: str) -> list[Target]:
    return [
        *shared_reward_targets(text, targets),
        *extra_value_targets(text),
        *lust_targets(game),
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
    text = all_text(game)
    if old is None:
        assert ref is not None
        targets = build_from_reference(game, ref)
        version = "0.77.5"
    else:
        kept = [t for t in old["targets"] if t["kind"] not in DERIVED_KINDS]
        targets = [refresh_target(t, game, text) for t in kept]
        version = old.get("game_version", "0.77.5")
    return {
        "game_version": version,
        "targets": [*targets, *derived_targets(game, targets, text)],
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
    if (
        old
    ):  # attacks that gained, lost or changed the lust field since the old snapshot
        for ln in lust.compare(lust.grouped(lust.scan(a.game)), lust.snapshot_set(old)):
            print(f"LUST {ln}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
