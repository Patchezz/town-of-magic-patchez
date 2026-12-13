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
        "guide",
    }
    assert not list(unzipped.rglob("*.pdf"))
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
    failed: list[str] = []
    page.on("requestfailed", lambda r: failed.append(r.url))
    page.on(
        "response",
        lambda r: failed.append(r.url) if r.status >= 400 else None,
    )
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((unzipped / "index.html").as_uri(), wait_until="load")
    # walk down the page so the lazy pictures load
    height = page.evaluate("document.documentElement.scrollHeight")
    for y in range(0, int(height), 4000):
        page.evaluate(f"window.scrollTo(0, {y})")
        page.wait_for_timeout(60)
    page.wait_for_load_state("networkidle")
    broken = page.evaluate(
        "[...document.images].filter(i => i.complete && !i.naturalWidth)"
        ".map(i => i.getAttribute('src'))"
    )
    assert broken == []
    assert page.evaluate("[...document.images].some(i => i.naturalWidth > 0)")
    # the stylesheet and the bundled font were applied
    assert page.evaluate("document.fonts.check('16px Carlito')")
    page.fill("#q", "elven")
    page.wait_for_selector("#qr a")
    assert page.locator("#qr a").count() > 0
    page.keyboard.press("Escape")
    page.select_option("#vsel", "0.76.006")
    assert page.locator(".chg-add").count() > 0
    assert failed == []
    assert errors == []
