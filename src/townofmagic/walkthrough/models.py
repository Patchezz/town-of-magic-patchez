"""Shapes of the generated data (`data/generated/*.yaml`) and of the guide content."""

from typing import Any, NotRequired, TypedDict

type Obj = dict[str, Any]
"""A loosely typed mapping: raw YAML or a raw game object read from the scripts."""


class Reward(TypedDict):
    item: str
    qty: int | float
    chance: NotRequired[int | float]


class Attack(TypedDict):
    """One attack, spell or special action of an enemy (a Ren'Py `moves` tuple)."""

    id: str
    name: str
    elements: list[str]
    power: int | float | None
    status: list[str]  # ids of the status ailments it can inflict
    lewd: bool  # sexual attack: not counted as a scene
    effect: NotRequired[str]  # raw effect: strip_bottom, grab_open, molest_top, ...
    mp_cost: NotRequired[int | float]
    probability: NotRequired[int | float]
    description: NotRequired[str]


class Enemy(TypedDict):
    id: str
    name: str
    kind: NotRequired[str]
    elements: list[str]
    properties: NotRequired[list[str]]
    speed: NotRequired[int | float]
    sprite: NotRequired[str]
    strengths: NotRequired[list[str]]
    weaknesses: NotRequired[list[str]]
    reward: NotRequired[list[Reward]]
    found_at: NotRequired[list[str]]
    original_name: NotRequired[str]
    attacks: NotRequired[list[Attack]]
    damage_taken: NotRequired[dict[str, float]]
    source: NotRequired[str]


class Achievement(TypedDict):
    id: str
    order: int
    name: str
    description: str
    icon: str
    hidden: bool  # shown as "???" until the previous step is reached
    reveal_condition: NotRequired[str]  # raw game condition that reveals it
    unlock_condition: NotRequired[str]  # raw game condition that grants it
    source: NotRequired[str]


class Section(TypedDict, total=False):
    """One guide section (a YAML file under content/)."""

    id: str
    chapter: str
    order: int
    group: str
    title: str
    subtitle: str
    image: str
    images: list[str]
    since: str
    aliases: list[str]
    blocks: list[Obj]
    layout: str
    lewd: bool  # the entry has lewd content: no pictures of minors in it
    _file: str


class Chapter(TypedDict, total=False):
    id: str
    title: str
    blurb: str
    intro: str
    auto: str
    sections: list[Section]
    aliases: list[str]


# table -> fields kept in the per-version snapshot (what highlighting compares)
SNAPSHOT_FIELDS: dict[str, tuple[str, ...]] = {
    "items": ("name", "type", "description", "cost", "stats", "rarity"),
    "enemies": ("name", "elements", "speed", "reward", "found_at", "attacks"),
    "locations": ("name", "enemies", "treasures"),
    "achievements": ("name", "description", "hidden"),
    "shops": ("name", "stock"),
    "formulas": ("result", "ingredients", "alchemy_level"),
}
