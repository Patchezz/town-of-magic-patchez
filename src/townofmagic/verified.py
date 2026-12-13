"""Trees (exact content, by git tree hash) that passed the full `tom-verify`.

Kept in `<git dir>/verified-trees`, local and never committed. A push hook may skip
the slow local tests for a tree listed there. `tom-verify` adds a tree after a full
pass from a clean working tree; `tom-release` adds the tree of its version bump when
the tree before the bump was listed and the bump changed only version files.
"""

import subprocess
import time
from pathlib import Path

KEEP = 200


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    return out.stdout.strip() if out.returncode == 0 else ""


def stamp_file() -> Path | None:
    common = git("rev-parse", "--git-common-dir")
    return Path(common) / "verified-trees" if common else None


def trees() -> set[str]:
    f = stamp_file()
    if not f or not f.is_file():
        return set()
    return {ln.split()[0] for ln in f.read_text(encoding="ascii").splitlines() if ln}


def record(tree: str, by: str) -> None:
    f = stamp_file()
    if not f or not tree:
        return
    old = f.read_text(encoding="ascii").splitlines() if f.is_file() else []
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    lines = [*old, f"{tree} {by} {when}"][-KEEP:]
    f.write_text("\n".join(lines) + "\n", encoding="ascii")


def record_clean_head(by: str) -> None:
    """Record HEAD's tree if the working tree is exactly it."""
    if not git("status", "--porcelain"):
        record(git("rev-parse", "HEAD^{tree}"), by)


def carry_over(before: str, after: str, allowed: list[str]) -> bool:
    """Record `after` if `before` was verified and they differ only in `allowed`."""
    changed = set(git("diff", "--name-only", before, after).splitlines())
    if before in trees() and changed and changed <= set(allowed):
        record(after, f"tom-release bump of {before[:10]}")
        return True
    return False
