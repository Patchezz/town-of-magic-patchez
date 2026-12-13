"""Release text from `walkthrough/changelog.yaml`: GitHub notes and the f95 post.

    uv run tom-notes                 # Markdown for the GitHub release (current version)
    uv run tom-notes --bbcode        # BBCode post for the f95 thread
    uv run tom-notes --check         # the changelog's top entry matches the version

The changelog is written for players. Credits come from `common.CREDITS`.
"""

import argparse
import sys
from dataclasses import dataclass

from townofmagic.paths import GUIDE
from townofmagic.release import common
from townofmagic.walkthrough import yamlio

CHANGELOG = GUIDE / "changelog.yaml"


@dataclass
class Entry:
    version: str
    date: str
    summary: str
    changes: list[str]


def load() -> list[Entry]:
    rows = yamlio.load_file(CHANGELOG) or []
    return [
        Entry(
            str(r["version"]),
            str(r["date"]),
            str(r.get("summary", "")),
            [str(c) for c in r.get("changes", [])],
        )
        for r in rows
    ]


def current(version: str | None = None) -> Entry:
    """The entry for `version` (default: the walkthrough's current one)."""
    want = version or common.version_string("walkthrough")
    for e in load():
        if e.version == want:
            return e
    raise SystemExit(f"{CHANGELOG.name} has no entry for {want}")


def markdown(entry: Entry) -> str:
    changes = "\n".join(f"- {c}" for c in entry.changes)
    credits_md = "\n".join(f"- {c}" for c in common.CREDITS)
    return (
        f"## What's new in {entry.version}\n\n{entry.summary}\n\n{changes}\n\n"
        f"## Credits\n\n{credits_md}\n"
    )


def bbcode(entry: Entry) -> str:
    url = common.SITE_URL
    release = common.release_url("walkthrough")
    changes = "\n".join(f"[*]{c}" for c in entry.changes)
    credits_bb = "\n".join(f"[*]{c}" for c in common.CREDITS)
    return (
        "[CENTER][SIZE=6][B]Town of Magic: walkthrough "
        f"{entry.version}[/B][/SIZE][/CENTER]\n\n"
        f"[B]What's new[/B]\n{entry.summary}\n[LIST]\n{changes}\n[/LIST]\n\n"
        f"[B]Get it[/B]\n[LIST]\n"
        f"[*]Read online (always the latest): [URL]{url}[/URL]\n"
        f"[*]PDF (A4) and offline copy: [URL={release}]this release[/URL]\n[/LIST]\n\n"
        f"[B]Credits[/B]\n[LIST]\n{credits_bb}\n[/LIST]\n"
    )


def check() -> list[str]:
    """Problems: the top entry is not the current version (or the next revision)."""
    entries = load()
    if not entries:
        return ["changelog.yaml is empty"]
    v = common.read_version("walkthrough")
    now = common.version_string("walkthrough")
    pending = f"{v['game_version']}-r{v['revision'] + 1}"
    if entries[0].version not in (now, pending):
        return [f"top changelog entry is {entries[0].version}, expected {now}"]
    dup = {
        e.version for e in entries if [x.version for x in entries].count(e.version) > 1
    }
    return [f"duplicate changelog entry {d}" for d in sorted(dup)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bbcode", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--version", help="entry to render (default: current)")
    a = ap.parse_args(argv)
    if a.check:
        problems = check()
        print("\n".join(problems) or "changelog OK")
        return 1 if problems else 0
    entry = current(a.version)
    print(bbcode(entry) if a.bbcode else markdown(entry))
    return 0


if __name__ == "__main__":
    sys.exit(main())
