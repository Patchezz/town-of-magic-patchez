"""The guide as data: content sections, game data, links and pictures."""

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
AVAILABILITY = ("always", "missable", "exclusive", "unverified")
RESERVED_IDS = {"top", "downloads", "credits", "contents"}  # ids of the page itself
PAGE = "index.html"  # the whole guide is one page; every entry has its own #id
CHAPTER_KINDS = {
    "items": ("items", "formulas"),
    "locations": ("locations",),
    "places": ("locations", "shops"),
    "enemies": ("enemies",),
    "achievements": ("achievements",),
}
TIER_ICONS = {
    "common": "misc/chest_common.png",
    "rare": "misc/chest_silver.png",
    "legendary": "misc/chest_gold.png",
}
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
BASELINE_VERSION = "0.67.010"  # the last edition of the original guide
LEWD_EFFECTS = (
    ("stripall", "Removes all clothing"),
    ("strip_top", "Removes top clothing"),
    ("strip_bottom", "Removes bottom clothing"),
    ("grab", "Grabs and holds her"),
    ("molest", "Molests her (raises arousal)"),
    ("fondle", "Fondles her (raises arousal)"),
    ("finger", "Touches her (raises arousal)"),
    ("kiss", "Kisses her (raises arousal)"),
    ("doggy", "Sexual attack (raises arousal)"),
)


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


class Book:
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

    def section_entities(self, s: Section) -> str:
        """`data-ent` words of a section: the game rows it shows (see site.js)."""
        found: list[str] = []
        if s["id"] in self.data.get("locations", {}):
            found.append(f"locations:{s['id']}")
        enemies = self.data.get("enemies", {})
        if s["id"] in enemies:
            found.append(f"enemies:{s['id']}")
        for b in s.get("blocks", []):
            if b.get("auto") == "enemy":
                of = b.get("of") or s["id"]
                found.extend(
                    f"enemies:{e}" for e in ([of] if isinstance(of, str) else of)
                )
        return " ".join(dict.fromkeys(found))

    def chapter_kinds(self, ch: Chapter) -> tuple[str, ...]:
        """Tables whose removed rows the 'changes since' switch lists here."""
        return CHAPTER_KINDS.get(ch["id"], ())

    def is_item_home(
        self, item_id: str, section: str, block: int, row: int = -1
    ) -> bool:
        """Does this row or line carry the item's anchor? (an id must be unique)"""
        return self.item_homes.get(item_id) == f"{section}:{block}:{row}"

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

    def has_char(self, name: str) -> bool:
        return self.asset_exists(f"char/{name}.png")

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

    def spells(self) -> list[tuple[str, Obj]]:
        return [
            (ident, it)
            for ident, it in self.data.get("items", {}).items()
            if it.get("spell") and it["spell"].get("power")
        ]

    def reward_text(self, enemy: Obj) -> Markup:
        """What an enemy gives: coins, XP, SP first, then items with their chance."""
        points: list[str] = []
        things: list[str] = []
        for r in enemy.get("reward") or []:
            item = r["item"]
            if item in HIDDEN_ITEMS or item in PAGELESS:
                name = self.game_name(item) or item
                points.append(f"{r['qty']} {html.escape(name)}")
                continue
            qty = f"{r['qty']} x " if r["qty"] != 1 else ""
            chance = f" ({r['chance']}%)" if r.get("chance") else ""
            things.append(f"{qty}{self.link(item)}{chance}")
        # the text is escaped above and by `link`
        return Markup(", ".join(points + things))  # noqa: S704

    def spell_matchup(
        self, enemy: Obj
    ) -> tuple[list[tuple[float, str]], list[tuple[float, str]]]:
        """(best, worst) spell-book ids against an enemy.

        Mirrors the game: element_dmg_multiplier() for the enemy's elements, then
        dmg_weakness_multiplier(): x1.5 per listed weakness, /1.5 per listed strength.
        """
        table = self.data.get("elements", {})
        els = [e for e in enemy.get("elements", []) if e in table]
        weak = [w for w in enemy.get("weaknesses", []) or [] if isinstance(w, str)]
        strong = [w for w in enemy.get("strengths", []) or [] if isinstance(w, str)]
        best: list[tuple[float, str]] = []
        worst: list[tuple[float, str]] = []
        seen: set[str] = set()
        for ident, it in self.spells():
            name = it["spell"]["name"]
            if name in seen:
                continue
            seen.add(name)
            m = 1.0
            for a in it["spell"]["elements"]:
                if a in table:
                    for d in els:
                        m *= table[a][d]
                m *= 1.5 ** weak.count(a)
                m /= 1.5 ** strong.count(a)
            if m > 1.001:
                best.append((m, ident))
            elif m < 0.999:
                worst.append((m, ident))
        best.sort(key=lambda x: -x[0])
        worst.sort(key=lambda x: x[0])
        return best, worst

    def source_lines(self, item_id: str) -> list[Markup]:
        """Every way to get an item, as sentences with links (see `ItemSources`)."""
        return [self.md(x.text, inline=True) for x in self.sources.of(item_id)]

    def source_group(self, item_id: str) -> str:
        """Heading of the group of the item's main source (or the no-source group)."""
        return self.sources.group_title(item_id)

    def enter(self, section_id: str) -> str:
        """Called by the section template: pictures shown from here belong to it."""
        self.current_section = section_id
        return ""

    # ------------------------------------------------ new in this edition
    def status_name(self, status_id: str) -> str:
        st = self.data.get("statuses", {}).get(status_id, {})
        return st.get("name") or status_id.removeprefix("s_").replace("_", " ").title()

    def condition_text(self, cond: str | None) -> Markup:
        """A game condition as readable HTML; unknown parts fall back to code."""
        if not cond:
            return Markup("")
        readable, raw = self.humanizer.describe_all(cond)
        parts = [str(self.md(t, inline=True)) for t in readable]
        parts += [f"<code>{html.escape(r)}</code>" for r in raw]
        return Markup("; ".join(parts))  # noqa: S704 - escaped above

    def raw_conditions(self) -> list[tuple[str, str]]:
        """(achievement, condition part) pairs that no humanize rule can read."""
        found: list[tuple[str, str]] = []
        for a in self.data.get("achievements", {}).values():
            for key in ("unlock_condition", "reveal_condition"):
                cond = a.get(key)
                if cond and cond != "False":
                    found.extend(
                        (a["name"], r) for r in self.humanizer.describe_all(cond)[1]
                    )
        return found

    # ------------------------------------------------ search, A-Z index, rules
    def entries(self) -> list[Obj]:
        """Every named entry of the guide: {n: name, k: kind, u: page#anchor}.

        Sections, items (written or in the catalog), achievements, and the game names
        of sections that are an enemy, place or character (`a: 1`: an alias, the name
        is not shown at the target). Used by the site search; the PDF's A-Z index
        leaves out the aliases.
        """
        out: list[Obj] = []
        seen: set[tuple[str, str]] = set()

        def add(name: object, kind: str, url: str, *, alias: bool = False) -> None:
            text = str(name or "").strip()
            key = (text.casefold(), url)
            if text and key not in seen:
                seen.add(key)
                out.append(
                    {"n": text, "k": kind, "u": url, **({"a": 1} if alias else {})}
                )

        for ch in self.chapters.values():
            add(ch["title"], "Chapter", f"{PAGE}#{ch['id']}")
        add("Downloads", "Chapter", f"{PAGE}#downloads")
        add("Credits", "Chapter", f"{PAGE}#credits", alias=True)
        for ch in self.chapters.values():
            for s in ch["sections"]:
                url = self.targets[s["id"]][0]
                add(s.get("title"), ch["title"], url)
                game = self.game_name(s["id"])
                if game and game != s.get("title"):
                    add(game, ch["title"], url, alias=True)
        items = self.data.get("items", {})
        for iid, it in items.items():
            if iid in self.targets and iid not in self.sections:
                shown = self.targets[iid][1] if iid in self.item_homes else it["name"]
                add(shown, "Item", self.targets[iid][0])
                if shown != it["name"]:
                    add(it["name"], "Item", self.targets[iid][0], alias=True)
        for ident, row in self.data.get("achievements", {}).items():
            add(row.get("name"), "Achievement", self.targets[ident][0])
        return out

    def section_facts(self) -> dict[str, minors.SectionFacts]:
        """Chapter and lewd content of every section, for the rule on minors."""
        enemies = self.data.get("enemies", {})
        facts: dict[str, minors.SectionFacts] = {}
        for s in self.sections.values():
            why: list[str] = []
            if s.get("lewd"):
                why.append("marked lewd")
            for b in s.get("blocks", []):
                if b.get("auto") != "enemy":
                    continue
                of = b.get("of") or s["id"]
                for eid in [of] if isinstance(of, str) else of:
                    e = enemies.get(eid, {})
                    if any(a.get("lewd") for a in e.get("attacks", [])):
                        why.append(f"{e.get('name', eid)} has lewd attacks")
            facts[s["id"]] = minors.SectionFacts(s["chapter"], tuple(why))
        return facts

    def check_minor_forms(self) -> None:
        """The hard rule: pictures of minors only on non-lewd story entries."""
        for msg in minors.violations(
            self.minor_rules, self.image_uses, self.section_facts()
        ):
            self.problems.add("minor_forms", msg)

    def availability_of(self, ident: str) -> Obj:
        """{status, why} of an achievement (status: see AVAILABILITY)."""
        found: Obj = self.availability.get("achievements", {}).get(ident, {})
        return found

    def availability_rows(self) -> list[Obj]:
        """Every achievement and scene with its status, for the summary section."""
        rows: list[Obj] = [
            {
                "kind": "Achievement",
                "title": a["name"],
                "link": ident,
                **self.availability_of(ident),
            }
            for ident, a in self.data.get("achievements", {}).items()
        ]
        rows += [
            {"kind": "Scene", "title": s["title"], "link": s.get("link"), **s}
            for s in self.availability.get("scenes", [])
        ]
        return rows

    def check_availability(self) -> None:
        achievements = self.data.get("achievements", {})
        known = self.availability.get("achievements", {})
        for ident in achievements:
            if known.get(ident, {}).get("status") not in AVAILABILITY:
                self.problems.add("config/availability.yaml", f"{ident}: no status")
        for ident in known:
            if ident not in achievements:
                self.problems.add("config/availability.yaml", f"unknown {ident}")
        for sc in self.availability.get("scenes", []):
            if sc.get("status") not in AVAILABILITY or not sc.get("why"):
                self.problems.add("config/availability.yaml", f"scene {sc.get('id')}")

    def has_snapshot_data(self, version: str) -> bool:
        return version in self.version_changes

    def versions(self) -> list[str]:
        """Versions offered by the 'highlight changes since' switch, oldest first."""
        found = {BASELINE_VERSION, *self.version_changes}
        return sorted(found, key=changes_mod.version_key)

    def version_info(self) -> list[Obj]:
        """The switch's buttons: id, label (e.g. DEV build) and whether data exists."""
        labels = self.version_config.get("labels") or {}
        return [
            {
                "id": v,
                "label": labels.get(v, ""),
                "data": v in self.version_changes,
                "dev": "dev" in str(labels.get(v, "")).lower(),
            }
            for v in self.versions()
        ]

    def slug(self, text: str) -> str:
        """Anchor id for a heading."""
        return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "x"

    def variant(self, e: Obj) -> str:
        """' (A)' for enemies that exist in several versions (e_slime_A, _B, ...)."""
        m = re.search(r"_([A-Z])$", e["id"])
        return f" ({m.group(1)})" if m else ""

    def attack_effect(self, a: Obj) -> str:
        """What an attack does, in words."""
        parts = []
        if a.get("power"):
            parts.append(f"Power {a['power']}")
        effect = a.get("effect", "")
        if a.get("lewd"):
            label = next(
                (txt for key, txt in LEWD_EFFECTS if effect.startswith(key)), None
            )
            parts.append(label or "Sexual attack (raises arousal)")
        if a.get("description"):
            parts.append(str(a["description"]))
        return "; ".join(parts) or "\N{EM DASH}"

    def toc(self, ch: Chapter) -> list[tuple[str, str, str | None, str | None]]:
        """Sidebar entries of a chapter: (anchor, title, group, since)."""
        return [
            (s["id"], s.get("title", s["id"]), s.get("group"), s.get("since"))
            for s in ch["sections"]
        ]

    def chapter_changes(self, ch: Chapter) -> list[tuple[str, str, str | None]]:
        """What is new or changed since the baseline guide: (what, label, anchor)."""
        out: list[tuple[str, str, str | None]] = []
        for s in ch["sections"]:
            title = s.get("title", s["id"])
            if s.get("since"):
                out.append(("new section", title, s["id"]))
                continue
            parts = self.changed_parts(s)
            if parts:
                out.append(
                    ("new or changed parts", f"{title}: {', '.join(parts)}", s["id"])
                )
        return out

    def changed_parts(self, s: Section) -> list[str]:
        """Headings of the blocks (and counts of entries) marked `since:`."""
        parts: list[str] = []
        for b in s.get("blocks", []):
            if b.get("since"):
                parts.append(str(b.get("heading") or "an added block"))
                continue
            n = sum(
                1
                for key in ("list", "levels", "steps", "qa", "items")
                for x in b.get(key) or []
                if isinstance(x, dict) and x.get("since")
            )
            if n:
                parts.append(f"{n} added in {b.get('heading') or 'the text'}")
        return parts
