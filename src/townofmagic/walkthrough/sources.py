"""Where every item comes from: shops, chests, enemy drops, recipes, events, start.

`ItemSources` reads the generated tables once and answers, for any item, the full list
of sources as readable HTML (with links). The first kind that applies is the item's
*main* source, used to group items that have no hand-written entry. Facts the code scan
cannot see (the demon keys, wallet stones, mimic loot ...) are listed in
config/item_sources.yaml.
"""

import re
from collections import defaultdict
from typing import TYPE_CHECKING, NamedTuple

from townofmagic.walkthrough import yamlio

if TYPE_CHECKING:
    from pathlib import Path

    from townofmagic.walkthrough.book_core import BookCore
    from townofmagic.walkthrough.models import Obj

TIER_NAMES = {
    "common": "Common chest",
    "rare": "Silver chest",
    "legendary": "Gold chest",
}
# kind -> heading of the group of items whose main source it is, in priority order
KINDS: dict[str, str] = {
    "shop": "Sold in shops",
    "chest": "Treasure chests",
    "drop": "Enemy drops",
    "craft": "Alchemy, fusion and crafting",
    "event": "Quest and event rewards",
    "start": "Starting items",
    "unobtainable": "Not obtainable in 0.77.5",
}
NO_SOURCE = "Other (no source found)"
CURRENCY = {"lucina_shop": "Crystalized soul gems"}
SPECIAL_CURRENCY_ITEMS = {"i_coin", "i_xp", "i_sp", "i_attribute_points"}
CHOICE = re.compile(r'^menu choice "([^"]+)"')
PLUMBING = ("pass_time_check_event(",)


class Source(NamedTuple):
    """One way to get an item: its kind and an inline-Markdown sentence.

    The sentence holds `[[id|label]]` links; they are resolved when it is rendered
    (`Book.source_lines`), after every page target is known.
    """

    kind: str
    text: str


def ref(ident: str, label: str | None = None) -> str:
    """A `[[id]]` link in the guide's Markdown."""
    return f"[[{ident}|{label}]]" if label else f"[[{ident}]]"


def _is_plumbing(cond: str) -> bool:
    return cond.startswith(PLUMBING)


class ItemSources:
    def __init__(self, book: BookCore, extra: Path | None = None) -> None:
        self.book = book
        self.extra: Obj = {}
        if extra and extra.is_file():
            self.extra = yamlio.load_file(extra) or {}
        self.by_item: defaultdict[str, list[Source]] = defaultdict(list)
        self.shop_lines: defaultdict[str, list[Source]] = defaultdict(list)
        self.build()

    # ------------------------------------------------------------ building
    def add(self, item: str, kind: str, text: str) -> None:
        entry = Source(kind, text)
        if entry not in self.by_item[item]:
            self.by_item[item].append(entry)

    def build(self) -> None:
        data = self.book.data
        self.chests(data.get("locations", {}))
        self.shops(data.get("shops", {}))
        self.drops(data.get("enemies", {}))
        self.recipes(data.get("formulas", {}), data.get("fusions", []))
        self.events(data.get("events", {}))
        self.starting(data.get("items", {}))
        self.extras(data.get("items", {}))
        order = {k: i for i, k in enumerate(KINDS)}
        for lst in self.by_item.values():
            lst.sort(key=lambda s: order[s.kind])

    def chests(self, locations: Obj) -> None:
        found: defaultdict[tuple[str, str], list[str]] = defaultdict(list)
        for lid, loc in locations.items():
            for tier, lst in (loc.get("treasures") or {}).items():
                for t in lst:
                    label = ref(lid)
                    if t.get("max"):
                        label += f" (\N{MULTIPLICATION SIGN}{t['max']} only)"
                    found[t["item"], tier].append(label)
        for (item, tier), places in found.items():
            self.add(item, "chest", f"{TIER_NAMES[tier]}s in " + ", ".join(places))

    def shop_conditions(self, conds: list[str]) -> str:
        parts: list[str] = []
        unclear = False
        for cond in conds:
            if _is_plumbing(cond):
                continue
            if m := CHOICE.match(cond):
                parts.append(f"choose “{m[1]}”")
                continue
            readable, raw = self.book.humanizer.describe_all(cond)
            parts += readable
            unclear = unclear or bool(raw)
        if unclear:
            parts.append("other conditions apply")
        return "; ".join(parts)

    def shops(self, shops: Obj) -> None:
        book = self.book
        for sid, sh in shops.items():
            name = sh.get("name", sid)
            where = ref(sh["location"], name) if sh.get("location") else name
            for st in sh.get("stock", []):
                item = book.item(st["item"])
                price = ""
                if item.get("cost"):
                    price = f" for {item['cost']} {CURRENCY.get(sid, 'coins')}"
                for m in item.get("craft_materials") or []:
                    price += f" + {m['qty']} {ref(m['item'])}"
                cond = self.shop_conditions(st.get("conditions", []))
                text = f"Sold at {where}{price}" + (f" ({cond})" if cond else "")
                self.add(st["item"], "shop", text)

    def drops(self, enemies: Obj) -> None:
        names: defaultdict[str, dict[str, tuple[str, str]]] = defaultdict(dict)
        for eid, e in enemies.items():
            for r in e.get("reward") or []:
                chance = r.get("chance")
                note = f"{chance}%" if chance else "always"
                if r.get("qty", 1) != 1:
                    note += f", \N{MULTIPLICATION SIGN}{r['qty']}"
                names[r["item"]].setdefault(e.get("name") or eid, (eid, note))
        for item, found in names.items():
            if item in SPECIAL_CURRENCY_ITEMS:
                continue
            parts = [
                f"{ref(eid, name)} ({note})"
                for name, (eid, note) in sorted(found.items())
            ]
            self.add(item, "drop", "Dropped by " + ", ".join(parts))

    def recipes(self, formulas: Obj, fusions: list[Obj]) -> None:
        for fo in formulas.values():
            if not fo.get("result"):
                continue
            ings = " + ".join(
                ref(i["item"])
                + (
                    f" \N{MULTIPLICATION SIGN}{i['qty']}"
                    if i.get("qty", 1) != 1
                    else ""
                )
                for i in fo.get("ingredients", [])
            )
            level = f" (alchemy level {fo['alchemy_level']})"
            self.add(fo["result"], "craft", f"Alchemy{level}: {ings}")
        for f in fusions:
            a, b = f["inputs"]
            self.add(
                f["result"],
                "craft",
                f"Fusion at Morden's Lab: {ref(a)} + {ref(b)}",
            )

    def events(self, events: Obj) -> None:
        book = self.book
        for ev in events.values():
            gained = ev.get("items_gained") or []
            if not gained:
                continue
            stem = str(ev.get("file", "")).removeprefix("renpy_events_")
            stem = stem.removesuffix(".rpy")
            who = book.game_name("e_" + stem) or stem.replace("_", " ").title()
            where = ""
            for trig in ev.get("triggers") or []:
                loc = trig.get("location")
                if loc in book.data.get("locations", {}):
                    where = f" at {ref(loc)}"
                    break
            kind = "start" if stem == "intro" else "event"
            label = "Given at the start of the game" if kind == "start" else None
            for g in gained:
                if label is None:
                    text = f"Reward of an event with {who}{where}"
                else:
                    text = label
                self.add(g["item"], kind, text)

    def starting(self, items: Obj) -> None:
        for iid, it in items.items():
            if "default_attire" in (it.get("properties") or []):
                self.add(iid, "start", "Part of Celica's starting outfit")

    def extras(self, items: Obj) -> None:
        for iid, spec in (self.extra.get("items") or {}).items():
            if iid in items:
                self.add(iid, spec["kind"], str(spec["text"]))
        for typ, spec in (self.extra.get("by_type") or {}).items():
            text = str(spec["text"])
            for iid, it in items.items():
                if it.get("type") == typ:
                    self.add(iid, spec["kind"], text)

    # ------------------------------------------------------------ answers
    def of(self, item_id: str) -> list[Source]:
        return self.by_item.get(item_id, [])

    def main_kind(self, item_id: str) -> str | None:
        found = self.of(item_id)
        return found[0].kind if found else None

    def group_title(self, item_id: str) -> str:
        kind = self.main_kind(item_id)
        return KINDS[kind] if kind else NO_SOURCE

    def without_source(self) -> list[str]:
        """Ids of the visible items for which no source was found."""
        hidden = self.book.hidden_items()
        return [
            i
            for i in self.book.data.get("items", {})
            if i not in hidden and not self.of(i)
        ]
