"""Site structure tests (no browser, no game): data, pages and the change switch."""

import json
import re
from html import escape as html_escape
lazy from pathlib import Path

import pytest
from PIL import Image

from townofmagic.paths import GENERATED, GUIDE
from townofmagic.release import common
from townofmagic.walkthrough import changes, yamlio
lazy from townofmagic.walkthrough.book import Book

# the tests of this file share the loaded book (and site): one xdist worker
pytestmark = pytest.mark.xdist_group("static-site")


def test_no_print_page_and_no_pdf_link_without_pdf(site: Path) -> None:
    assert not (site / "print.html").exists()
    assert not (site / "single.html").exists()
    assert "Patchez" not in "".join(f.name for f in site.glob("*.pdf"))
    assert not list(site.glob("*.pdf"))


def test_no_checked_badge(site: Path) -> None:
    for page in site.glob("*.html"):
        assert "checked for" not in page.read_text(encoding="utf-8").lower()


def test_achievements_page_lists_all(site: Path) -> None:
    data = yamlio.load_text((GENERATED / "achievements.yaml").read_text("utf-8"))
    html = (site / "index.html").read_text(encoding="utf-8")
    assert len(data) == 69
    assert all(
        html_escape(a["name"]).replace("&#x27;", "&#39;") in html for a in data.values()
    )


def test_achievements_are_cards_with_a_full_width_description(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    assert html.count('class="ach" id="ach_') == 69
    assert 'class="achdesc"' in html
    assert 'class="plain achievements"' not in html  # no narrow table columns
    css = (GUIDE / "static" / "style.css").read_text(encoding="utf-8")
    assert (
        ".achbody { flex: 1;" in css
    )  # the text column takes the width left of the icon


def test_the_appendix_chapters_are_gone(site: Path) -> None:
    for name in ("item-index", "location-index", "enemy-index"):
        assert not (site / f"{name}.html").exists()
    for page in site.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert "Appendix" not in text
        assert not re.search(r"(item|location|enemy)-index\.html", text)


def test_the_site_has_a_search_box_and_an_index(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    assert 'id="q"' in html
    raw = (site / "static" / "search_index.json").read_text(encoding="utf-8")
    entries = json.loads(raw)
    assert len(entries) > 300
    assert all({"n", "k", "u"} <= set(e) for e in entries)
    assert {"Item", "Achievement"} <= {e["k"] for e in entries}
    assert any(e["u"].startswith("index.html#i_") for e in entries)
    # the same data as a script, so the search works from file:// too
    js = (site / "static" / "search_index.js").read_text(encoding="utf-8")
    assert js.startswith("window.SEARCH_INDEX=")


def test_the_pdf_index_is_not_on_the_site(site: Path) -> None:
    for page in site.glob("*.html"):
        assert "azindex" not in page.read_text(encoding="utf-8")


def test_item_rows_list_every_source(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    assert 'class="srcs tiny"' in html
    assert "Sold in shops" in html  # the catalog groups items by main source
    assert "Sold at" in html


def test_all_item_entries_have_an_anchor(site: Path, book: Book) -> None:
    html = "".join(p.read_text(encoding="utf-8") for p in site.glob("*.html"))
    hidden = book.hidden_items()
    missing = [
        i for i in book.data["items"] if i not in hidden and f'id="{i}"' not in html
    ]
    assert not missing[:5]


def test_every_enemy_is_listed_or_excluded(book: Book) -> None:
    enemies = set(book.data["enemies"])
    listed = {e["id"] for e in book.enemy_index.rendered}
    assert listed | set(book.enemy_index.excluded) == enemies
    assert not listed & set(book.enemy_index.excluded)


def test_lewd_attacks_are_marked(site: Path) -> None:
    assert "lewd attack" in (site / "index.html").read_text(encoding="utf-8")


def test_version_switch_is_a_dropdown_of_the_older_builds(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    assert "Highlight changes since" in html
    switch = html.split('class="vswitch"')[1].split("</select>")[0]
    assert '<select id="vsel">' in switch
    assert "<button" not in switch
    options = re.findall(r'<option value="([^"]*)">([^<]*)</option>', switch)
    assert [v for v, _ in options] == ["", "0.67.010", "0.76.006", "0.77.002"]
    assert dict(options)["0.77.002"] == "0.77.002 (DEV build)"  # a developer build
    assert "DEV" not in dict(options)["0.76.006"]
    book = (site / "static" / "changes.js").read_text(encoding="utf-8")
    found = re.search(r"TOM_VERSIONS=(\[.*?\]);", book)
    assert found
    versions = json.loads(found[1])
    assert {v["id"] for v in versions if v["dev"]} == {"0.77.002"}
    assert {v["id"] for v in versions if v["data"]} == {"0.76.006", "0.77.002"}


def test_the_guide_is_one_page_with_a_section_per_chapter(
    site: Path, book: Book
) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    for ch in book.book["chapters"]:
        assert f'<div class="chap" id="{ch["id"]}">' in html
    assert '<div class="chap" id="downloads">' in html
    assert 'id="credits"' in html
    ids = re.findall(r'\bid="([^"]+)"', html)
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    assert not dupes, dupes[:10]
    assert "<script" in html and html.count("<header") == 1


def test_old_chapter_addresses_are_tiny_redirects(site: Path, book: Book) -> None:
    for ch in [c["id"] for c in book.book["chapters"]] + ["downloads"]:
        text = (site / f"{ch}.html").read_text(encoding="utf-8")
        assert len(text) < 1500
        assert f'url=index.html#{ch}"' in text
        assert "location.hash" in text  # an old link with an #entry keeps it


def test_every_picture_has_its_size_and_loads_lazily(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    pictures = re.findall(r"<img [^>]*>", html)
    assert len(pictures) > 1000
    for tag in pictures:
        assert 'width="' in tag
        assert 'height="' in tag
        assert 'loading="lazy"' in tag or 'loading="eager"' in tag
        assert 'src="assets/' in tag


def shown(im: Image.Image) -> bytes:
    """What a viewer sees: the picture on a flat background (the RGB of fully
    transparent pixels is invisible, and lossless WebP is free to drop it)."""
    rgba = im.convert("RGBA")
    return Image.alpha_composite(
        Image.new("RGBA", rgba.size, (255, 0, 255, 255)), rgba
    ).tobytes()


def test_site_pictures_are_webp_and_pixel_art_is_lossless(
    site: Path, book: Book
) -> None:
    served = {
        m[2]
        for m in re.finditer(
            r'<img [^>]*src="(assets/([^"]+))"',
            (site / "index.html").read_text("utf-8"),
        )
    }
    assert served
    webp = [r for r in served if r.endswith(".webp")]
    assert len(webp) > len(served) * 0.9
    # a pixel-art icon is identical to the game's own picture, pixel for pixel
    icons = [r for r in webp if r.startswith("game/ICON/")][:40]
    assert icons
    for rel in icons:
        with (
            Image.open(site / "assets" / rel) as got,
            Image.open(book.root / "assets" / rel.replace(".webp", ".png")) as want,
        ):
            assert got.size == want.size
            assert shown(got) == shown(want), rel
    pictures = sum(
        f.stat().st_size for f in (site / "assets").rglob("*") if f.is_file()
    )
    originals = sum(
        (book.root / "assets" / r.replace(".webp", ".png")).stat().st_size
        for r in served
    )
    assert pictures < originals / 2


def test_older_builds_show_real_differences(book: Book) -> None:
    assert set(book.version_changes) == {"0.76.006", "0.77.002"}  # not the current one
    for version, found in book.version_changes.items():
        counts = found.counts()
        assert counts["added"] > 0, version
        assert counts["changed"] > 0, version
    older, newer = (book.version_changes[v] for v in ("0.76.006", "0.77.002"))
    assert older.counts()["added"] > newer.counts()["added"]


def test_version_key_orders_numerically() -> None:
    assert changes.version_key("0.67.010") < changes.version_key("0.77.5")


def test_every_achievement_has_a_status_and_a_badge(site: Path, book: Book) -> None:
    rows = book.availability_rows()
    assert {r["status"] for r in rows} <= {
        "always",
        "missable",
        "exclusive",
        "unverified",
    }
    assert sum(r["kind"] == "Achievement" for r in rows) == 69
    assert all(r["why"] for r in rows)
    html = (site / "index.html").read_text(encoding="utf-8")
    assert html.count('class="avail avail-') == 69
    assert 'id="missable_exclusive"' in html
    assert "One save or several?" in html
    assert 'class="plain availtable"' in html


def test_lewd_attack_tags_explain_themselves(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    assert 'id="lewd_attacks"' in html
    tags = html.count('class="lewdtag" href="#lewd_attacks"')
    assert tags > 20
    assert 'class="lewdtag" title' not in html
    assert html.index('id="lewd_attacks"') < html.index('class="lewdtag"')


def test_static_assets_are_cache_busted(site: Path) -> None:
    """Script/style links carry a content hash, so browsers never run a stale copy."""
    page = (site / "index.html").read_text(encoding="utf-8")
    links = re.findall(r'static/([\w.-]+\.(?:js|css))(\?v=[0-9a-f]{10})?"', page)
    assert links
    assert all(stamp for _, stamp in links), links


def test_sidebar_links_the_offline_zip_of_this_release(site: Path) -> None:
    url = common.asset_url("walkthrough", common.zip_name("walkthrough"))
    html = (site / "index.html").read_text(encoding="utf-8")
    assert f'id="offline-dl" href="{url}"' in html
