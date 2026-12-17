"""One command for a new game version: update, diff, gaps, MCLG check, report.

    uv run tom-newversion --game "D:/Games/ToM/game" --unrpyc path/to/unrpyc

Runs `tom-update` (unpack, decompile, extract, data snapshot), then writes
`work/newversion-<version>.md` with what you still have to do:

* a health check of the new scripts (hidden or machine-built code, vanished labels,
  loose files: the developer has broken and obscured things before; see gamecheck.py);
* every row the new version added, changed or removed (against the previous snapshot);
* new enemies, locations and shops that no guide page mentions yet;
* the build check (links to things the new version renamed or removed);
* new achievements, added to config/availability.yaml with `tom-trace`'s verdict;
* the MCLG targets re-read from the new scripts (`MISSING` = the patch must change).

Nothing is committed or released. Review the report, edit the guide, run `tom-verify`.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from townofmagic.paths import GENERATED, GUIDE, ROOT, VERSIONS
from townofmagic.walkthrough import changes, gamecheck, trace, update, yamlio
from townofmagic.walkthrough.models import SNAPSHOT_FIELDS, Obj

NEEDS_TEXT = ("enemies", "locations", "shops")
"""Tables whose new rows need a guide page (items and achievements are automatic)."""
MCLG_FIXTURES = ROOT / "mods" / "mclg" / "tests" / "fixtures"


def game_version() -> str:
    meta = yamlio.load_file(GENERATED / "_meta.yaml")
    return str(meta["game_version"]) if meta else "unknown"


def load_tables() -> dict[str, Obj]:
    return {t: yamlio.load_file(GENERATED / f"{t}.yaml") or {} for t in SNAPSHOT_FIELDS}


def mentioned(ident: str, name: object, corpus: str) -> bool:
    """The guide names the id, or the game's name for it (any case)."""
    return ident in corpus or (bool(name) and str(name).lower() in corpus.lower())


def uncovered(
    tables: dict[str, Obj], res: changes.VersionChanges
) -> dict[str, list[str]]:
    """New rows (by table) whose id appears nowhere in the guide's content files."""
    corpus = "\n".join(
        f.read_text(encoding="utf8") + f.stem
        for f in (GUIDE / "content").rglob("*.yaml")
    )
    out: dict[str, list[str]] = {}
    for table in NEEDS_TEXT:
        rows = [
            f"{rid}: {tables[table].get(rid, {}).get('name', rid)}"
            for rid in res.added.get(table, [])
            if not mentioned(rid, tables[table].get(rid, {}).get("name"), corpus)
        ]
        if rows:
            out[table] = rows
    return out


def diff_lines(tables: dict[str, Obj], res: changes.VersionChanges) -> list[str]:
    out: list[str] = []
    for table in SNAPSHOT_FIELDS:
        added = res.added.get(table, [])
        chg = res.changed.get(table, {})
        gone = res.removed.get(table, [])
        if not (added or chg or gone):
            continue
        out.append(f"### {table}: +{len(added)} ~{len(chg)} -{len(gone)}")
        out += [
            f"- added `{r}` {tables[table].get(r, {}).get('name', '')}".rstrip()
            for r in added
        ]
        for rid, fields in chg.items():
            name = tables[table].get(rid, {}).get("name", rid)
            out.append(f"- changed `{rid}` ({name}): " + ", ".join(sorted(fields)))
        out += [f"- removed `{g['id']}` {g['name']}" for g in gone]
        out.append("")
    return out


def run_tool(*args: str) -> str:
    done = subprocess.run(
        [sys.executable, "-m", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return (done.stdout + done.stderr).strip()


LUST_HEADING = (
    'Enemy attacks the "enemies climax faster" rule hits '
    "(`uv run tom-lust --game <dir>` lists them):"
)


def mclg_report(work: Path, old: str, new: str) -> list[str]:
    """Re-read the MCLG targets from the new scripts; list the ones that vanished."""
    older = MCLG_FIXTURES / f"game-{old}-targets.json"
    if not older.exists():
        return [f"No MCLG fixture for {old} found; skipped."]
    out = MCLG_FIXTURES / f"game-{new}-targets.json"
    text = run_tool(
        "townofmagic.mclg.snapshot",
        "--game",
        str(work),
        "--from-snapshot",
        str(older),
        "--out",
        str(out),
        "--game-version",
        new,
    )
    lines = text.splitlines()
    lust = [ln for ln in lines if ln.startswith("LUST ")]
    rest = [ln for ln in lines if not ln.startswith("LUST ")]
    report = [
        (
            f"Wrote `{out.relative_to(ROOT)}`. Then point FIXTURE in "
            "`mods/mclg/tests/conftest.py` at it."
        ),
        "```",
        *rest[-30:],
        "```",
        "",
        LUST_HEADING,
        "",
    ]
    if lust:
        return [*report, "```", *lust, "```"]
    return [*report, "Same attacks as in the previous version."]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", required=True, type=Path)
    ap.add_argument("--unrpyc", required=True, type=Path)
    ap.add_argument("--unrpyc-python", default=None)
    ap.add_argument("--work", type=Path, default=ROOT / "work" / "game")
    ap.add_argument("--game-version", default=None)
    ap.add_argument("--skip-images", action="store_true")
    a = ap.parse_args(argv)

    old = game_version()
    args = ["--game", str(a.game), "--unrpyc", str(a.unrpyc), "--work", str(a.work)]
    if a.unrpyc_python:
        args += ["--unrpyc-python", a.unrpyc_python]
    if a.game_version:
        args += ["--game-version", a.game_version]
    if a.skip_images:
        args.append("--skip-images")
    if update.main(args):
        return 1
    new = game_version()

    tables = load_tables()
    res = changes.compute(VERSIONS, tables, skip=new).get(old)
    report = [f"# New game version: {old} -> {new}", ""]
    scan = gamecheck.Scan(a.work, a.game, gamecheck.previous_profile(new))
    findings = gamecheck.run(scan)
    gamecheck.save_profile(new, scan)
    report += [
        "## 0. Game health (read first; the developer has broken mods before)",
        "",
        *gamecheck.render(findings),
        "",
    ]
    if res is None:
        report.append(
            f"Nothing to compare: the data was already at {old} (or has no snapshot). "
            "If the game reports another version string than the one you publish "
            "under, pass --game-version."
        )
        res = changes.VersionChanges(old)
    c = res.counts()
    report += [
        f"{c['added']} rows added, {c['changed']} changed, {c['removed']} removed.",
        "",
        "## 1. What changed in the game data",
        "",
        *diff_lines(tables, res),
        "## 2. New things no guide page mentions yet",
        "",
    ]
    gaps = uncovered(tables, res)
    report += [f"- **{t}**: {r}" for t, rows in gaps.items() for r in rows] or [
        "- none"
    ]

    avail = GUIDE / "config" / "availability.yaml"
    known = yamlio.load_file(avail).get("achievements", {})
    fresh = [i for i in tables["achievements"] if i not in known]
    report += ["", "## 3. New achievements (added to config/availability.yaml)", ""]
    if fresh:
        text, verdicts = trace.judge_new_achievements(
            fresh, avail.read_bytes().decode("utf8")
        )
        avail.write_bytes(text.encode("utf8"))
        report += [f"- `{i}` **{v.status}**: {v.why}" for i, v in verdicts.items()]
    else:
        report.append("- none")

    report += ["", "## 4. Build check (links to renamed or removed things)", "", "```"]
    report += run_tool(
        "townofmagic.site.build_site", "--no-pdf", "--check"
    ).splitlines()[-25:]
    report += ["```", "", "## 5. MCLG targets", "", *mclg_report(a.work, old, new)]
    report += [
        "",
        "## Next",
        "",
        "0. Any BAD in section 0: stop and find out why before trusting this version.",
        "1. Write the guide text for section 2 (`walkthrough/content/`).",
        "2. Read the changed rows in section 1 on the site (Highlight changes since).",
        "3. Fix the MCLG patch for every MISSING target, then `uv run tom-verify`.",
        f"4. `uv run tom-release walkthrough mclg --game-version {new}`.",
        "",
    ]
    out = ROOT / "work" / f"newversion-{new}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(report), encoding="utf8")
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
