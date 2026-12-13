"""Which enemies the guide shows, and how they are grouped.

Every `Enemy` object of the game is either counted as fought or allied or excluded by
a documented rule (see `exclusion_reason`). Nothing is dropped silently: `tom-build
--check` reports an entry that is in the data but neither classified nor excluded, and
how many fought enemies have no section of their own in the guide.
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING
lazy from pathlib import Path

from townofmagic.walkthrough import yamlio

if TYPE_CHECKING:
    from townofmagic.walkthrough.models import Enemy, Obj

BOSSES = "Bosses and story fights"
ALLIES = "Companions and allies"
OTHER = "Other places"


@dataclass
class Group:
    title: str
    kind: str  # "regular" | "boss" | "ally"
    enemies: list[Enemy] = field(default_factory=list)


@dataclass
class EnemyIndex:
    groups: list[Group]
    excluded: dict[str, str]  # enemy id -> reason

    @property
    def rendered(self) -> list[Enemy]:
        return [e for g in self.groups for e in g.enemies]

    @property
    def rendered_ids(self) -> set[str]:
        return {e["id"] for e in self.rendered}


def load_config(path: Path) -> dict[str, str]:
    """`exclude:` in config/enemy_groups.yaml: id -> reason."""
    doc = yamlio.load_file(path) or {}
    return dict(doc.get("exclude", {}))


def exclusion_reason(e: Enemy, explicit: dict[str, str]) -> str | None:
    """Why `e` is not listed, or None when it is a real enemy or companion."""
    if e["id"] in explicit:
        return explicit[e["id"]]
    if e.get("kind") == "ally":
        return None
    if e.get("attacks") or e.get("reward"):
        return None
    return "NPC, outfit, mask or child form: no attacks and no drops, never fought"


def classify(
    enemies: dict[str, Enemy],
    locations: dict[str, Obj],
    worlds: dict[str, Obj],
    explicit: dict[str, str],
) -> EnemyIndex:
    """Group the real enemies: regular ones by world, bosses, companions."""
    excluded: dict[str, str] = {}
    regular: dict[str, list[Enemy]] = {}
    bosses: list[Enemy] = []
    allies: list[Enemy] = []
    for e in enemies.values():
        reason = exclusion_reason(e, explicit)
        if reason:
            excluded[e["id"]] = reason
        elif e.get("kind") == "ally":
            allies.append(e)
        elif "boss" in e.get("properties", []) or not e.get("found_at"):
            bosses.append(e)
        else:
            loc = locations.get(e["found_at"][0], {})
            world = worlds.get(loc.get("world", ""), {})
            regular.setdefault(world.get("name") or OTHER, []).append(e)
    order = {w.get("name"): w.get("order") or 0 for w in worlds.values()}
    groups = [
        Group(name, "regular", sorted(es, key=_sort_key))
        for name, es in sorted(
            regular.items(), key=lambda kv: (order.get(kv[0], 999), kv[0])
        )
    ]
    groups.append(Group(BOSSES, "boss", sorted(bosses, key=_sort_key)))
    groups.append(Group(ALLIES, "ally", sorted(allies, key=_sort_key)))
    return EnemyIndex([g for g in groups if g.enemies], excluded)


def _sort_key(e: Enemy) -> tuple[str, str]:
    return (e["name"].lower(), e["id"])
