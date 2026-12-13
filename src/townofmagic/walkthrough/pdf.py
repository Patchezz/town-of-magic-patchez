"""Print the one-page edition of the guide (print.html) to an A4 PDF.

    uv run playwright install chromium     # once
    uv run tom-pdf [--out F]

`tom-build` builds the PDF into public/ by default; this command builds only the PDF.
Internal cross-references become PDF links, headings become bookmarks (outline)
and the PDF is tagged. Metadata is reset so it carries no author and no local
paths. Highlights of the "changes since" switch are off in the PDF.
"""

import argparse
import sys
import tempfile
from pathlib import Path
from typing import Any

lazy import pymupdf
lazy from playwright.sync_api import Browser, Playwright, sync_playwright

from townofmagic.paths import GUIDE, ROOT
from townofmagic.release import common
from townofmagic.site.downloads import downloads_context
from townofmagic.walkthrough.build import PRINT_PAGE, build

TITLE = "Town of Magic Guide {version} — by Patchez"
A4 = (595, 842)
NO_CHROMIUM = "No Chromium found. Run: uv run playwright install chromium"
# Drop links that are not inside this page: they would become file:// links.
JS_PREPARE = """async (title) => {
    await Promise.all([...document.fonts].map(f => f.load()));
    await document.fonts.ready;
    document.title = title;
    document.querySelectorAll('a[href]').forEach(a => {
        const h = a.getAttribute('href');
        if (!h.startsWith('#') && !/^https?:/.test(h)) a.removeAttribute('href');
    });
}"""


def build_print_site(print_dir: Path) -> None:
    """Render print.html with its assets into `print_dir` (input for `render`)."""
    if build(GUIDE, None, extra=downloads_context(with_pdf=False), print_dir=print_dir):
        sys.exit("site build failed")


def launch(p: Playwright) -> Browser:
    """Bundled Chromium, else a system Edge or Chrome."""
    for channel in (None, "msedge", "chrome"):
        try:
            return (
                p.chromium.launch(channel=channel) if channel else p.chromium.launch()
            )
        except Exception:  # noqa: S112 - any failure means "try the next one"
            continue
    sys.exit(NO_CHROMIUM)


def render(print_dir: Path, out: Path, version: str, *, small: bool = False) -> None:
    """Print `print_dir/print.html` to an A4 PDF at `out` (`small`: see scrub)."""
    title = TITLE.format(version=version)
    with sync_playwright() as p:
        browser = launch(p)
        page = browser.new_page()
        page.goto((print_dir / PRINT_PAGE).as_uri(), wait_until="load")
        page.evaluate(JS_PREPARE, title)
        page.emulate_media(media="print")
        out.parent.mkdir(parents=True, exist_ok=True)
        page.pdf(
            path=str(out),
            format="A4",
            print_background=True,
            outline=True,
            tagged=True,
            prefer_css_page_size=True,
            margin={"top": "15mm", "bottom": "15mm", "left": "14mm", "right": "14mm"},
        )
        browser.close()
    scrub(out, title, small=small)


BIG_IMAGE = 40 * 1024  # bytes of the stored stream; smaller pictures stay lossless
JPEG_QUALITY = 80


def shrink_images(doc: pymupdf.Document) -> int:
    """Re-encode big opaque pictures as JPEG; icons and transparent ones stay lossless.

    Keeps the PDF under the 10 MB attachment limit of the forum. Returns how many.
    """
    done: set[int] = set()
    count = 0
    d: Any = doc  # pymupdf's own typing lacks these calls
    for page in d:
        for xref, smask, *_ in page.get_images(full=True):
            if xref in done or smask:
                continue
            done.add(xref)
            old = len(d.xref_stream_raw(xref))
            if old <= BIG_IMAGE:
                continue
            pix: Any = pymupdf.Pixmap(doc, xref)
            if pix.alpha:
                continue
            if pix.colorspace is None or pix.colorspace.n not in (1, 3):
                pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
            jpeg = pix.tobytes("jpeg", jpg_quality=JPEG_QUALITY)
            if len(jpeg) < old:
                page.replace_image(xref, stream=jpeg)
                count += 1
    return count


def scrub(pdf: Path, title: str, *, small: bool = False) -> None:
    """Reset metadata (no author, no creator), shrink big pictures, keep bookmarks and
    links. `small` also merges the duplicate pictures Chromium embeds once per page
    (garbage=4): about 1 MB smaller but ~35 s instead of ~0.5 s, so only the release
    build uses it (`tom-build --small-pdf` in publish.yml)."""
    doc = pymupdf.open(pdf)
    doc.set_metadata(
        {
            "title": title,
            "author": "",
            "subject": "",
            "keywords": "",
            "creator": "",
            "producer": "",
            "creationDate": "",
            "modDate": "",
        }
    )
    shrink_images(doc)
    tmp = pdf.with_suffix(".tmp")
    # object streams: ~7000 links and ~900 bookmarks are otherwise ~48000 plain objects
    doc.save(tmp, garbage=4 if small else 1, deflate=True, use_objstms=1)
    doc.close()
    tmp.replace(pdf)


def count_links(doc: pymupdf.Document) -> tuple[int, int, int]:
    """(internal, broken internal, external) link counts; asserts no file: links."""
    n = len(doc)
    names = doc.resolve_names()
    internal = bad = external = 0
    for page in doc:
        for lk in page.get_links():
            kind = lk["kind"]
            if kind == pymupdf.LINK_GOTO:
                internal += 1
                bad += not 0 <= lk["page"] < n
            elif kind == pymupdf.LINK_NAMED:
                internal += 1
                dest = names.get(lk["nameddest"])
                bad += not dest or not 0 <= dest["page"] < n
            elif kind == pymupdf.LINK_URI:
                external += 1
                assert not lk["uri"].lower().startswith("file:"), "file: link in PDF"
    return internal, bad, external


def verify(pdf: Path) -> dict[str, int]:
    """Assert A4, working internal links, bookmarks, clean metadata."""
    doc = pymupdf.open(pdf)
    n = len(doc)
    assert n > 10, f"too few pages: {n}"
    for page in doc:
        w, h = page.rect.width, page.rect.height
        assert abs(w - A4[0]) < 2, f"page {page.number} is {w}x{h}, not A4"
        assert abs(h - A4[1]) < 2, f"page {page.number} is {w}x{h}, not A4"
    internal, bad, external = count_links(doc)
    assert internal > 100, f"only {internal} internal links"
    assert bad == 0, f"{bad} internal links do not resolve to a page"
    assert external > 0, "no web links (URI) in the PDF"
    toc = doc.get_toc()
    assert len(toc) >= 8, "no bookmarks (outline)"
    meta = doc.metadata or {}
    assert not meta.get("author"), "PDF has an author"
    assert "Patchez" in (meta.get("title") or "")
    raw = pdf.read_bytes()
    for needle in (b"Users\\", b"Users/", b"file:///", b"C:\\"):
        assert needle not in raw, f"{needle!r} found in PDF"
    return {
        "pages": n,
        "internal_links": internal,
        "external_links": external,
        "bookmarks": len(toc),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--out", type=Path, default=ROOT / "dist" / "Town_of_Magic_guide.pdf"
    )
    ap.add_argument("--no-verify", action="store_true")
    a = ap.parse_args(argv)
    version = common.read_version("walkthrough")["game_version"]
    out = a.out.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        print_dir = Path(tmp) / "print"
        build_print_site(print_dir)
        render(print_dir, out, version)
    if not a.no_verify:
        print(verify(out))
    print("wrote", out.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
