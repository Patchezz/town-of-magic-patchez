"""Run every check in one go and print one line per check.

`tom-verify` runs lint, types, all test tiers and the build check. `--quick` skips the
slow tiers (site, pdf, game). A failing check prints the tail of its output.

A full run that passes from a clean working tree appends that tree's hash to
`<git dir>/verified-trees` (local, never committed), so a push hook can skip running
the same slow tests again for exactly that content.
"""

import argparse
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Check:
    name: str
    cmd: list[str]
    slow: bool = False


UV = shutil.which("uv") or "uv"
UVX = shutil.which("uvx") or "uvx"
CHECKS: list[Check] = [
    Check("ruff check", [UVX, "ruff", "check", "-q", "."]),
    Check("ruff format", [UVX, "ruff", "format", "--check", "-q", "."]),
    Check("mypy --strict", [UV, "run", "mypy"]),
    Check("pyrefly", [UV, "run", "pyrefly", "check"]),
    Check("pytest", [UV, "run", "pytest", "-q"]),
    Check("pytest -m site", [UV, "run", "pytest", "-q", "-m", "site"], slow=True),
    Check("pytest -m pdf", [UV, "run", "pytest", "-q", "-m", "pdf"], slow=True),
    Check("pytest -m package", [UV, "run", "pytest", "-q", "-m", "package"], slow=True),
    Check("pytest -m game", [UV, "run", "pytest", "-q", "-m", "game"], slow=True),
    Check("tom-build --check", [UV, "run", "tom-build", "--check", "--no-pdf"]),
]


def last_line(text: str) -> str:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def run(check: Check) -> bool:
    start = time.perf_counter()
    proc = subprocess.run(check.cmd, capture_output=True, text=True, check=False)
    took = time.perf_counter() - start
    out = proc.stdout + proc.stderr
    ok = proc.returncode == 0
    status = "OK  " if ok else "FAIL"
    print(f"{status} {check.name:<18} {took:6.1f}s  {last_line(out)[:90]}")
    if not ok:
        print("\n".join(out.strip().splitlines()[-30:]))
    return ok


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    return out.stdout.strip() if out.returncode == 0 else ""


def record_verified_tree() -> None:
    """Remember the tree that passed every check, if the work tree is exactly it."""
    common = git("rev-parse", "--git-common-dir")
    if not common or git("status", "--porcelain"):
        return
    tree = git("rev-parse", "HEAD^{tree}")
    stamp = Path(common) / "verified-trees"
    old = stamp.read_text(encoding="ascii").splitlines() if stamp.is_file() else []
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    lines = [*old, f"{tree} tom-verify {when}"][-200:]
    stamp.write_text("\n".join(lines) + "\n", encoding="ascii")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--quick", action="store_true", help="skip site, pdf and game tiers"
    )
    args = ap.parse_args()
    results = [run(c) for c in CHECKS if not (args.quick and c.slow)]
    failed = results.count(False)
    print(f"{'ALL OK' if not failed else f'{failed} FAILED'} ({len(results)} checks)")
    if not failed and not args.quick:
        record_verified_tree()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
