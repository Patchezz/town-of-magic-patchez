"""Expensive artefacts, built once per test run and shared by every xdist worker.

The static site and the site with its PDF are built into a folder next to the workers'
base temp folders, guarded by a file lock: the first worker that needs one builds it,
the others wait for the lock and then reuse it. Without xdist the same code just
builds once. Each worker also keeps one Chromium for all of its browser tests.
"""

import os
from typing import TYPE_CHECKING, NoReturn
lazy from pathlib import Path

import pytest
from filelock import FileLock

from townofmagic.paths import GUIDE
from townofmagic.release import common
from townofmagic.site.build_site import build_all
from townofmagic.walkthrough.book import Book

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    import pymupdf
    from playwright.sync_api import Browser

# pymupdf and playwright are imported inside the fixtures on purpose: pytest reads every
# attribute of a conftest, which would load both (slow) in every worker at start-up.

NO_CHROMIUM = "Chromium not available: uv run playwright install chromium"


def chromium_missing(error: Exception) -> NoReturn:
    """Skip, or fail when the pre-push hook requires Chromium (PDF_REQUIRE=1)."""
    msg = f"{NO_CHROMIUM} ({error})"
    if os.environ.get("PDF_REQUIRE") == "1":
        pytest.fail(msg, pytrace=False)
    pytest.skip(msg)


def shared_root(factory: pytest.TempPathFactory, worker_id: str) -> Path:
    """A folder every worker of this run sees (the base temp of the run itself)."""
    base = factory.getbasetemp()
    return base if worker_id == "master" else base.parent


def build_once(root: Path, name: str, build: Callable[[Path], None]) -> Path:
    """Build `name` into `root` once for the whole run; later callers reuse it."""
    out, state = root / name, root / f"{name}.state"
    with FileLock(root / f"{name}.lock"):
        if not state.exists():
            try:
                build(out)
            except pytest.skip.Exception as e:
                state.write_text(f"skip:{e}", encoding="utf-8")
                raise
            except BaseException as e:
                state.write_text(f"fail:{e!r}", encoding="utf-8")
                raise
            state.write_text("ok", encoding="utf-8")
    kind, _, msg = state.read_text(encoding="utf-8").partition(":")
    if kind == "skip":
        pytest.skip(msg)
    if kind == "fail":
        pytest.fail(f"the shared build failed in another worker: {msg}", pytrace=False)
    return out


@pytest.fixture(scope="session")
def shared(tmp_path_factory: pytest.TempPathFactory, worker_id: str) -> Path:
    return shared_root(tmp_path_factory, worker_id)


@pytest.fixture(scope="session")
def site(shared: Path) -> Path:
    """The site without its PDF edition."""

    def build(out: Path) -> None:
        assert build_all(out, with_pdf=False) == 0

    return build_once(shared, "site", build)


@pytest.fixture(scope="session")
def pdf_site(shared: Path) -> Path:
    """The site built with its PDF edition (the default of tom-build)."""

    def build(out: Path) -> None:
        from playwright.sync_api import sync_playwright  # noqa: PLC0415 - see below

        try:
            with sync_playwright() as p:
                p.chromium.launch().close()
        except Exception as e:
            chromium_missing(e)
        assert build_all(out) == 0

    return build_once(shared, "site-pdf", build)


@pytest.fixture(scope="session")
def pdf_file(pdf_site: Path) -> Path:
    return pdf_site / common.pdf_name()


@pytest.fixture(scope="session")
def pdf_doc(pdf_file: Path) -> Iterator[pymupdf.Document]:
    import pymupdf  # noqa: PLC0415 - see below

    doc = pymupdf.open(pdf_file)
    yield doc
    doc.close()


@pytest.fixture(scope="session")
def book() -> Book:
    """The guide's data, loaded once per worker. Read only: copy before changing."""
    return Book(GUIDE)


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    """One Chromium per worker; every test opens its own context."""
    from playwright.sync_api import sync_playwright  # noqa: PLC0415 - see below

    with sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            chromium_missing(e)
        yield b
        b.close()
