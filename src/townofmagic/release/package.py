"""Build the release files of a component into dist/, deterministically.

    uv run tom-package mclg
    uv run tom-package walkthrough [--no-pdf]
    uv run tom-package mclg --notes        # print the release notes

mclg:        dist/TownOfMagic-MCLG-<version>.zip
walkthrough: dist/TownOfMagic-Walkthrough-<version>.zip (the offline copy: three files,
             index.html with everything inside, README.txt, CREDITS.md) and, next to it,
             dist/TownOfMagic-Walkthrough-<version>.pdf (its own release asset; the
             zip has no PDF, its PDF links point at the release download)

Zips are byte-identical for identical input: sorted entries, fixed 1980-01-01
timestamps, no absolute paths.
"""

import argparse
import base64
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from townofmagic.paths import ROOT
from townofmagic.release import common
from townofmagic.release import notes as notes_mod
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
    head = f"{comp['title']} {common.version_string(component)}\n\n"
    if component == "walkthrough":  # reader-facing changes come from the changelog
        return (
            head
            + comp.get("description", "")
            + "\n\n"
            + notes_mod.markdown(notes_mod.current())
        )
    return f"{head}{comp.get('description', '')}\n\n## Credits\n\n{lines}\n"


README = """Town of Magic walkthrough {version} (offline copy)

This is an illustrated guide to the game Town of Magic, checked against game
version {game_version}.

  HOW TO USE: open index.html in any web browser. It works offline.
  It is a single self-contained file: nothing else is needed.

  Online (always the latest guide): {online}
  PDF edition (A4, clickable links): {pdf_url}
  Mods and other downloads: {releases}

Credits: guide by shadow (original PDF, up to 0.67), MCLG mod by Fantasmic,
game by Deimus. Updated and rebuilt by Patchez. See CREDITS.md.
"""
MIME = {
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
}
CSS_LINK = re.compile(r'<link rel="stylesheet" href="(static/[^"]+?)(?:\?[^"]*)?">')
JS_TAG = re.compile(r'<script src="(static/[^"]+?)(?:\?[^"]*)?"></script>')
URL_REF = re.compile(r'url\("(fonts/[^"]+)"\)')
ASSET_REF = re.compile(r'\b(src|href)="(assets/[^"?#]+)"')


def data_uri(path: Path) -> str:
    mime = MIME.get(path.suffix.lower(), "application/octet-stream")
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def offline_index(html: str, site: Path, pdf_url: str) -> str:
    """The guide as ONE file: styles, scripts, fonts and pictures are inline.

    (One file extracts and opens fast; 500+ small files do not on Windows.) The PDF
    is a release asset, so its links point at the release download.
    """

    def css(m: re.Match[str]) -> str:
        text = (site / m[1]).read_text(encoding="utf-8")
        text = URL_REF.sub(lambda f: f'url("{data_uri(site / "static" / f[1])}")', text)
        return f"<style>{text}</style>"

    def script(m: re.Match[str]) -> str:
        text = (site / m[1]).read_text(encoding="utf-8")
        return f"<script>{text.replace('</script', '<\\/script')}</script>"

    html = CSS_LINK.sub(css, html)
    html = JS_TAG.sub(script, html)
    html = ASSET_REF.sub(lambda m: f'{m[1]}="{data_uri(site / m[2])}"', html)
    return html.replace(f'href="{common.pdf_name()}"', f'href="{pdf_url}"')


def offline_files(site: Path) -> dict[str, Path | bytes]:
    """The three files of the walkthrough zip, from a built site (no PDF)."""
    pdf_url = common.asset_url("walkthrough", common.pdf_name())
    html = (site / "index.html").read_text(encoding="utf-8")
    return {
        "index.html": offline_index(html, site, pdf_url).encode("utf-8"),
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


def mclg_files() -> dict[str, Path | bytes]:
    """What the MCLG zip holds: the patch folder, its README and the credits."""
    files: dict[str, Path | bytes] = {"CREDITS.md": ROOT / "CREDITS.md"}
    files |= tree(ROOT / "mods" / "mclg" / "game", "game/")
    files["README.md"] = ROOT / "mods" / "mclg" / "README.md"
    return files


def package(component: str, *, with_pdf: bool = True) -> list[Path]:
    comp = common.project()["components"][component]
    version = common.version_string(component)
    out = ROOT / "dist" / f"TownOfMagic-{comp['package_name']}-{version}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)  # CI checkouts have no dist/
    made = [out]
    if component == "mclg":
        write_zip(out, mclg_files())
    elif component == "walkthrough":
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "public"
            # a release download: the smallest PDF (f95's 10 MB limit), however slow
            if build_all(site, with_pdf=with_pdf, small_pdf=True) != 0:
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
