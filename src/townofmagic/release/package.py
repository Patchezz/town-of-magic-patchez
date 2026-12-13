"""Build the release files of a component into dist/, deterministically.

    uv run tom-package mclg
    uv run tom-package walkthrough [--no-pdf]
    uv run tom-package mclg --notes        # print the release notes

mclg:        dist/TownOfMagic-MCLG-<version>.zip
walkthrough: dist/TownOfMagic-Walkthrough-<version>.zip (site) and, next to it,
             dist/TownOfMagic-Walkthrough-<version>.pdf (its own release asset)

Zips are byte-identical for identical input: sorted entries, fixed 1980-01-01
timestamps, no absolute paths.
"""

import argparse
import sys
import tempfile
import zipfile
from pathlib import Path

from townofmagic.paths import ROOT
from townofmagic.release import common
from townofmagic.site.build_site import build_all

STAMP = (1980, 1, 1, 0, 0, 0)


def write_zip(out: Path, files: dict[str, Path]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arc in sorted(files):
            info = zipfile.ZipInfo(arc, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3
            z.writestr(info, files[arc].read_bytes())


def tree(base: Path, prefix: str = "") -> dict[str, Path]:
    return {
        prefix + p.relative_to(base).as_posix(): p
        for p in sorted(base.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def notes(component: str) -> str:
    comp = common.project()["components"][component]
    lines = "\n".join(f"- {c}" for c in common.CREDITS)
    return (
        f"{comp['title']} {common.version_string(component)}\n\n"
        f"{comp.get('description', '')}\n\n## Credits\n\n{lines}\n"
    )


def package(component: str, *, with_pdf: bool = True) -> list[Path]:
    comp = common.project()["components"][component]
    version = common.version_string(component)
    out = ROOT / "dist" / f"TownOfMagic-{comp['package_name']}-{version}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)  # CI checkouts have no dist/
    files: dict[str, Path] = {"CREDITS.md": ROOT / "CREDITS.md"}
    made = [out]
    if component == "mclg":
        files |= tree(ROOT / "mods" / "mclg" / "game", "game/")
        files["README.md"] = ROOT / "mods" / "mclg" / "README.md"
        write_zip(out, files)
    elif component == "walkthrough":
        files["README.md"] = ROOT / "README.md"
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "public"
            if build_all(site, with_pdf=with_pdf) != 0:
                sys.exit("site build failed")
            if with_pdf:
                pdf = out.with_suffix(".pdf")
                pdf.write_bytes((site / common.pdf_name()).read_bytes())
                made.append(pdf)
            files |= tree(site, "site/")
            write_zip(out, files)
    else:
        sys.exit(f"no packaging rule for {component}")
    return made


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("component", choices=common.component_ids())
    ap.add_argument("--no-pdf", action="store_true")
    ap.add_argument("--notes", action="store_true")
    ap.add_argument("--expect-tag", help="fail unless this is the component's tag")
    a = ap.parse_args(argv)
    if a.expect_tag is not None:
        want = common.tag_name(a.component)
        if a.expect_tag != want:
            print(f"tag {a.expect_tag} does not match the version file ({want})")
            return 1
        print(f"tag {a.expect_tag} matches the version file")
        return 0
    if a.notes:
        print(notes(a.component))
        return 0
    for p in package(a.component, with_pdf=not a.no_pdf):
        print(p.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
