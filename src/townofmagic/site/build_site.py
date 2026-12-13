"""Build the whole site into public/: the guide, the downloads page and the PDF edition.

uv run tom-build              # build everything into public/
uv run tom-build --check      # validate content and links only
uv run tom-build --no-pdf     # skip the PDF (needs no browser); no PDF links either
"""

import argparse
import sys
import tempfile
from pathlib import Path

from townofmagic.paths import GUIDE, ROOT
from townofmagic.release import common
from townofmagic.site.downloads import downloads_context
from townofmagic.walkthrough import pdf
from townofmagic.walkthrough.build import build


def build_all(
    out: Path, *, check: bool = False, with_pdf: bool = True, small_pdf: bool = False
) -> int:
    """Build the site into `out`; the PDF too unless `with_pdf` is false."""
    extra = downloads_context(with_pdf=with_pdf and not check)
    if check:
        return build(GUIDE, None, check_only=True, extra=extra)
    with tempfile.TemporaryDirectory() as tmp:
        print_dir = Path(tmp) / "print" if with_pdf else None
        if build(GUIDE, out, extra=extra, print_dir=print_dir) != 0:
            return 1
        if print_dir is not None:
            target = out / common.pdf_name()
            pdf.render(
                print_dir,
                target,
                common.read_version("walkthrough")["game_version"],
                small=small_pdf,
            )
            print(pdf.verify(target))
            print("wrote", target.name)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="validate only, write nothing")
    ap.add_argument(
        "--no-pdf", action="store_true", help="do not build the PDF edition"
    )
    ap.add_argument(
        "--small-pdf",
        action="store_true",
        help="smallest PDF: merges duplicate pictures, ~35 s slower (releases)",
    )
    ap.add_argument("--out", type=Path, default=ROOT / "public")
    a = ap.parse_args(argv)
    return build_all(a.out, check=a.check, with_pdf=not a.no_pdf, small_pdf=a.small_pdf)


if __name__ == "__main__":
    sys.exit(main())
