"""Achievements, read from `update_achievement(...)` calls in achievement.rpy.

    update_achievement(reveal_condition, unlock_condition, name, description, icon)

The achievement is listed as "???" until the reveal condition is true (a constant True
means it is visible from the start); the unlock condition grants it.
"""

import ast
lazy from pathlib import Path

from townofmagic.walkthrough.gamedata import conv, parse_python, py_blocks, read
from townofmagic.walkthrough.models import Achievement


def _calls(tree: ast.Module) -> list[ast.Call]:
    return sorted(
        (
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id == "update_achievement"
            and len(n.args) == 5
        ),
        key=lambda n: (n.lineno, n.col_offset),
    )


def _condition(node: ast.expr) -> str | None:
    """Source of a condition, or None for a constant."""
    if isinstance(node, ast.Constant):
        return None
    return ast.unparse(node)


def collect_achievements(src: Path) -> dict[str, Achievement]:
    """Every achievement of the game in list order, keyed by a slug of its name."""
    out: dict[str, Achievement] = {}
    for line_no, block in py_blocks(read(src / "achievement.rpy")):
        tree = parse_python(block, "achievement.rpy")
        if not tree:
            continue
        for call in _calls(tree):
            reveal, unlock, name, desc, icon = call.args
            a_name, a_desc, a_icon = conv(name), conv(desc), conv(icon)
            if not (
                isinstance(a_name, str)
                and isinstance(a_desc, str)
                and isinstance(a_icon, str)
            ):
                continue
            slug = "ach_" + "".join(c if c.isalnum() else "_" for c in a_name.lower())
            ach = Achievement(
                id=slug,
                order=len(out) + 1,
                name=a_name,
                description=a_desc,
                icon=a_icon,
                hidden=not (isinstance(reveal, ast.Constant) and reveal.value is True),
                source=f"achievement.rpy:{call.lineno + line_no - 1}",
            )
            if (cond := _condition(reveal)) is not None:
                ach["reveal_condition"] = cond
            if (cond := _condition(unlock)) is not None:
                ach["unlock_condition"] = cond
            elif isinstance(unlock, ast.Constant):
                ach["unlock_condition"] = repr(unlock.value)
            out[slug] = ach
    return out
