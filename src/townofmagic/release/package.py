"""Build the release files of a component into dist/, deterministically.

    uv run tom-package mclg
    uv run tom-package walkthrough [--no-pdf]
    uv run tom-package mclg --notes        # print the release notes

mclg:        dist/TownOfMagic-MCLG-<version>.zip
walkthrough: dist/TownOfMagic-Walkthrough-<version>.zip (the offline copy: index.html,
             README.txt, CREDITS.md, guide/) and, next to it,
             dist/TownOfMagic-Walkthrough-<version>.pdf (its own release asset; the
             zip has no PDF, its PDF links point at the release download)

Zips are byte-identical for identical input: sorted entries, fixed 1980-01-01
timestamps, no absolute paths.
"""

import argparse
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from townofmagic.paths import ROOT
from townofmagic.release import common
from townofmagic.site.build_site import build_all

STAMP = (1980, 1, 1, 0, 0, 0)


def write_zip(out: Path, files: dict[str, Path | bytes]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arc in sorted(files):
            info = zipfile.ZipInfo(arc, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3
            src = files[arc]
            z.writestr(info, src if isinstance(src, bytes) else src.read_bytes())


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


README = """Town of Magic walkthrough {version} (offline copy)

This is an illustrated guide to the game Town of Magic, checked against game
version {game_version}.

  HOW TO USE: open index.html in any web browser. It works offline.

  Online (always the latest guide): {online}
  PDF edition (A4, clickable links): {pdf_url}
  Mods and other downloads: {releases}

Credits: guide by shadow (original PDF, up to 0.67), MCLG mod by Fantasmic,
game by Deimus. Updated and rebuilt by Patchez. See CREDITS.md.
"""
REF = re.compile(r'(\b(?:href|src))="((?:static|assets)/[^"]*)"')
ASSET = re.compile(r'(?:href|src)="(assets/[^"?#]*)')


def offline_index(html: str, pdf_url: str) -> str:
    """The guide page for the zip: assets live in guide/, the PDF is a release asset."""
    html = REF.sub(r'\1="guide/\2"', html)
    return html.replace(f'href="{common.pdf_name()}"', f'href="{pdf_url}"')


def offline_files(site: Path) -> dict[str, Path | bytes]:
    """Files of the walkthrough zip from a built site (no PDF, no redirect pages)."""
    pdf_url = common.asset_url("walkthrough", common.pdf_name())
    html = (site / "index.html").read_text(encoding="utf-8")
    used = set(ASSET.findall(html))
    files: dict[str, Path | bytes] = {
        "index.html": offline_index(html, pdf_url).encode("utf-8"),
        "CREDITS.md": ROOT / "CREDITS.md",
        "README.txt": README.format(
            version=common.version_string("walkthrough"),
            game_version=common.read_version("walkthrough")["game_version"],
            online=common.SITE_URL,
            pdf_url=pdf_url,
            releases=common.project()["project"]["release_base_url"].rsplit("/tag", 1)[
                0
            ],
        ).encode("utf-8"),
    }
    files |= {
        arc: path
        for arc, path in tree(site / "static", "guide/static/").items()
        if not arc.endswith("search_index.json")
    }
    files |= {
        arc: path
        for arc, path in tree(site / "assets", "guide/assets/").items()
        if arc.removeprefix("guide/") in used
    }
    return files


def package(component: str, *, with_pdf: bool = True) -> list[Path]:
    comp = common.project()["components"][component]
    version = common.version_string(component)
    out = ROOT / "dist" / f"TownOfMagic-{comp['package_name']}-{version}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)  # CI checkouts have no dist/
    files: dict[str, Path | bytes] = {"CREDITS.md": ROOT / "CREDITS.md"}
    made = [out]
    if component == "mclg":
        files |= tree(ROOT / "mods" / "mclg" / "game", "game/")
        files["README.md"] = ROOT / "mods" / "mclg" / "README.md"
        write_zip(out, files)
    elif component == "walkthrough":
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "public"
            if build_all(site, with_pdf=with_pdf) != 0:
                sys.exit("site build failed")
            if with_pdf:
                pdf = out.with_suffix(".pdf")
                pdf.write_bytes((site / common.pdf_name()).read_bytes())
                made.append(pdf)
            write_zip(out, offline_files(site))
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
