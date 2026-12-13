"""Moves: spell books (items) and enemy attacks, read from the move tuples.

A move is a 17-field tuple (see `pack_move` in enemy.rpy). The effect field holds a
status ailment ("@s_sleep"), or the name of a sexual action ("strip_top", "grab_open",
"molest_bottom", ...). Sexual attacks are marked `lewd`: they are not counted as scenes.
"""

from townofmagic.walkthrough.gamedata import ELEMENTS, REF, ref
from townofmagic.walkthrough.models import Attack, Obj

MOVE_FIELDS = [
    "probability",
    "orderid",
    "id",
    "name",
    "animation",
    "power",
    "effect",
    "type",
    "properties",
    "mpcost",
    "cooldown_rate",
    "cooldown",
    "lvl",
    "maxlvl",
    "image",
    "extra",
    "description",
]
# the game shows these lines when the attack lands: they are the sexual ones
LEWD_SAYS = frozenset(
    {
        "battle_get_stripped",
        "battle_get_grabbed",
        "battle_get_molested",
        "battle_get_fucked",
    }
)
LEWD_PROPERTIES = frozenset({"arousalspeed"})


def pretty_move_id(mid: object) -> str:
    if not isinstance(mid, str):
        return str(mid)
    return mid.strip("_").replace("_", " ").title()


def raw_move(t: object) -> Obj | None:
    """The tuple as a field dict, or None if it is not a full move tuple."""
    if not isinstance(t, list) or len(t) < len(MOVE_FIELDS):
        return None
    d = dict(zip(MOVE_FIELDS, t, strict=False))
    if not isinstance(d.get("properties"), list):
        no_properties: list[str] = []
        d["properties"] = no_properties
    return d


def move_dict(t: object) -> Obj | None:
    """A spell book's move, as shown in the spell tables."""
    d = raw_move(t)
    if d is None:
        return None
    props = d["properties"]
    return {
        "id": d["id"],
        "name": d["name"] or pretty_move_id(d["id"]),
        "power": d["power"],
        "mp_cost": d["mpcost"],
        "elements": [p for p in props if p in ELEMENTS] or ["Normal"],
        "properties": [p for p in props if p not in ELEMENTS],
        "description": d["description"],
        "icon": d["image"],
    }


def effects_of(d: Obj) -> tuple[list[str], list[str]]:
    """(status ids, sexual action names) in the effect field of a move."""
    raw = d["effect"]
    items = raw if isinstance(raw, list) else [raw]
    statuses = [r for x in items if isinstance(x, str) and (r := ref(x))]
    actions = [x for x in items if isinstance(x, str) and not x.startswith(REF)]
    return statuses, actions


def attack(t: object) -> Attack | None:
    """One enemy attack with its element, power, statuses and the lewd marker."""
    d = raw_move(t)
    if d is None or (not d["name"] and not isinstance(d["id"], str)):
        return None
    if str(d["id"]).startswith("_possess"):
        return None
    statuses, actions = effects_of(d)
    props = d["properties"]
    extra = d["extra"] if isinstance(d["extra"], dict) else {}
    lewd = bool(
        actions
        or LEWD_PROPERTIES.intersection(props)
        or extra.get("target_say") in LEWD_SAYS
    )
    out = Attack(
        id=str(d["id"]),
        name=d["name"] or pretty_move_id(d["id"]),
        elements=[p for p in props if p in ELEMENTS] or ["Normal"],
        power=d["power"],
        status=statuses,
        lewd=lewd,
    )
    if actions:
        out["effect"] = ", ".join(actions)
    if isinstance(d["mpcost"], int | float) and d["mpcost"]:
        out["mp_cost"] = d["mpcost"]
    if isinstance(d["probability"], int | float):
        out["probability"] = d["probability"]
    if d["description"]:
        out["description"] = d["description"]
    return out
