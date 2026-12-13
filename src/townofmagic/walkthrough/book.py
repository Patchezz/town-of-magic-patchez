"""The guide as data for the templates and checks (search index, rules, versions).

`BookCore` (book_core.py) loads the content and resolves links and pictures; `Book` adds
the facts the page templates and the build checks ask for.
"""

import html
import re

from markupsafe import Markup

from townofmagic.walkthrough import changes as changes_mod
from townofmagic.walkthrough import minors
from townofmagic.walkthrough.book_core import (
    HIDDEN_ITEMS,
    PAGE,
    PAGELESS,
    BookCore,
)
lazy from townofmagic.walkthrough.models import Chapter, Obj, Section

AVAILABILITY = ("always", "missable", "exclusive", "unverified")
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


class Book(BookCore):
    """The guide as data, plus the facts the templates and checks ask for."""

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
