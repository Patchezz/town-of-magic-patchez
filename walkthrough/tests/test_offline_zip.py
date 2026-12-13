"""The walkthrough zip: its layout, and the guide working from file:// unzipped."""

import re
import zipfile
from typing import TYPE_CHECKING
lazy from collections.abc import Iterator
lazy from pathlib import Path

import pytest

from townofmagic.release import common, package

if TYPE_CHECKING:
    from playwright.sync_api import Browser, Page

pytestmark = pytest.mark.package


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    context = browser.new_context(viewport={"width": 1366, "height": 768})
    yield context.new_page()
    context.close()


PDF_LINK = re.compile(r'href="([^"]*\.pdf)"')


@pytest.fixture(scope="module")
def unzipped(pdf_site: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("offline")
    zpath = out / "walkthrough.zip"
    package.write_zip(zpath, package.offline_files(pdf_site))
    root = out / "unzipped"
    with zipfile.ZipFile(zpath) as z:
        assert not [n for n in z.namelist() if n.lower().endswith(".pdf")]
        z.extractall(root)
    return root


def test_zip_root_has_exactly_the_entry_points(unzipped: Path) -> None:
    assert {p.name for p in unzipped.iterdir()} == {
        "index.html",
        "README.txt",
        "CREDITS.md",
    }
    assert not list(unzipped.rglob("*.pdf"))
    assert [p for p in unzipped.rglob("*") if p.is_dir()] == []
    html = (unzipped / "index.html").read_text(encoding="utf-8")
    assert not re.findall(r'(?:src|href)="(?:guide|static|assets)/', html)
    assert '<link rel="stylesheet"' not in html
    readme = (unzipped / "README.txt").read_text(encoding="utf-8")
    assert "index.html" in readme
    assert "https://patchezz.github.io/town-of-magic-patchez/" in readme
    assert common.asset_url("walkthrough", common.pdf_name()) in readme


def test_every_pdf_link_is_the_release_download(unzipped: Path) -> None:
    html = (unzipped / "index.html").read_text(encoding="utf-8")
    want = common.asset_url("walkthrough", common.pdf_name())
    links = [u for u in PDF_LINK.findall(html) if common.pdf_name() in u]
    assert len(links) >= 2
    assert set(links) == {want}
    assert common.zip_name("mclg") in html
    assert common.zip_name("walkthrough") in html


def test_offline_page_works_from_file_url(unzipped: Path, page: Page) -> None:
    page_url = (unzipped / "index.html").as_uri()
    requests: list[str] = []
    page.on("request", lambda r: requests.append(r.url))
    failed: list[str] = []
    page.on("requestfailed", lambda r: failed.append(r.url))
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(page_url, wait_until="load")
    # make every lazy picture load, then wait for all of them
    page.evaluate("[...document.images].forEach(i => { i.loading = 'eager'; })")
    page.wait_for_function(
        "[...document.images].every(i => i.complete && i.naturalWidth > 0)",
        timeout=30000,
    )
    assert page.evaluate("document.images.length") > 300
    # nothing but the page itself and data: URIs was requested
    assert [u for u in requests if u != page_url and not u.startswith("data:")] == []
    assert failed == []
    # the bundled font is the one in use
    assert page.evaluate("document.fonts.check('16px Carlito')")
    assert page.evaluate(
        "[...document.fonts].some(f => f.family.includes('Carlito')"
        " && f.status === 'loaded')"
    )
    page.fill("#q", "elven")
    page.wait_for_selector("#qr a")
    assert page.locator("#qr a").count() > 0
    page.keyboard.press("Escape")
    page.select_option("#vsel", "0.76.006")
    assert page.locator(".chg-add").count() > 0
    assert (
        page.locator("header.top")
        .inner_text()
        .count(common.version_string("walkthrough"))
    )
    assert errors == []
