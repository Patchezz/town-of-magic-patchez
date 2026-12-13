"""Run every check in one go and print one line per check.

`tom-verify` runs lint, types, all test tiers and the build check. `--quick` skips the
slow tiers (site, pdf, package, game). A failing check prints the tail of its output.
The checks run in parallel, and the slow tiers share ONE pytest run so the site and the
PDF are built once for all of them (session fixtures in walkthrough/tests/conftest.py).

A full run that passes from a clean working tree appends that tree's hash to
`<git dir>/verified-trees` (local, never committed), so a push hook can skip running
the same slow tests again for exactly that content.
"""

import argparse
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from townofmagic import verified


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
    Check(
        "pytest site/pdf/package/game",
        [UV, "run", "pytest", "-q", "-m", "site or pdf or package or game"],
        slow=True,
    ),
    Check("tom-build --check", [UV, "run", "tom-build", "--check", "--no-pdf"]),
]


def last_line(text: str) -> str:
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def run(check: Check) -> tuple[bool, str]:
    """Run one check; return (ok, its report lines)."""
    start = time.perf_counter()
    proc = subprocess.run(check.cmd, capture_output=True, text=True, check=False)
    took = time.perf_counter() - start
    out = proc.stdout + proc.stderr
    ok = proc.returncode == 0
    status = "OK  " if ok else "FAIL"
    report = f"{status} {check.name:<28} {took:6.1f}s  {last_line(out)[:80]}"
    if not ok:
        report += "\n" + "\n".join(out.strip().splitlines()[-30:])
    return ok, report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--quick", action="store_true", help="skip site, pdf and game tiers"
    )
    args = ap.parse_args()
    checks = [c for c in CHECKS if not (args.quick and c.slow)]
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(checks)) as pool:
        results = list(pool.map(run, checks))  # reported in the order of CHECKS
    for _ok, report in results:
        print(report)
    failed = [ok for ok, _r in results].count(False)
    print(f"took {time.perf_counter() - start:.0f}s in total")
    print(f"{'ALL OK' if not failed else f'{failed} FAILED'} ({len(results)} checks)")
    if not failed and not args.quick:
        verified.record_clean_head("tom-verify")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
