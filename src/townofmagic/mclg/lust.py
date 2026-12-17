"""Find the enemy attacks the MCLG mod's "enemies climax faster" change applies to.

    uv run tom-lust --game <decompiled game dir>
    uv run tom-lust --game <new game dir> \\
        --against mods/mclg/tests/fixtures/game-0.77.5-targets.json

An attack's extras dict may hold `"activearousalinc": N`, the arousal the ENEMY gains
from its own attack (the game adds it in renpy_battle.rpy). The mod doubles N. The
patch does this with a rule (every enemy move that has the key), not a list, so a game
update that adds or removes such attacks is followed automatically; this scanner is how
you see what the rule hits in a given game version. `tom-newversion` runs it through
the snapshot and reports every attack that appeared, disappeared or changed.

--game is a folder with the game's .rpy sources (decompiled). `--against` is an older
MCLG snapshot; the exit code is 1 when the set of attacks differs from it.
"""

import argparse
import ast
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

FIELD = "activearousalinc"
MULT = 2  # the patch's MCLG_LUST_MULT (a test keeps them equal)

# a data line of an enemy's move table: (probability, order, "_attack_id", ...
MOVE_RX = re.compile(r'^\s*\(\s*-?[\d.]+\s*,\s*-?\d+\s*,\s*"(_\w+)"')
FIELD_RX = re.compile(r'"' + FIELD + r'"\s*:\s*(-?[\d.]+)')
MOVES_RX = re.compile(
    r"^\s*(?:(e_\w+)\.moves\s*\+?=(?!=)|(?:\$\s*)?initialize_enemy_moves\(\s*(e_\w+)\s*,)"
)
OTHER_ASSIGN_RX = re.compile(r"^\s*(e_\w+)\.(\w+)\s*=(?!=)")


@dataclass(frozen=True, order=True)
class LustAttack:
    enemy: str
    attack: str
    value: str  # the literal as written in the game, e.g. "10.0"
    file: str
    line: int

    @property
    def doubled(self) -> str:
        return scaled(self.value)


def scaled(value: str) -> str:
    """`value` times MULT, as a Python literal ("10.0" -> "20.0", "5" -> "10")."""
    return repr(ast.literal_eval(value) * MULT)


def scan_text(text: str, file: str = "") -> list[LustAttack]:
    """Attacks with the lust field in one source file, attributed to their enemy.

    An attack belongs to the enemy of the nearest `e_x.moves = ...` (or
    `initialize_enemy_moves(e_x, [...`, the game's other way to set the moves) above it,
    until an enemy assigns another attribute. Only lines that start a move tuple count
    (not `extra_moves.append(...)`, which builds a copy at battle time).
    """
    out: list[LustAttack] = []
    enemy: str | None = None
    for n, line in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        m = MOVES_RX.match(line)
        if m:
            enemy = m.group(1) or m.group(2)
        else:
            o = OTHER_ASSIGN_RX.match(line)
            if o and o.group(2) != "moves":
                enemy = None
        mv = MOVE_RX.match(line)
        if enemy and mv:
            out += [
                LustAttack(enemy, mv.group(1), f.group(1), file, n)
                for f in FIELD_RX.finditer(line)
            ]
    return out


def scan(game: Path) -> list[LustAttack]:
    out: list[LustAttack] = []
    for p in sorted(game.glob("*.rpy")):
        text = p.read_text(encoding="utf-8", errors="replace")
        if FIELD in text:
            out += scan_text(text, p.name)
    return sorted(out)


def grouped(attacks: list[LustAttack]) -> dict[tuple[str, str], list[str]]:
    """{(enemy, attack): [values in file order]}."""
    g: dict[tuple[str, str], list[str]] = defaultdict(list)
    for a in attacks:
        g[a.enemy, a.attack].append(a.value)
    return dict(g)


def snapshot_set(snapshot: dict[str, object]) -> dict[tuple[str, str], str]:
    """{(enemy, attack): original values} of an MCLG snapshot's lust targets."""
    targets = snapshot["targets"]
    assert isinstance(targets, list)
    return {
        (t["object"], t["attribute"]): t["original"]
        for t in targets
        if t["kind"] == "lust"
    }


def compare(
    found: dict[tuple[str, str], list[str]], old: dict[tuple[str, str], str]
) -> list[str]:
    """Human lines for what changed between a snapshot and a game."""
    now = {k: ",".join(v) for k, v in found.items()}
    lines = [
        f"ADDED   {e} {a} ({v})"
        for (e, a), v in sorted(now.items())
        if (e, a) not in old
    ]
    lines += [
        f"REMOVED {e} {a} ({v})"
        for (e, a), v in sorted(old.items())
        if (e, a) not in now
    ]
    lines += [
        f"CHANGED {e} {a}: {old[e, a]} -> {v}"
        for (e, a), v in sorted(now.items())
        if (e, a) in old and old[e, a] != v
    ]
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--game", required=True, type=Path, help="decompiled .rpy folder")
    ap.add_argument("--against", type=Path, help="older MCLG snapshot to compare with")
    a = ap.parse_args(argv)
    found = scan(a.game)
    print(f"{len(found)} attacks with {FIELD} in {a.game}")
    for x in found:
        print(
            f"  {x.enemy:28} {x.attack:34} {x.value:>6} -> {x.doubled:>6}"
            f"  ({x.file}:{x.line})"
        )
    if a.against:
        old = snapshot_set(json.loads(a.against.read_text(encoding="utf-8")))
        diff = compare(grouped(found), old)
        print("\nagainst the snapshot:", "same set of attacks" if not diff else "")
        for ln in diff:
            print("  " + ln)
        return 1 if diff else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
