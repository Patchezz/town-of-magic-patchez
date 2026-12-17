"""Is this game version still safe to read and to patch? Independent, pluggable checks.

    uv run tom-gamecheck --scripts work/game [--game <game dir>] [--version 0.77.5]

Town of Magic is still in active development. Its updates have broken earlier mods
and have started to hide things (compiled-only scripts, renamed labels, code built at
run time). Every new version is therefore checked before anyone trusts it:
`tom-newversion` runs this and puts the findings at the top of its report.

The checks only describe what is in the files; they never remove or work around a
protection (see the workspace rule on obfuscated games). A *profile* (names, counts,
sizes; no script text) is kept per version in
`walkthrough/data/generated/versions/<v>/` so the next version can be compared with it.

Adding a check: write `def my_check(scan: Scan) -> list[Finding]` and decorate it
with `@check`. Removing one: delete it. Tuning: the `LIMITS` table. Nothing else
needs editing.
"""

import argparse
import json
import re
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Literal

from townofmagic.paths import ROOT, VERSIONS

Level = Literal["info", "warn", "bad"]
PATCH = ROOT / "mods" / "mclg" / "game" / "zz_mclg_patch.rpy"

LIMITS = {
    "lost_labels_warn": 0.02,  # share of the previous version's labels that vanished
    "rewritten_size": 0.5,  # a script whose size changed by more than this
    "rewritten_warn": 0.25,  # ... when this share of all scripts did
    "undecompiled_ratio": 0.03,  # .rpy bytes / .rpyc bytes below this = suspicious
    "odd_names_warn": 5,  # new names that look machine-made
}

DYNAMIC = {
    "exec/eval/compile": re.compile(r"(?<![\w.])(?:exec|eval|compile)\s*\("),
    "base64/zlib/marshal": re.compile(r"\b(?:base64|zlib|marshal|codecs)\.\w+"),
    "__import__": re.compile(r"\b__import__\s*\("),
    "pickle/ctypes": re.compile(r"\b(?:pickle\.loads|ctypes\.\w+)"),
    "chr() built names": re.compile(r"(?:chr\(\d+\)\s*\+\s*){2,}"),
}
"""Ways a script can build code at run time, which no decompiler can show."""

NAME = re.compile(
    r"^\s*(?:label|define|default|screen|transform|image|init\s+\w+\s+python:?\s*)?"
    r"(?:def|class|label|default|define)\s+([^\s(:=]+)",
    re.MULTILINE,
)
ODD_NAME = re.compile(
    r"^(?:[Il1O0_]{6,}|[0-9a-f]{12,}|_{1,2}[A-Za-z0-9]{18,})$|[^\x00-\x7f]"
)
"""Names a person would not write: only I/l/1/O/0, long hex, long random, non-ASCII."""
LABEL = re.compile(r"^\s*label\s+([A-Za-z_]\w*)", re.MULTILINE)


@dataclass(frozen=True)
class Finding:
    check: str
    level: Level
    message: str


@dataclass
class Scan:
    """What the checks look at: decompiled scripts, optionally the game folder."""

    scripts: Path
    game: Path | None = None
    previous: Mapping[str, object] | None = None
    """The previous version's profile (`profile()`), or None for the first run."""
    findings: list[Finding] = field(default_factory=list)

    @cached_property
    def rpy(self) -> dict[str, str]:
        return {
            p.name: p.read_text(encoding="utf8", errors="replace")
            for p in sorted(self.scripts.glob("*.rpy"))
        }

    @cached_property
    def sizes(self) -> dict[str, int]:
        return {n: len(t) for n, t in self.rpy.items()}

    @cached_property
    def labels(self) -> set[str]:
        return {m for t in self.rpy.values() for m in LABEL.findall(t)}

    @cached_property
    def names(self) -> set[str]:
        return {m for t in self.rpy.values() for m in NAME.findall(t)}

    @cached_property
    def dynamic(self) -> dict[str, int]:
        return {
            kind: sum(len(rx.findall(t)) for t in self.rpy.values())
            for kind, rx in DYNAMIC.items()
        }

    @cached_property
    def archives(self) -> list[str]:
        if self.game is None:
            return []
        return sorted(
            f"{p.name}:{p.stat().st_size}"
            for p in self.game.iterdir()
            if p.is_file() and p.suffix != ".txt"
        )

    def before_list(self, key: str) -> list[str]:
        value = (self.previous or {}).get(key, [])
        return [str(v) for v in value] if isinstance(value, list) else []

    def before_dict(self, key: str) -> dict[str, int]:
        value = (self.previous or {}).get(key, {})
        if not isinstance(value, dict):
            return {}
        return {str(k): int(v) for k, v in value.items()}


Check = Callable[[Scan], list[Finding]]
CHECKS: dict[str, Check] = {}


def check(fn: Check) -> Check:
    """Register a check under its function name."""
    CHECKS[fn.__name__] = fn
    return fn


def mod_labels() -> list[str]:
    """Labels the MCLG patch wraps (read from the patch, the single source of truth)."""
    if not PATCH.exists():
        return []
    text = PATCH.read_text(encoding="utf8")
    return sorted(set(re.findall(r'label_overrides(?:\[|\.pop\()"(\w+)"', text)))


@check
def decompile(scan: Scan) -> list[Finding]:
    """Every compiled script has readable source of a believable size."""
    out: list[Finding] = []
    compiled = {p.stem: p.stat().st_size for p in scan.scripts.glob("*.rpyc")}
    for stem, size in sorted(compiled.items()):
        src = scan.sizes.get(f"{stem}.rpy")
        if src is None:
            out.append(
                Finding("decompile", "bad", f"{stem}.rpyc has no decompiled .rpy")
            )
        elif src < size * LIMITS["undecompiled_ratio"]:
            out.append(
                Finding("decompile", "bad", f"{stem}.rpy is almost empty ({src} chars)")
            )
    if not compiled:
        out.append(Finding("decompile", "bad", "no compiled scripts found"))
    return out


@check
def dynamic_code(scan: Scan) -> list[Finding]:
    """Code that is built or decoded at run time, against the previous version."""
    before = scan.before_dict("dynamic")
    out = [
        Finding(
            "dynamic_code", "warn", f"{kind}: {n} now, {before.get(kind, 0)} before"
        )
        for kind, n in scan.dynamic.items()
        if scan.previous is not None and n > before.get(kind, 0)
    ]
    if scan.previous is None and any(scan.dynamic.values()):
        out.append(Finding("dynamic_code", "info", f"first profile: {scan.dynamic}"))
    return out


@check
def odd_names(scan: Scan) -> list[Finding]:
    """New names that look machine-made (renaming obfuscation)."""
    odd = sorted(n for n in scan.names if ODD_NAME.search(n))
    old = set(scan.before_list("odd_names"))
    new = [n for n in odd if n not in old]
    if len(new) >= LIMITS["odd_names_warn"]:
        return [
            Finding(
                "odd_names", "bad", f"{len(new)} new machine-looking names: {new[:6]}"
            )
        ]
    return [Finding("odd_names", "warn", f"machine-looking name: {n}") for n in new]


@check
def labels_kept(scan: Scan) -> list[Finding]:
    """Labels the mod wraps still exist; few labels vanished since the last version."""
    out = [
        Finding("labels_kept", "bad", f"the mod wraps label `{n}`, which is gone")
        for n in mod_labels()
        if n not in scan.labels
    ]
    old = set(scan.before_list("labels"))
    lost = sorted(old - scan.labels)
    if old and len(lost) / len(old) > LIMITS["lost_labels_warn"]:
        out.append(
            Finding(
                "labels_kept",
                "warn",
                f"{len(lost)} of {len(old)} labels vanished (renamed?): {lost[:6]}",
            )
        )
    return out


@check
def scripts_rewritten(scan: Scan) -> list[Finding]:
    """Scripts added, removed, or rewritten wholesale since the last version."""
    old = scan.before_dict("sizes")
    if not old:
        return []
    out: list[Finding] = []
    out += [
        Finding("scripts_rewritten", "warn", f"script removed: {n}")
        for n in sorted(set(old) - set(scan.sizes))
    ]
    out += [
        Finding("scripts_rewritten", "info", f"script added: {n}")
        for n in sorted(set(scan.sizes) - set(old))
    ]
    big = [
        n
        for n, s in scan.sizes.items()
        if n in old and abs(s - old[n]) > LIMITS["rewritten_size"] * max(old[n], 1)
    ]
    if len(big) / max(len(scan.sizes), 1) > LIMITS["rewritten_warn"]:
        out.append(
            Finding(
                "scripts_rewritten",
                "warn",
                f"{len(big)} scripts changed >50%: {big[:6]}",
            )
        )
    return out


@check
def game_folder(scan: Scan) -> list[Finding]:
    """New files next to the archives (loose scripts, binaries, new archives)."""
    if scan.game is None:
        return []
    old = {a.split(":")[0] for a in scan.before_list("archives")}
    now = {a.split(":")[0] for a in scan.archives}
    out = [
        Finding("game_folder", "warn", f"new file in the game folder: {n}")
        for n in sorted(now - old)
        if old
    ]
    loose = [
        p.name
        for p in scan.game.glob("*")
        if p.suffix in {".rpy", ".py", ".so", ".dll"}
    ]
    return out + [
        Finding("game_folder", "bad", f"loose code in the game folder: {n}")
        for n in loose
    ]


def profile(scan: Scan) -> dict[str, object]:
    """Names, counts and sizes only: no script text, safe to commit."""
    return {
        "labels": sorted(scan.labels),
        "sizes": scan.sizes,
        "dynamic": scan.dynamic,
        "odd_names": sorted(n for n in scan.names if ODD_NAME.search(n)),
        "archives": scan.archives,
    }


def save_profile(version: str, scan: Scan) -> Path:
    out = VERSIONS / version / "gamecheck.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(profile(scan), indent=1) + "\n", encoding="utf8")
    return out


def run(scan: Scan, only: Iterable[str] | None = None) -> list[Finding]:
    names = list(only) if only else list(CHECKS)
    return [f for n in names for f in CHECKS[n](scan)]


def version_key(version: str) -> tuple[int, ...]:
    """0.77.5 -> (0, 77, 5); non-numeric parts are dropped."""
    return tuple(int(n) for n in re.findall(r"\d+", version))


def previous_profile(version: str) -> dict[str, object] | None:
    """The profile of the newest saved version older than `version`."""
    older = sorted(
        (
            p
            for p in VERSIONS.glob("*/gamecheck.json")
            if version_key(p.parent.name) < version_key(version)
        ),
        key=lambda p: version_key(p.parent.name),
    )
    return json.loads(older[-1].read_text(encoding="utf8")) if older else None


def render(findings: list[Finding]) -> list[str]:
    if not findings:
        return ["- all checks passed: nothing suspicious found"]
    order = {"bad": 0, "warn": 1, "info": 2}
    return [
        f"- **{f.level.upper()}** `{f.check}`: {f.message}"
        for f in sorted(findings, key=lambda f: order[f.level])
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scripts", required=True, type=Path, help="decompiled .rpy dir")
    ap.add_argument("--game", type=Path, help="the game's game/ folder")
    ap.add_argument("--version", help="save the profile as versions/<v>/gamecheck.json")
    ap.add_argument("--no-save", action="store_true", help="do not write the profile")
    ap.add_argument("--against", type=Path, help="a profile json to compare with")
    ap.add_argument("--only", nargs="*", choices=sorted(CHECKS))
    a = ap.parse_args(argv)
    prev = (
        json.loads(a.against.read_text(encoding="utf8"))
        if a.against
        else previous_profile(a.version or "")
    )
    scan = Scan(a.scripts, a.game, prev)
    findings = run(scan, a.only)
    print("\n".join(render(findings)))
    if a.version and not a.no_save:
        print(f"profile: {save_profile(a.version, scan).relative_to(ROOT)}")
    return 1 if any(f.level == "bad" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
