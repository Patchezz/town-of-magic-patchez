"""Build the Town of Magic guide (a book-style website) from YAML.

    uv run tom-build            # writes public/ (open public/index.html), with the PDF
    uv run tom-build --check    # only validate content and links
    uv run tom-build --no-pdf   # site without the PDF edition

Inputs (all under walkthrough/)
    content/book.yaml          title, credits, chapter order
    content/**/*.yaml          the guide text: one section per file (docs/SCHEMA.md)
    data/generated/*.yaml     facts from the game code (drops, prices, recipes, attacks,
                               achievements...) for `auto:` blocks
    assets/                    pictures (see extract_images.py)
    templates/, static/        layout

Links: write [[id]] or [[id|shown text]] anywhere in the text. `id` is a section id
(usually the game's own name such as l_forest, e_ghost, i_magic_beans) - every game
item, location and rendered enemy is linkable even without a hand-written section.

This module renders the pages and writes them; `build_site` (tom-build) drives it,
adds the downloads page and the PDF.
"""

import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
lazy from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from townofmagic.release import common
from townofmagic.site.images import Picture, convert_all
from townofmagic.walkthrough.book import BASELINE_VERSION, TIER_ICONS, Book
from townofmagic.walkthrough.book_core import HIDDEN_ITEMS, PAGE
from townofmagic.walkthrough.changes import version_key as changes_version_key
from townofmagic.walkthrough.sources import TIER_NAMES

if TYPE_CHECKING:
    from townofmagic.walkthrough.models import Chapter, Obj

ASSET_RX = re.compile(r'@ROOT@assets/([^"\')\s]+)')
IMG_RX = re.compile(r'<img ([^>]*?)src="(assets/[^"]+)"([^>]*)>')
ASSET_REF_RX = re.compile(r'assets/([^"\')\s]+)')
PRINT_PAGE = "print.html"


@dataclass
class Site:
    """The rendered pages of one build, before anything is written."""

    book: Book
    pages: dict[str, str] = field(default_factory=dict)
    chapters: list[Chapter] = field(default_factory=list)


def make_env(book: Book, extra: Obj) -> Environment:
    env = Environment(
        loader=FileSystemLoader(book.root / "templates"),
        autoescape=select_autoescape(["html"]),
        trim_blocks=True,
        lstrip_blocks=True,
        extensions=["jinja2.ext.do"],
    )
    enemies = book.data.get("enemies", {})

    def ename(ident: str) -> str:
        name: str = enemies.get(ident, {}).get("name", ident)
        return name

    def mdi(text: str) -> Markup:
        return book.md(text, inline=True)

    def link(ident: str, label: str | None = None) -> Markup:
        return Markup(book.link(ident, label))  # noqa: S704 - book.link escapes

    env.filters["ename"] = ename
    env.filters["mdi"] = mdi
    context: Obj = {
        "B": book,
        "md": book.md,
        "link": link,
        "img": book.img,
        "icon": book.icon,
        "data": book.data,
        "book": book.book,
        "TIER_NAMES": TIER_NAMES,
        "TIER_ICONS": TIER_ICONS,
        "HIDDEN_ITEMS": HIDDEN_ITEMS,
        "meta": book.data.get("meta", {}),
        "baseline": BASELINE_VERSION,
        "guide_version": common.version_string("walkthrough"),
        "pdf_name": extra.get("pdf_name"),
        "enemy_index": book.enemy_index,
        "versions": book.version_info(),
    }
    env.globals.update(context)
    return env


def render_pages(book: Book, extra: Obj) -> Site:
    """Render every page (and the print edition) into memory."""
    env = make_env(book, extra)
    site = Site(book)
    site.chapters = [book.chapters[c["id"]] for c in book.book["chapters"]]
    chapter_globals: Obj = {"chapters": site.chapters}
    env.globals.update(chapter_globals)

    def render(url: str, template: str, **ctx: object) -> None:
        book.current = url
        book.current_section = None
        site.pages[url] = env.get_template(template).render(page_url=url, **ctx)

    render(PAGE, "index.html", **extra)
    render(PRINT_PAGE, "print.html", az_index=az_index(book.entries()), **extra)
    # the old per-chapter addresses keep working: each one redirects into the page
    old = {c["id"]: c["title"] for c in site.chapters}
    if "downloads" in extra:
        old["downloads"] = "Downloads"
    for ident, title in old.items():
        render(f"{ident}.html", "redirect.html", target=ident, title=title)
    return site


def az_index(entries: list[Obj]) -> list[tuple[str, list[Obj]]]:
    """Names for the PDF's A-Z index: [(letter, [entry, ...])], one link per name."""
    letters: dict[str, list[Obj]] = {}
    seen: set[str] = set()
    for e in sorted(entries, key=lambda e: e["n"].casefold()):
        key = e["n"].casefold()
        if e.get("a") or key in seen:
            continue
        seen.add(key)
        first = e["n"][:1].upper()
        letters.setdefault(first if first.isalpha() else "#", []).append(e)
    return sorted(letters.items())


def check_enemies(book: Book) -> None:
    """Enemy coverage: which fightable enemies have a section of their own."""
    idx = book.enemy_index
    enemies = book.data.get("enemies", {})
    for eid in enemies:
        if eid not in idx.rendered_ids and eid not in idx.excluded:
            book.problems.add("enemies", f"{eid} is in the data but not classified")
    for eid in idx.excluded:
        if eid not in enemies:
            book.problems.add("config/enemy_groups.yaml", f"unknown enemy id {eid}")
    bare = [e["name"] for e in idx.rendered if e["id"] not in book.targets]
    print(
        f"enemies: {len(enemies)} in the data, {len(idx.rendered)} fought or allied, "
        f"{len(idx.rendered) - len(bare)} with a guide section, "
        f"{len(idx.excluded)} excluded (NPCs, outfit and child forms, ...)"
    )
    if bare:
        print(f"  without a section of their own ({len(bare)}):", ", ".join(bare[:12]))


def check_items(book: Book) -> None:
    """Items with no source found (they are grouped as 'Other' in the catalog)."""
    names = [book.item(i).get("name", i) for i in book.sources.without_source()]
    print(f"items with no source found: {len(names)}")
    if names:
        print("  first 20:", ", ".join(names[:20]))
    home = len(book.item_homes)
    print(
        f"item entries: {home} written in the item chapters, "
        f"{sum(1 for i in book.data.get('items', {}) if i in book.targets)}"
        " item entries in total"
    )


def check_achievements(book: Book) -> None:
    """Unlock conditions still shown as game code (add a rule to humanize.yaml)."""
    raw = book.raw_conditions()
    print(f"achievement conditions shown as raw game code: {len(raw)}")
    for name, part in raw[:20]:
        print(f"  {name}: {part}")


def check_search(book: Book) -> None:
    entries = book.entries()
    print(f"search index: {len(entries)} entries")
    if book.pageless:
        print(
            f"{len(book.pageless)} game names are mentioned but have no page of their "
            "own (shown as plain text)"
        )


def to_print_links(body: str, chapter_ids: set[str]) -> str:
    """One-page edition: every cross-reference becomes an in-page anchor."""
    have = set(re.findall(r'id="([^"]+)"', body))

    def anchor(m: re.Match[str]) -> str:
        target = m.group(1)
        if target in chapter_ids:
            return f'href="#ch-{target}"'
        if target in have:
            return f'href="#{target}"'
        return f'href="{common.SITE_URL}#{target}"'  # never a relative file link

    return re.sub(rf'href="{re.escape(PAGE)}#([^"]+)"', anchor, body)


def finish_images(body: str, pictures: dict[str, Picture], *, lazy: bool) -> str:
    """Point every picture at the file that is served, give it its width and height
    (the page does not jump, and an anchor does not slide off its target, when pictures
    load) and, on the site, make it load lazily: only what is near the screen."""

    def finished(m: re.Match[str]) -> str:
        before, src, after = m.groups()
        pic = pictures[src.removeprefix("assets/")]
        attrs = f" {before} {after}"
        extra = ""
        if " width=" not in attrs:
            extra += f' width="{pic.width}" height="{pic.height}"'
        if lazy and " loading=" not in attrs:
            extra += ' loading="lazy" decoding="async"'
        return f'<img {before}src="assets/{pic.rel}"{extra}{after}>'

    body = IMG_RX.sub(finished, body)
    return ASSET_REF_RX.sub(
        lambda m: (
            "assets/" + pictures[m.group(1)].rel
            if m.group(1) in pictures
            else m.group(0)
        ),
        body,
    )


def write_pages(
    site: Site, out: Path, names: set[str], *, optimize: bool
) -> dict[str, Picture]:
    """Write the chosen pages with static files, search index, change data, pictures.

    `optimize` is for the site: WebP pictures that load lazily. The print edition
    keeps the original pictures."""
    book = site.book
    chapter_ids = {c["id"] for c in site.chapters}
    used = {rel for url in names for rel in ASSET_RX.findall(site.pages[url])}
    pictures = convert_all(book.root, out, used, webp=optimize)
    pages: dict[str, str] = {}
    for url in names:
        body = site.pages[url].replace("@ROOT@", "")
        if url == PRINT_PAGE:
            body = to_print_links(body, chapter_ids)
        else:
            body = body.replace(f'href="{PAGE}#', 'href="#')
        pages[url] = finish_images(body, pictures, lazy=optimize)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(book.root / "static", out / "static", dirs_exist_ok=True)
    entries = book.entries()
    (out / "static" / "search_index.json").write_text(
        json.dumps(entries, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    (out / "static" / "search_index.js").write_text(
        "window.SEARCH_INDEX="
        + json.dumps(entries, ensure_ascii=False, separators=(",", ":"))
        + ";",
        encoding="utf-8",
    )
    changes = {v: c.as_json() for v, c in book.version_changes.items()}
    (out / "static" / "changes.js").write_text(
        "window.TOM_VERSIONS="
        + json.dumps(book.version_info(), ensure_ascii=False)
        + ";window.TOM_CHANGES="
        + json.dumps(changes, ensure_ascii=False)
        + ";window.TOM_ENTS="
        + json.dumps(changed_entities(book), ensure_ascii=False)
        + ";",
        encoding="utf-8",
    )
    for url, body in pages.items():
        (out / url).write_text(
            cache_bust(body, out / "static"), encoding="utf-8", newline="\n"
        )
    return pictures


STATIC_RX = re.compile(r'((?:\.\./)*static/([\w.-]+\.(?:js|css)))"')


def cache_bust(body: str, static: Path) -> str:
    """Add `?v=<content hash>` to static JS/CSS links so a rebuild never runs stale
    cached scripts (browsers cache file:// and Pages assets alike)."""

    def stamp(m: re.Match[str]) -> str:
        f = static / m.group(2)
        if not f.is_file():
            return m.group(0)
        digest = hashlib.sha256(f.read_bytes()).hexdigest()[:10]
        return f'{m.group(1)}?v={digest}"'

    return STATIC_RX.sub(stamp, body)


ENTITY_CHAPTER = {
    "items": "items",
    "formulas": "items",
    "enemies": "enemies",
    "locations": "locations",
    "achievements": "achievements",
    "shops": "places",
}


def changed_entities(book: Book) -> dict[str, Obj]:
    """`kind:id` -> name, chapter and whether the guide leaves it out by design.

    For everything any version switch reports as added or changed, so the page can
    list what has no entry of its own (see site.js).
    """
    wanted: set[tuple[str, str]] = set()
    for c in book.version_changes.values():
        wanted |= {(k, i) for k, ids in c.added.items() for i in ids}
        wanted |= {(k, i) for k, rows in c.changed.items() for i in rows}
    excluded = book.enemy_index.excluded
    out: dict[str, Obj] = {}
    for kind, ident in sorted(wanted):
        row = book.data.get(kind, {}).get(ident, {})
        out[f"{kind}:{ident}"] = {
            "n": str(row.get("name") or ident),
            "c": ENTITY_CHAPTER.get(kind, ""),
            "x": kind == "enemies" and ident in excluded,
        }
    return out


def report_versions(book: Book) -> None:
    """Rows added / changed / removed against each older version offered."""
    for v, ch in sorted(
        book.version_changes.items(), key=lambda kv: changes_version_key(kv[0])
    ):
        n = ch.counts()
        print(
            f"version {v}: {n['added']} rows added, {n['changed']} changed, "
            f"{n['removed']} removed since then"
        )


def report(book: Book) -> None:
    check_enemies(book)
    check_items(book)
    check_achievements(book)
    check_search(book)
    report_versions(book)
    book.check_minor_forms()
    book.check_availability()
    if book.problems:
        uniq = sorted(set(book.problems))
        print(f"{len(uniq)} problem(s):")
        for p in uniq[:200]:
            print("  -", p)


def build(
    root: Path,
    out: Path | None,
    *,
    check_only: bool = False,
    extra: Obj | None = None,
    print_dir: Path | None = None,
) -> int:
    """Render the guide. `out` gets the site (without the print page); `print_dir`
    gets print.html with its assets, as the input for the PDF.

    `extra` is template context; with a `downloads` key a downloads page is added,
    with `pdf_name` the PDF links are shown.
    """
    book = Book(root)
    site = render_pages(book, extra or {})
    report(book)
    if check_only:
        return 1 if book.problems else 0
    if out is not None:
        if out.is_dir():
            shutil.rmtree(out)
        names = set(site.pages) - {PRINT_PAGE}
        pictures = write_pages(site, out, names, optimize=True)
        print(f"wrote {len(names)} pages, {len(pictures)} pictures -> {out}")
    if print_dir is not None:
        if print_dir.is_dir():
            shutil.rmtree(print_dir)
        write_pages(site, print_dir, {PRINT_PAGE}, optimize=False)
    return 1 if book.problems else 0
