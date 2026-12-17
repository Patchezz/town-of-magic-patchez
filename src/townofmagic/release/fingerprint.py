"""Would a release ship exactly what the previous one shipped?

A component (the walkthrough, the MCLG mod) gets a *fingerprint*: a SHA-256 over
everything its release holds, with the revision numbers (`0.77.5-r7`) blanked out.
`tom-release` stores it in the annotated tag; before releasing again it compares: if
nothing but the revision would change there is no new release (a revision that changes
nothing only makes people download the same files again).

    mclg:        the zip's files (the patch folder, README.md, CREDITS.md)
    walkthrough: the zip's files (the single-file offline guide, README.txt,
                 CREDITS.md), the print page the PDF is rendered from, and the PDF
                 renderer's source (the PDF itself is not byte-stable: it embeds a date)

For a tag made before fingerprints existed the MCLG one is recomputed from the tag's own
commit; a walkthrough one is unknown, so the first release after this change always
goes out.
"""

import hashlib
import re
import subprocess
import tempfile
from pathlib import Path

from townofmagic.paths import GUIDE, ROOT
lazy from townofmagic.release import package
lazy from townofmagic.site.downloads import downloads_context
lazy from townofmagic.walkthrough.build import build

PAYLOAD_LINE = "payload-sha256: "
# "0.77.5-r7", also inside URLs ("v0.77.5-r7") and file names
VERSION_RX = re.compile(r"\d+(?:\.\d+)+-r\d+")
TEXT_SUFFIXES = (".html", ".md", ".txt", ".rpy", ".css", ".js", ".json", ".toml", ".py")


def normalize(name: str, data: bytes) -> bytes:
    """`data` as it counts for the comparison: text with LF line ends, no revisions."""
    if name.lower().endswith(TEXT_SUFFIXES):
        text = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
        return VERSION_RX.sub("@VERSION@", text).encode("utf-8")
    return data


def fingerprint(files: dict[str, bytes]) -> str:
    """SHA-256 over the file names and normalised contents (order-independent)."""
    h = hashlib.sha256()
    for name in sorted(files):
        body = normalize(name, files[name])
        h.update(len(name.encode()).to_bytes(4, "big") + name.encode())
        h.update(len(body).to_bytes(8, "big") + body)
    return h.hexdigest()


def read_all(files: dict[str, Path | bytes]) -> dict[str, bytes]:
    return {n: v if isinstance(v, bytes) else v.read_bytes() for n, v in files.items()}


def git(*args: str, cwd: Path = ROOT) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        check=False,
    )
    return (
        done.stdout.decode("utf-8", errors="replace").strip()
        if not done.returncode
        else ""
    )


# --- what a release holds -------------------------------------------------------


def files_now(component: str) -> dict[str, bytes]:
    """The component's release files from the working tree (the guide is built)."""
    if component == "mclg":
        return read_all(package.mclg_files())
    if component != "walkthrough":
        raise ValueError(f"no fingerprint rule for {component}")
    with tempfile.TemporaryDirectory() as tmp:
        site, print_dir = Path(tmp) / "public", Path(tmp) / "print"
        # the call the release build makes (with the PDF links), minus the PDF itself
        if build(
            GUIDE, site, extra=downloads_context(with_pdf=True), print_dir=print_dir
        ):
            raise RuntimeError("site build failed")
        files = read_all(package.offline_files(site))
        for page in sorted(print_dir.glob("*.html")):
            files[f"print/{page.name}"] = page.read_bytes()
    renderer = ROOT / "src" / "townofmagic" / "walkthrough" / "pdf.py"
    files["pdf-renderer/pdf.py"] = renderer.read_bytes()
    return files


def files_at(component: str, rev: str, *, cwd: Path = ROOT) -> dict[str, bytes] | None:
    """The same files as they were at `rev` (a tag), or None if they cannot be rebuilt
    without building the old guide (the walkthrough)."""
    if component != "mclg":
        return None
    prefix = "mods/mclg/game/"
    names = git("ls-tree", "-r", "--name-only", rev, "--", prefix, cwd=cwd).splitlines()
    out: dict[str, bytes] = {}
    for rel, arc in [(n, "game/" + n[len(prefix) :]) for n in names] + [
        ("CREDITS.md", "CREDITS.md"),
        ("mods/mclg/README.md", "README.md"),
    ]:
        done = subprocess.run(
            ["git", "show", f"{rev}:{rel}"],
            cwd=cwd,
            capture_output=True,
            check=False,
        )
        if done.returncode:
            return None
        out[arc] = done.stdout
    return out


def current(component: str) -> str:
    return fingerprint(files_now(component))


def previous(component: str, *, cwd: Path = ROOT) -> tuple[str, str | None] | None:
    """(tag, fingerprint or None if unknown) of the component's latest release, or None
    if it was never released."""
    tags = git("tag", "--list", f"{component}/v*", "--sort=-version:refname", cwd=cwd)
    if not tags:
        return None
    tag = tags.splitlines()[0]
    message = git("tag", "--list", tag, "--format=%(contents)", cwd=cwd)
    for line in message.splitlines():
        if line.startswith(PAYLOAD_LINE):
            return tag, line[len(PAYLOAD_LINE) :].strip()
    old = files_at(component, tag, cwd=cwd)
    return tag, fingerprint(old) if old is not None else None


def tag_message(title: str, version: str, fp: str | None) -> str:
    head = f"{title} {version}"
    return f"{head}\n\n{PAYLOAD_LINE}{fp}\n" if fp else head
