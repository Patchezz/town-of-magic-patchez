"""Local test: the guide builds into an A4 PDF whose links and bookmarks work.

The PDF is built once per run (see conftest.py). All tests of this file run in one
xdist group: they only read the finished PDF, so one worker does them in turn.
"""

from typing import TYPE_CHECKING
lazy from pathlib import Path

import pytest

from townofmagic.release import common
from townofmagic.walkthrough import pdf as make_pdf

if TYPE_CHECKING:
    import pymupdf

pytestmark = [pytest.mark.pdf, pytest.mark.xdist_group("pdf")]


def test_pdf_is_valid(pdf_file: Path) -> None:
    stats = make_pdf.verify(pdf_file)  # A4, links resolve, bookmarks, clean metadata
    assert stats["internal_links"] > 1000
    assert stats["bookmarks"] > 100


def test_pdf_title_and_no_author(pdf_doc: pymupdf.Document) -> None:
    md = pdf_doc.metadata or {}
    assert md["title"].endswith("by Patchez")
    assert not md["author"]


def test_site_links_the_pdf_it_built(pdf_site: Path) -> None:
    name = common.pdf_name()
    assert (pdf_site / name).is_file()
    assert name in (pdf_site / "index.html").read_text(encoding="utf-8")


def test_print_page_is_not_published(pdf_site: Path) -> None:
    assert not (pdf_site / "print.html").exists()
    for page in pdf_site.glob("*.html"):
        assert "print.html" not in page.read_text(encoding="utf-8")


def norm(text: str) -> str:
    """Lower case without any spaces: a name may wrap after a hyphen in the page."""
    return "".join(text.casefold().split())


def index_start(doc: pymupdf.Document) -> int:
    """0-based number of the first page of the A-Z index."""
    page: int = next(p for lvl, t, p in doc.get_toc() if lvl == 1 and t == "Index")
    return page - 1


def test_az_index_is_compact_and_the_appendices_are_gone(
    pdf_doc: pymupdf.Document,
) -> None:
    titles = [t for _, t, _ in pdf_doc.get_toc()]
    assert not [t for t in titles if t.startswith("Appendix")]
    assert "Index" in titles
    assert 1 <= len(pdf_doc) - index_start(pdf_doc) <= 5  # "at most a few pages"


SLACK = 60  # pt: Chrome puts a destination up to this far above the text it names


def test_az_index_links_land_on_their_entry(pdf_doc: pymupdf.Document) -> None:
    """Each index name links to the page and place where its entry starts.

    The name must be printed between the link's destination point and the next
    destination on that page (the next entry), give or take `SLACK`. A link to the
    wrong page, or to an entry that is not the named one, fails. How tall the picture
    above an entry's heading is does not matter (it used to: a fixed window failed as
    soon as a picture was taller than the window).
    """
    import pymupdf  # noqa: PLC0415 - not at module level: see conftest.py

    doc = pdf_doc
    names = doc.resolve_names()
    tops: dict[int, list[float]] = {}  # page -> distance of each destination from top
    for dest in names.values():
        height = doc[dest["page"]].rect.height
        tops.setdefault(dest["page"], []).append(height - dest["to"][1])
    for found in tops.values():
        found.sort()
    blocks: dict[int, list[tuple[float, float, str]]] = {}  # page -> (y0, y1, text)

    def text_of(number: int) -> list[tuple[float, float, str]]:
        if number not in blocks:
            blocks[number] = [
                (b[1], b[3], norm(b[4])) for b in doc[number].get_text("blocks")
            ]
        return blocks[number]

    def page_start(document: pymupdf.Document, number: int) -> str:
        """The first ~120 characters of a page, to see where the link really lands."""
        if number >= len(document):
            return ""
        return " ".join(str(document[number].get_text()).split())[:120]

    wrong: list[str] = []
    checked = 0
    for number in range(index_start(doc), len(doc)):
        page = doc[number]
        words = page.get_text("words")  # (x0, y0, x1, y1, word, ...)
        for lk in page.get_links():
            if lk["kind"] != pymupdf.LINK_NAMED:
                continue
            r = lk["from"]
            label = norm(
                " ".join(
                    w[4]
                    for w in words
                    if r.x0 - 1 <= (w[0] + w[2]) / 2 <= r.x1 + 1
                    and r.y0 <= (w[1] + w[3]) / 2 <= r.y1
                )
            )
            dest = names[lk["nameddest"]]
            top = doc[dest["page"]].rect.height - dest["to"][1]
            end = next((t for t in tops[dest["page"]] if t > top + 1), float("inf"))
            checked += 1
            if not any(
                y1 > top - SLACK and y0 < end + SLACK and label in text
                for y0, y1, text in text_of(dest["page"])
            ):
                wrong.append(
                    f"{label!r} -> page {dest['page'] + 1}: "
                    f"{page_start(doc, dest['page'])!r} / next page: "
                    f"{page_start(doc, dest['page'] + 1)!r}"
                )
    assert checked > 300
    assert not wrong, wrong[:15]


def test_internal_links_stay_on_real_pages(pdf_doc: pymupdf.Document) -> None:
    internal, bad, _ = make_pdf.count_links(pdf_doc)
    assert internal > 4000
    assert bad == 0
