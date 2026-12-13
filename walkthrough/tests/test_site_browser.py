"""Browser tests of the built site: anchors land on the right entry, search works.

The guide is one page (index.html); the old per-chapter addresses are redirects. Its
internal links are followed at 1366x768. The target of each link must be the topmost
visible entry: its top edge at or just below the sticky header (never hidden under it,
never more than 40 px below it), although the pictures above it load lazily. The sidebar
must show the entry that was jumped to, and the "highlight changes since" choice must
survive every kind of navigation.
"""

import re
from html.parser import HTMLParser
from typing import TYPE_CHECKING, override
from urllib.parse import urldefrag, urljoin
lazy from collections.abc import Iterator
lazy from pathlib import Path

import pytest

from townofmagic.paths import GUIDE
from townofmagic.release import common
from townofmagic.walkthrough import yamlio

if TYPE_CHECKING:
    from playwright.sync_api import Browser, Page, ViewportSize

pytestmark = pytest.mark.site

VIEWPORT: ViewportSize = {"width": 1366, "height": 768}
SAMPLE = 150  # links followed (all of them when there are fewer)
TOLERANCE = 40  # px between the header's bottom edge and the target's top edge

BOOK = yamlio.load_text((GUIDE / "content" / "book.yaml").read_text(encoding="utf-8"))
CHAPTERS = [c["id"] for c in BOOK["chapters"]]
PAGES = ["index.html"]
REDIRECTS = [f"{c}.html" for c in (*CHAPTERS, "downloads")]

# what counts as an "entry" when checking that nothing else sits above the target
ENTRIES = "section.sec[id], .idxrow[id], .ach[id], tr[id], p.dropidx[id], h1[id]"
# the page re-aligns on the target once fonts and pictures settle: wait for that
SETTLED = """document.fonts.ready.then(() => new Promise(done =>
    requestAnimationFrame(() => requestAnimationFrame(done))))"""
PROBE = """([id, entries]) => {
    const el = document.getElementById(id);
    if (!el) return null;
    const header = document.querySelector('header.top').getBoundingClientRect().bottom;
    const top = el.getBoundingClientRect().top;
    const above = [...document.querySelectorAll(entries)].filter(e =>
        e !== el && !e.contains(el) && !el.contains(e)
        && e.getBoundingClientRect().top >= header - 1
        && e.getBoundingClientRect().top < top - 1).map(e => e.id);
    const atBottom = window.scrollY + window.innerHeight
        >= document.documentElement.scrollHeight - 2;
    return {header, top, above, atBottom, height: window.innerHeight};
}"""


class Links(HTMLParser):
    """The `href`s and `id`s of one page."""

    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []
        self.ids: set[str] = set()

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self.hrefs.append(a["href"] or "")
        if a.get("id"):
            self.ids.add(a["id"] or "")


def parse(path: Path) -> Links:
    links = Links()
    links.feed(path.read_text(encoding="utf-8"))
    return links


def internal_links(site: Path, name: str) -> list[str]:
    """Targets 'page.html#id' of the page's links that stay inside the site, unique."""
    out: dict[str, None] = {}
    for href in parse(site / name).hrefs:
        full = urljoin(f"http://x/{name}", href)
        base, frag = urldefrag(full)
        page = base.removeprefix("http://x/")
        if full.startswith("http://x/") and frag and page.endswith(".html"):
            out[f"{page}#{frag}"] = None
    return list(out)


def sample(items: list[str], n: int) -> list[str]:
    """`n` items spread evenly over the list (all of them when there are fewer)."""
    if len(items) <= n:
        return items
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    """A fresh context and page for each test (the browser is shared per worker)."""
    context = browser.new_context(viewport=VIEWPORT)
    pg = context.new_page()
    yield pg
    context.close()


def open_target(page: Page, site: Path, target: str) -> None:
    name, _, frag = target.partition("#")
    page.goto(f"{(site / name).as_uri()}#{frag}", wait_until="load")
    page.evaluate(SETTLED)


def test_every_internal_link_has_a_target(site: Path) -> None:
    ids = {name: parse(site / name).ids for name in PAGES}
    missing = [
        f"{name} -> {target}"
        for name in PAGES
        for target in internal_links(site, name)
        if target.split("#")[1] not in ids.get(target.split("#")[0], set())
    ]
    assert not missing, missing[:20]


def check_page(page: Page, site: Path, name: str, count: int) -> None:
    targets = sample(internal_links(site, name), count)
    wrong: list[str] = []
    for target in targets:
        open_target(page, site, target)
        found = page.evaluate(PROBE, [target.split("#")[1], ENTRIES])
        if found is None:
            wrong.append(f"{target}: no such element")
            continue
        offset = found["top"] - found["header"]
        if found["atBottom"]:  # the page cannot scroll further: just be on screen
            ok = found["header"] - 1 <= found["top"] < found["height"]
        else:
            ok = -1 <= offset <= TOLERANCE and not found["above"]
        if not ok:
            wrong.append(f"{target}: {offset:.0f}px from the header {found['above']}")
    assert not wrong, f"{name}: {len(wrong)}/{len(targets)} wrong: {wrong[:8]}"


@pytest.mark.parametrize("name", PAGES)
def test_anchor_lands_on_its_entry(page: Page, site: Path, name: str) -> None:
    check_page(page, site, name, SAMPLE)


@pytest.mark.parametrize("name", PAGES)
def test_anchor_lands_on_its_entry_when_the_header_wraps(
    browser: Browser, site: Path, name: str
) -> None:
    """On a narrow window the header takes two lines: the targets must clear it."""
    context = browser.new_context(viewport={"width": 800, "height": 900})
    try:
        page = context.new_page()
        check_page(page, site, name, 10)
        header = page.evaluate("document.querySelector('header.top').offsetHeight")
        assert header > 60
    finally:
        context.close()


def test_pictures_reserve_their_room(site: Path) -> None:
    """A picture without width and height moves the page when it loads."""
    bare = [
        f"{name}: {m[0][:60]}"
        for name in PAGES
        for m in re.finditer(r"<img [^>]*>", (site / name).read_text("utf-8"))
        if "width=" not in m[0] or "height=" not in m[0]
    ]
    assert not bare, bare[:5]


def test_header_height_follows_the_window(page: Page, site: Path) -> None:
    page.set_viewport_size({"width": 700, "height": 800})
    page.goto((site / "index.html").as_uri(), wait_until="load")
    var = page.evaluate(
        "getComputedStyle(document.documentElement).getPropertyValue('--hdr')"
    )
    real = page.evaluate("document.querySelector('header.top').offsetHeight")
    assert var.strip() == f"{real}px"


def test_search_finds_entries_with_the_keyboard(page: Page, site: Path) -> None:
    page.goto((site / "index.html").as_uri(), wait_until="load")
    page.keyboard.press("/")
    page.keyboard.type("celestian")
    assert page.locator("#qr a").count() > 1
    assert page.locator("#qr a small").first.inner_text()  # the kind of each result
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    chosen = page.locator("#qr a.sel")
    assert chosen.count() == 1
    href = chosen.get_attribute("href") or ""
    page.keyboard.press("Enter")
    page.wait_for_url(re.compile(re.escape(href) + "$"))
    page.goto((site / "index.html").as_uri(), wait_until="load")
    page.fill("#q", "celestian")
    page.keyboard.press("Escape")
    assert not page.locator("#qr").is_visible()


def test_search_index_covers_items_and_sections(site: Path) -> None:
    index = re.search(
        r"window\.SEARCH_INDEX=(.*);",
        (site / "static/search_index.js").read_text("utf-8"),
    )
    assert index
    names = {e["n"].casefold() for e in yamlio.load_text(index[1])}
    assert {"celestian form", "morden's lab"} & names or len(names) > 300


VERSIONS = [("0.76.006", ""), ("0.77.002", "DEV")]
MARKS = ".chg-add, .chg-mod, .chg-new"
INDEX = "index.html"
KEY = "tom-highlight-since"


def choose_version(page: Page, version: str) -> None:
    page.select_option("#vsel", version)


def chosen(page: Page) -> str:
    return str(page.evaluate("document.getElementById('vsel').value"))


@pytest.mark.parametrize(("version", "label"), VERSIONS)
def test_version_switch_marks_real_differences(
    page: Page, site: Path, version: str, label: str
) -> None:
    page.goto((site / INDEX).as_uri(), wait_until="load")
    choose_version(page, version)
    assert page.locator(".chg-add").count() > 0
    assert page.locator(".chg-mod").count() > 0
    option = page.locator(f'#vsel option[value="{version}"]')
    assert ("DEV build" in option.inner_text()) == bool(label)
    choose_version(page, "")
    assert page.locator(MARKS).count() == 0


COVERAGE = """() => {
    const c = window.TOM_CHANGES[document.getElementById('vsel').value];
    const bad = [];
    const rows = (k, id) => [...document.querySelectorAll(`[data-ent~="${k}:${id}"]`)];
    const listed = (k, id) => !!document.querySelector(`[data-unlisted="${k}:${id}"]`);
    for (const k in c.added) for (const id of c.added[k]) {
        const r = rows(k, id);
        if (r.length ? !r.some(e => e.classList.contains('chg-add')) : !listed(k, id))
            bad.push(`added ${k}:${id}`);
    }
    for (const k in c.changed) for (const id in c.changed[k])
    for (const f in c.changed[k][id]) {
        const r = rows(k, id);
        if (!r.length) { if (!listed(k, id)) bad.push(`changed ${k}:${id}`); continue; }
        const hit = r.some(row => {
            const sel = `[data-f~="${f}"]`;
            const cell = row.matches(sel) ? row : row.querySelector(sel);
            return cell && cell.classList.contains('chg-mod') && !cell.dataset.nocell
                && cell.title.startsWith('Was in');
        });
        if (!hit) bad.push(`field ${k}:${id}.${f}`);
    }
    return bad;
}"""


@pytest.mark.parametrize(("version", "label"), VERSIONS)
def test_every_change_is_marked_on_a_cell_or_listed(
    page: Page, site: Path, version: str, label: str
) -> None:
    """Each changed field lights its own cell; added or changed things the guide does
    not show are listed per chapter instead."""
    del label
    page.goto((site / INDEX).as_uri(), wait_until="load")
    choose_version(page, version)
    assert page.evaluate(COVERAGE) == []
    assert page.locator(".chgunlisted.on").count() > 0
    choose_version(page, "")
    assert page.locator(".chgunlisted.on").count() == 0


@pytest.mark.parametrize(("version", "label"), VERSIONS)
def test_real_versions_ignore_old_guide_tags(
    page: Page, site: Path, version: str, label: str
) -> None:
    """`since:` tags mean "not in the 0.67 guide": only the 0.67 baseline shows them."""
    del label
    page.goto((site / INDEX).as_uri(), wait_until="load")
    choose_version(page, version)
    assert page.locator(".since.shown, .newdot.shown, .chg-new").count() == 0
    choose_version(page, "0.67.010")
    assert page.locator(".since.shown, .newdot.shown").count() > 0


def test_version_switch_is_a_keyboard_dropdown(page: Page, site: Path) -> None:
    page.goto((site / INDEX).as_uri(), wait_until="load")
    assert page.evaluate("document.getElementById('vsel').tagName") == "SELECT"
    assert page.evaluate("document.querySelector('label[for=vsel]') !== null")
    page.focus("#vsel")
    page.keyboard.press("ArrowDown")
    assert chosen(page) == "0.67.010"
    page.keyboard.press("ArrowDown")
    assert chosen(page) == "0.76.006"
    assert page.locator(".chg-add").count() > 0
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")
    assert chosen(page) == ""
    assert page.locator(MARKS).count() == 0


def test_version_choice_survives_navigation(page: Page, site: Path) -> None:
    """The choice stays through jumps, a reload and the old chapter addresses."""
    page.goto((site / INDEX).as_uri(), wait_until="load")
    choose_version(page, "0.76.006")
    marked = page.locator(MARKS).count()
    assert marked > 0
    for chapter in ("introduction", "items", "enemies", "achievements"):
        page.click(f'nav.side a.ch[href="#{chapter}"]')
        assert chosen(page) == "0.76.006", chapter
        assert page.locator(MARKS).count() == marked, chapter
    page.reload(wait_until="load")
    assert chosen(page) == "0.76.006"
    assert page.locator(MARKS).count() == marked
    for name in ("items.html", "enemies.html#i_plumberry"):
        page.goto(
            (site / name.split("#")[0]).as_uri() + name[len(name.split("#")[0]) :]
        )
        page.wait_for_url(re.compile(r"index\.html"))
        page.wait_for_load_state("load")
        assert chosen(page) == "0.76.006", name
        assert page.locator(MARKS).count() == marked, name
    assert page.evaluate(f"localStorage.getItem('{KEY}')") == "0.76.006"
    choose_version(page, "")
    page.reload(wait_until="load")
    assert chosen(page) == ""
    assert page.locator(MARKS).count() == 0


@pytest.mark.parametrize("name", REDIRECTS)
def test_old_chapter_addresses_redirect_into_the_page(
    page: Page, site: Path, name: str
) -> None:
    text = (site / name).read_text(encoding="utf-8")
    assert len(text) < 1500
    page.goto((site / name).as_uri(), wait_until="load")
    page.wait_for_url(re.compile(r"index\.html#" + name.removesuffix(".html") + "$"))
    assert page.evaluate("document.getElementById(location.hash.slice(1)) !== null")


def test_old_addresses_keep_their_entry(page: Page, site: Path) -> None:
    page.goto((site / "items.html").as_uri() + "#i_plumberry", wait_until="load")
    page.wait_for_url(re.compile(r"index\.html#i_plumberry$"))
    page.evaluate(SETTLED)
    found = page.evaluate(PROBE, ["i_plumberry", ENTRIES])
    assert found
    assert -1 <= found["top"] - found["header"] <= TOLERANCE


def sidebar_sample(site: Path, count: int) -> list[tuple[str, str]]:
    """(chapter id, section anchor) of `count` sidebar links spread over the guide."""
    found: list[tuple[str, str]] = []
    block = ""

    class Nav(HTMLParser):
        in_nav = False

        @override
        def handle_starttag(
            self, tag: str, attrs: list[tuple[str, str | None]]
        ) -> None:
            nonlocal block
            a = dict(attrs)
            if tag == "nav":
                self.in_nav = True
            if self.in_nav and a.get("data-ch"):
                block = a["data-ch"] or ""
            href = a.get("href") or ""
            if (
                self.in_nav
                and tag == "a"
                and href.startswith("#")
                and ("ch" not in (a.get("class") or "").split())
            ):
                found.append((block, href[1:]))

        @override
        def handle_endtag(self, tag: str) -> None:
            if tag == "nav":
                self.in_nav = False

    Nav().feed((site / INDEX).read_text(encoding="utf-8"))
    assert len(found) > 100
    return [
        (c, a) for c, a in (found[i] for i in range(0, len(found), len(found) // count))
    ]


def active_href(page: Page) -> list[str]:
    return list(
        page.evaluate(
            "[...document.querySelectorAll('nav.side a.active')]"
            ".map(a => a.getAttribute('href'))"
        )
    )


def test_sidebar_shows_the_entry_that_was_clicked(page: Page, site: Path) -> None:
    """Click 30 sidebar links: the highlighted one is the clicked one (not the entry
    above it), right after the jump and once the page has settled."""
    page.goto((site / INDEX).as_uri(), wait_until="load")
    sample = sidebar_sample(site, 30)
    assert len(sample) >= 30
    wrong: list[str] = []
    for chapter, anchor in sample:
        page.click(f'nav.side a.ch[href="#{chapter}"]')
        page.click(f'nav.side .secs a[href="#{anchor}"]')
        now = active_href(page)
        page.evaluate(SETTLED)
        later = active_href(page)
        if now != [f"#{anchor}"] or later != [f"#{anchor}"]:
            wrong.append(f"{anchor}: {now} then {later}")
    assert not wrong, wrong[:6]


def test_sidebar_shows_the_entry_at_the_top_when_scrolling(
    page: Page, site: Path
) -> None:
    """Scrolling by hand (no jump): the entry whose top is at the header is current."""
    page.goto((site / INDEX).as_uri(), wait_until="load")
    wrong: list[str] = []
    for _, anchor in sidebar_sample(site, 30):
        page.evaluate(
            """(id) => { const el = document.getElementById(id);
                window.scrollTo(0, el.getBoundingClientRect().top + scrollY
                    - document.querySelector('header.top').offsetHeight - 6 + 3); }""",
            anchor,
        )
        page.evaluate(SETTLED)
        if active_href(page) != [f"#{anchor}"]:
            wrong.append(f"{anchor}: {active_href(page)}")
    assert not wrong, wrong[:6]


def test_sidebar_follows_a_hash_on_load(page: Page, site: Path) -> None:
    for _, anchor in sidebar_sample(site, 8):
        page.goto(f"{(site / INDEX).as_uri()}#{anchor}", wait_until="load")
        page.evaluate(SETTLED)
        assert active_href(page) == [f"#{anchor}"], anchor


def test_search_result_jumps_and_the_sidebar_follows(page: Page, site: Path) -> None:
    page.goto((site / INDEX).as_uri(), wait_until="load")
    page.fill("#q", "doppelganger")
    first = page.locator("#qr a").first
    target = (first.get_attribute("href") or "").split("#")[1]
    first.click()
    page.evaluate(SETTLED)
    assert not page.locator("#qr").is_visible()
    found = page.evaluate(PROBE, [target, ENTRIES])
    assert found
    assert -1 <= found["top"] - found["header"] <= TOLERANCE
    assert len(active_href(page)) == 1


def test_pictures_load_lazily(page: Page, site: Path) -> None:
    html = (site / INDEX).read_text(encoding="utf-8")
    images = re.findall(r"<img [^>]*>", html)
    assert len(images) > 1000
    eager = [m for m in images if 'loading="lazy"' not in m]
    assert 1 <= len(eager) <= 3  # only the cover: the first screenful
    assert all('decoding="async"' in m for m in images if 'loading="lazy"' in m)
    page.goto((site / INDEX).as_uri(), wait_until="load")
    page.wait_for_timeout(300)
    loaded = page.evaluate(
        "performance.getEntriesByType('resource')"
        ".filter(e => e.name.includes('/assets/')).length"
    )
    assert loaded < 60, loaded  # of more than 500 distinct pictures
    assert page.evaluate("document.body.scrollHeight") > 20000


def test_page_weight_budget(site: Path) -> None:
    html = sum(f.stat().st_size for f in site.glob("*.html"))
    pictures = sum(
        f.stat().st_size for f in (site / "assets").rglob("*") if f.is_file()
    )
    assert html < 1_600_000, html
    assert pictures < 3_000_000, pictures


def test_top_bar_shows_the_full_guide_version(page: Page, site: Path) -> None:
    page.goto((site / INDEX).as_uri(), wait_until="load")
    version = common.version_string("walkthrough")
    assert version in page.locator("header.top").inner_text()
    assert version in page.locator("footer").inner_text()
