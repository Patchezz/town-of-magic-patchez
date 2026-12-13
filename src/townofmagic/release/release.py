"""Release components: one commit on `main` per release, built from `dev`. Never pushes.

Work happens on the local `dev` branch (full history, never published). A release
optionally bumps versions (committed on dev), then writes ONE commit on `main` whose
tree is exactly dev's, with the previous release as its parent, and tags it:

    uv run tom-release walkthrough mclg            # release the current versions
    uv run tom-release mclg --bump                 # 0.77.5-r1 -> -r2
    uv run tom-release walkthrough mclg --game-version 0.78.0   # -> 0.78.0-r1
    (a walkthrough --game-version also sets pyproject.toml and uv.lock)

Tag: <component>/v<game_version>-r<N>. Publish with
`git push --atomic origin main <tags>`: the publish workflow then releases all tagged
components together, or none.
"""

import argparse
import os
import subprocess
import sys
lazy from pathlib import Path

from townofmagic import verified
from townofmagic.paths import ROOT
from townofmagic.release import common

WORK_BRANCH = "dev"
RELEASE_BRANCH = "main"


class GitError(RuntimeError):
    pass


def git(*args: str, cwd: Path = ROOT) -> str:
    env = dict(os.environ, TZ="UTC0")  # commits and tags are always UTC
    r = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )
    if r.returncode:
        raise GitError(f"git {' '.join(args)} failed:\n{r.stdout}{r.stderr}")
    return r.stdout.strip()


def release_title(game: str, parts: list[tuple[str, str]]) -> str:
    """`Town of Magic: Walkthrough 0.77.5-r1, MCLG mod 0.77.5-r1`."""
    return f"{game}: " + ", ".join(f"{title} {version}" for title, version in parts)


def snapshot_release(
    title: str, tags: list[tuple[str, str]], cwd: Path = ROOT
) -> tuple[str, bool]:
    """Point `main` at one new commit holding dev's tree; create annotated `tags`
    (name, message) on it. Returns (sha, created). When main already holds dev's
    exact tree, no commit is made and the tags go on main's head."""
    tree = git("rev-parse", f"{WORK_BRANCH}^{{tree}}", cwd=cwd)
    try:
        parent: str | None = git("rev-parse", "--verify", "-q", RELEASE_BRANCH, cwd=cwd)
    except GitError:
        parent = None
    for name, _ in tags:
        if git("tag", "--list", name, cwd=cwd):
            raise GitError(f"Tag {name} already exists. Use --bump.")
    if parent and git("rev-parse", f"{parent}^{{tree}}", cwd=cwd) == tree:
        sha, created = parent, False
    else:
        args = ["commit-tree", tree, "-m", title]
        if parent:
            args += ["-p", parent]
        sha, created = git(*args, cwd=cwd), True
        ref = f"refs/heads/{RELEASE_BRANCH}"
        git("update-ref", ref, sha, *([parent] if parent else []), cwd=cwd)
    for name, message in tags:
        git("tag", "-a", name, "-m", message, sha, cwd=cwd)
    return sha, created


def bump(component: str, bump_rev: bool, game_version: str | None) -> list[str]:
    """Rewrite a component's version file (and pyproject for the guide); return the
    changed paths."""
    v = common.read_version(component)
    path = common.version_path(component)
    new_game, revision = v["game_version"], v["revision"]
    if bump_rev:
        revision += 1
    elif game_version:
        new_game, revision = game_version, 1
    text = common.rewrite_version_file(
        path.read_text(encoding="utf-8"), new_game, revision
    )
    path.write_text(text, encoding="utf-8", newline="\n")
    files = [path.relative_to(ROOT).as_posix()]
    if game_version and component == "walkthrough":  # pyproject follows the guide
        py = ROOT / "pyproject.toml"
        py.write_text(
            common.rewrite_pyproject_version(py.read_text(encoding="utf-8"), new_game),
            encoding="utf-8",
            newline="\n",
        )
        subprocess.run(["uv", "lock"], cwd=ROOT, check=True)
        files += ["pyproject.toml", "uv.lock"]
    return files


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("components", nargs="+", choices=common.component_ids())
    ap.add_argument("--bump", action="store_true", help="revision + 1")
    ap.add_argument("--game-version", help="new game version; revision resets to 1")
    a = ap.parse_args()
    if a.bump and a.game_version:
        ap.error("use --bump or --game-version, not both")
    try:
        if git("branch", "--show-current") != WORK_BRANCH:
            sys.exit(f"Release from the `{WORK_BRANCH}` branch.")
        if git("status", "--porcelain"):
            sys.exit("Working tree is not clean. Commit or stash first.")
        if a.bump or a.game_version:
            before = git("rev-parse", "HEAD^{tree}")
            files = [f for c in a.components for f in bump(c, a.bump, a.game_version)]
            git("add", *files)
            names = ", ".join(f"{c} {common.version_string(c)}" for c in a.components)
            git("commit", "-m", f"Release {names}")
            after = git("rev-parse", "HEAD^{tree}")
            if verified.carry_over(before, after, files):
                print(
                    "Version bump of a verified tree: push hooks may skip local tests."
                )
        cfg = common.project()
        parts = [
            (cfg["components"][c]["title"], common.version_string(c))
            for c in a.components
        ]
        tags = [
            (common.tag_name(c), f"{title} {version}")
            for c, (title, version) in zip(a.components, parts, strict=True)
        ]
        sha, created = snapshot_release(
            release_title(cfg["project"]["game"], parts), tags
        )
    except GitError as exc:
        sys.exit(str(exc))
    what = "new release commit" if created else "existing release commit"
    names = " ".join(n for n, _ in tags)
    print(f"Tagged {names} on {RELEASE_BRANCH} ({what} {sha[:10]}). Not pushed.")
    print(f"Publish: git push --atomic origin {RELEASE_BRANCH} {names}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
