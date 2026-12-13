"""The core of the guide as data: content sections, game data, links and pictures.

`book.Book` adds the facts the templates and the checks ask for."""

import html
import re
from collections import defaultdict
from typing import cast
lazy from pathlib import Path

import markdown as mdlib
from markupsafe import Markup

from townofmagic.walkthrough import changes as changes_mod
from townofmagic.walkthrough import enemies as enemies_mod
from townofmagic.walkthrough import minors, yamlio
from townofmagic.walkthrough.humanize import Humanizer
from townofmagic.walkthrough.sources import KINDS, NO_SOURCE, ItemSources
lazy from townofmagic.walkthrough.models import Chapter, Obj, Section

# "Use it to learn to craft <<' + f_x.get_name() + '>>." (a description built by code)
FORMULA_DESC = re.compile(r"='(.*?)<<' \+ (f_\w+)\.get_name\(\) \+ '>>(.*)'")
LINK_RX = re.compile(r"\[\[([^\]|#]+)(?:#([^\]|]+))?(?:\|([^\]]+))?\]\]")
RESERVED_IDS = {"top", "downloads", "credits", "contents"}  # ids of the page itself
PAGE = "index.html"  # the whole guide is one page; every entry has its own #id
HIDDEN_ITEMS = {"i_coin", "i_xp", "i_sp", "i_attribute_points", "i_sold_out"}
NAME_TABLES = (
    "items",
    "locations",
    "enemies",
    "worlds",
    "shops",
    "characters",
    "attributes",
)
PAGELESS = {"i_coin"}


_MARKDOWN = mdlib.Markdown(extensions=["tables", "sane_lists", "attr_list"])


def markdown_to_html(text: str) -> str:
    """One shared converter: a new one for every text took most of the build."""
    _MARKDOWN.reset()
    return _MARKDOWN.convert(text)


def plain_name(ident: str) -> str:
    """A readable name for a game id that has none: events become a quoted scene."""
    if ident.startswith("events_"):
        return "\u201c" + ident.removeprefix("events_").replace("_", " ") + "\u201d"
    return ident.replace("_", " ")


def load_yaml(path: Path) -> Obj:
    return yamlio.load_file(path) or {}


class Problems(list[str]):
    def add(self, where: str, msg: str) -> None:
        self.append(f"{where}: {msg}")


class BookCore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.problems = Problems()
        self.data: Obj = {}
        for p in sorted((root / "data" / "generated").glob("*.yaml")):
            self.data[p.stem.lstrip("_")] = load_yaml(p)
        self.book = load_yaml(root / "content" / "book.yaml")
        self.chapters: dict[str, Chapter] = {
            c["id"]: cast("Chapter", {**c, "sections": []})  # YAML: checked by tests
            for c in self.book["chapters"]
        }
        self.sections: dict[str, Section] = {}
        self.load_content()
        self.targets: dict[str, tuple[str, str]] = {}  # id -> (url, title)
        self.used_by: defaultdict[str, set[str | None]] = defaultdict(set)
        self.current: str | None = None
        self.current_section: str | None = None
        self.image_uses: list[minors.ImageUse] = []
        self.pageless: defaultdict[str, int] = defaultdict(int)
        self.item_homes: dict[str, str] = {}
        self.pageless_ids: set[str] = set()
        self.humanizer = Humanizer(root / "config" / "humanize.yaml")
        self.enemy_index = enemies_mod.classify(
            self.data.get("enemies", {}),
            self.data.get("locations", {}),
            self.data.get("worlds", {}),
            enemies_mod.load_config(root / "config" / "enemy_groups.yaml"),
        )
        self.version_config = load_yaml(root / "config" / "versions.yaml")
        self.availability = load_yaml(root / "config" / "availability.yaml")
        self.current_version = str(self.data.get("meta", {}).get("game_version", ""))
        self.version_changes = changes_mod.compute(
            root / "data" / "generated" / "versions",
            self.data,
            skip=self.current_version,
        )
        self.polish_items()
        self.minor_rules = minors.load_rules(root / "config" / "minor_forms.yaml")
        self.sources = ItemSources(self, root / "config" / "item_sources.yaml")
        self.build_targets()

    def polish_items(self) -> None:
        """Readable names and descriptions for items the game builds with code.

        Runs after the version comparison, which must see the raw data.
        """
        formulas = self.data.get("formulas", {})
        items = self.data.get("items", {})
        for it in items.values():
            desc = it.get("description") or ""
            if m := FORMULA_DESC.fullmatch(desc):
                result = items.get(formulas.get(m[2], {}).get("result"), {})
                made = result.get("name", m[2])
                it["description"] = f"{m[1]}{made}{m[3]}"
                it["name"] = f"{it['name']}: {made}"
            elif "<<" in desc:
                it["description"] = desc.replace("<<", "").replace(">>", "")

    # ---------------------------------------------------------------- content
    def load_content(self) -> None:
        cdir = self.root / "content"
        for p in sorted(cdir.rglob("*.yaml")):
            rel = p.relative_to(cdir).as_posix()
            if rel == "book.yaml":
                continue
            try:
                doc = load_yaml(p)
            except yamlio.YAMLError as e:
                self.problems.add(rel, f"YAML error: {e}")
                continue
            secs = doc.get("sections", [doc])
            for i, s in enumerate(secs):
                self.add_section(rel, i, s)
        for ch in self.chapters.values():
            ch["sections"].sort(
                key=lambda s: (s.get("order", 9999), s.get("title", ""))
            )

    def add_section(self, rel: str, i: int, raw: object) -> None:
        if not isinstance(raw, dict) or "id" not in raw:
            self.problems.add(rel, f"section #{i} has no id")
            return
        s: Obj = raw
        s["_file"] = rel
        if s["id"] in self.sections:
            other = self.sections[s["id"]]["_file"]
            self.problems.add(rel, f"duplicate id {s['id']} (also in {other})")
            return
        ch = s.get("chapter")
        if ch not in self.chapters:
            self.problems.add(rel, f"unknown chapter '{ch}' for {s['id']}")
            return
        sec = cast("Section", s)  # raw YAML; the keys are listed in SCHEMA.md
        self.sections[sec["id"]] = sec
        self.chapters[ch]["sections"].append(sec)

    # ---------------------------------------------------------------- names, links
    def game_name(self, ident: str) -> str | None:
        for kind in NAME_TABLES:
            d = self.data.get(kind, {}).get(ident)
            if d:
                return d.get("name") or d.get("display_name") or ident
        return None

    def hidden_items(self) -> set[str]:
        """Items with no page: currencies and points, sold-out markers, hidden items."""
        return HIDDEN_ITEMS | {
            i for i, it in self.data.get("items", {}).items() if it.get("hidden")
        }

    def drop_index_items(self, b: Obj) -> list[str]:
        """Items a `drop_index` block lists: its types or ids that have a source."""
        types, only = b.get("types"), b.get("items")
        return [
            i
            for i, it in self.data.get("items", {}).items()
            if (not types or it.get("type") in types)
            and (not only or i in only)
            and self.sources.of(i)
        ]

    def written_items(self, s: Section) -> list[tuple[int, int, str, str | None]]:
        """(block, row, item id, name shown) of every item entry a section writes.

        `row` is the position in the block's `items:` list (-1 in a `drop_index`)."""
        out: list[tuple[int, int, str, str | None]] = []
        for idx, b in enumerate(s.get("blocks", [])):
            if b.get("auto") == "drop_index":
                out.extend((idx, -1, i, None) for i in self.drop_index_items(b))
            elif b.get("items") and not b.get("auto"):
                out.extend(
                    (idx, row, r["item"], r.get("name"))
                    for row, r in enumerate(b["items"])
                    if isinstance(r, dict) and r.get("item")
                )
        return out

    def build_targets(self) -> None:
        for ch in self.chapters.values():
            for s in ch["sections"]:
                self.targets[s["id"]] = (
                    f"{PAGE}#{s['id']}",
                    s.get("title") or s["id"],
                )
        items = self.data.get("items", {})
        hidden = self.hidden_items()
        # an item's entry is the first row or line that describes it in the item
        # chapters; items nobody writes about get a card in the catalog section
        for ch in self.chapters.values():
            for s in ch["sections"]:
                for idx, row, iid, shown in self.written_items(s):
                    if iid in items and iid not in hidden and iid not in self.targets:
                        self.item_homes[iid] = f"{s['id']}:{idx}:{row}"
                        name = shown or items[iid].get("name") or iid
                        self.targets[iid] = (f"{PAGE}#{iid}", name)
        for iid, it in items.items():
            if iid not in self.targets and iid not in hidden:
                self.targets[iid] = (f"{PAGE}#{iid}", it.get("name") or iid)
        self.build_other_targets()
        for taken in (*self.chapters, *RESERVED_IDS):
            if taken in self.targets:
                self.problems.add(taken, "a chapter or page id is also an entry id")

    def build_other_targets(self) -> None:
        for table in ("locations", "worlds", "enemies", "attributes"):
            self.pageless_ids.update(self.data.get(table, {}))
        for ident, row in self.data.get("achievements", {}).items():
            self.targets.setdefault(
                ident, (f"{PAGE}#{ident}", row.get("name") or ident)
            )
        for ident, shop in self.data.get("shops", {}).items():
            if ident not in self.targets and shop.get("location") in self.targets:
                self.targets[ident] = (
                    self.targets[shop["location"]][0],
                    shop.get("name"),
                )
        for s in self.sections.values():
            for alias in s.get("aliases", []) or []:
                self.targets.setdefault(alias, self.targets[s["id"]])

    def catalog_groups(self) -> list[tuple[str, list[str]]]:
        """Items without an entry in a written section, by main source: [(title, ids)].

        Groups follow the priority of the source kinds; items with no source at all come
        last. Each group is sorted by name.
        """
        items = self.data.get("items", {})
        hidden = self.hidden_items()
        groups: dict[str, list[str]] = {}
        for iid in items:
            written = iid in self.item_homes or iid in self.sections
            if written or iid not in self.targets or iid in hidden:
                continue
            groups.setdefault(self.sources.group_title(iid), []).append(iid)
        order = [*KINDS.values(), NO_SOURCE]
        return [
            (title, sorted(groups[title], key=lambda i: str(items[i].get("name"))))
            for title in order
            if title in groups
        ]

    def link(
        self, ident: str, label: str | None = None, anchor: str | None = None
    ) -> str:
        t = self.targets.get(ident)
        if not t:
            # Game ids without a page of their own (a place or an enemy the guide has
            # no section for, story flags, the coin) are named but not linked.
            if (
                ident in self.pageless_ids
                or ident in PAGELESS
                or ident in (self.enemy_index.excluded)
                or ident in self.hidden_items()
                or ident.startswith(("event_", "events_"))
            ):
                self.pageless[ident] += 1
            else:
                self.problems.add(
                    self.current_section or self.current or "?",
                    f"unknown link [[{ident}]]",
                )
            return html.escape(label or self.game_name(ident) or plain_name(ident))
        self.used_by[ident].add(self.current)
        url = t[0] if not anchor else t[0].split("#")[0] + "#" + anchor
        return f'<a href="@ROOT@{url}">{html.escape(label or t[1])}</a>'

    def md(self, text: object, inline: bool = False) -> Markup:
        if text is None or text == "":
            return Markup("")
        stash: list[str] = []

        def keep(m: re.Match[str]) -> str:
            stash.append(self.link(m.group(1).strip(), m.group(3), m.group(2)))
            return f"\u0000{len(stash) - 1}\u0000"

        s = LINK_RX.sub(keep, str(text))
        out = markdown_to_html(s)
        if (
            inline
            and out.startswith("<p>")
            and out.endswith("</p>")
            and out.count("<p>") == 1
        ):
            out = out[3:-4]
        out = re.sub("\u0000(\\d+)\u0000", lambda m: stash[int(m.group(1))], out)
        # the guide's own YAML text, links built by `link` (escaped): trusted
        return Markup(out)  # noqa: S704

    # ---------------------------------------------------------------- images
    def asset_exists(self, rel: str) -> bool:
        return (self.root / "assets" / rel).exists()

    def img(self, ref: str | None) -> str | None:
        """URL of a picture reference, or None (and a problem) when it is missing.

        References: pdf:p101_1, char:ghost, chibi:ghost, map:l_forest, icon:i_x,
        game:GUI/fire.png. `chibi:x` shows the full standing picture when there
        is one; the small portrait is only the fallback.
        """
        if not ref:
            return None
        if ":" not in ref:
            return ref
        kind, val = ref.split(":", 1)
        if kind in ("char", "chibi"):
            self.image_uses.append(minors.ImageUse(self.current_section, val))
        path = self.image_path(kind, val)
        if not path or not self.asset_exists(path):
            self.problems.add(
                self.current_section or self.current or "?", f"missing image {ref}"
            )
            return None
        return "@ROOT@assets/" + path

    def image_path(self, kind: str, val: str) -> str | None:
        loc = self.data.get("locations", {}).get(val, {})
        item = self.data.get("items", {}).get(val, {})
        full = f"char/{val}.png"
        paths: dict[str, str | None] = {
            "pdf": f"pdf/{val}.png",
            "char": full,
            "chibi": full if self.asset_exists(full) else f"game/GUI/chibi_{val}.png",
            "game": f"game/{val}",
            "map": f"game/{loc['map_image']}" if loc.get("map_image") else None,
            "icon": f"game/{item['image']}" if item.get("image") else None,
        }
        return paths.get(kind)

    def icon(self, item_id: str) -> str | None:
        it = self.item(item_id)
        image = it.get("image")
        if image and self.asset_exists(f"game/{image}"):
            return f"@ROOT@assets/game/{image}"
        return None

    # ------------------------------------------------ facts for auto blocks
    def item(self, ident: str) -> Obj:
        found: Obj = self.data.get("items", {}).get(ident, {})
        return found
