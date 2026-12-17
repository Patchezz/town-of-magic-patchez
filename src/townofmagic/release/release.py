"""Release components: one commit on `main` per release, built from `dev`. Never pushes.

Work happens on the local `dev` branch (full history, never published). A release
optionally bumps versions (committed on dev), then writes ONE commit on `main` whose
tree is exactly dev's, with the previous release as its parent, and tags it:

    uv run tom-release walkthrough mclg            # release the current versions
    uv run tom-release mclg --bump                 # 0.77.5-r1 -> -r2
    (the tree is verified with `tom-verify` first unless it already passed, so the
    push hook can skip its slow tests; `--skip-verify` turns that off)
    uv run tom-release walkthrough mclg --game-version 0.78.0   # -> 0.78.0-r1
    (a walkthrough --game-version also sets pyproject.toml and uv.lock)

A component whose release would be identical to its previous one (same files, apart from
the revision number, see release/fingerprint.py) is skipped, and nothing is bumped:
`--force` releases it anyway. A new `--game-version` is always released.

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
from townofmagic.release import common, fingerprint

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


def skip_identical(
    components: list[str], game_version: str | None
) -> tuple[list[str], dict[str, str]]:
    """(components that changed since their last release, their fingerprints).

    A component that would ship the same files as its previous release is reported and
    dropped. A component with no usable earlier fingerprint, or one that moves to a new
    game version, is kept (and, for the latter, fingerprinted after the bump).
    """
    keep: list[str] = []
    fps: dict[str, str] = {}
    for c in components:
        if game_version and common.read_version(c)["game_version"] != game_version:
            keep.append(c)
            continue
        fp = fingerprint.current(c)
        prev = fingerprint.previous(c)
        if prev is not None and prev[1] == fp:
            print(
                f"{c}: identical to {prev[0]} apart from the revision number; "
                "nothing to release (--force to release it anyway)."
            )
            continue
        if prev is not None and prev[1] is None:
            print(f"{c}: no fingerprint recorded for {prev[0]}; releasing.")
        keep.append(c)
        fps[c] = fp
    return keep, fps


def ensure_verified() -> None:
    """The tree being released must have passed the full `tom-verify`.

    Verifying here (once, after any bump) records the tree, so the pre-push hook can
    skip its slow local tests instead of running them on every push.
    """
    tree = git("rev-parse", "HEAD^{tree}")
    if tree in verified.trees():
        return
    print("This tree has not passed tom-verify yet; running it before tagging ...")
    done = subprocess.run(["uv", "run", "tom-verify"], cwd=ROOT, check=False)
    if done.returncode:
        raise GitError(
            "tom-verify failed: nothing was tagged. Fix it and release again."
        )
    if tree not in verified.trees():
        raise GitError("tom-verify passed but the tree was not recorded (dirty tree?).")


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
    ap.add_argument(
        "--force",
        action="store_true",
        help="release even if the files are identical to the previous release",
    )
    ap.add_argument(
        "--skip-verify",
        action="store_true",
        help="do not run tom-verify first (the push hook then runs the slow tests)",
    )
    a = ap.parse_args()
    if a.bump and a.game_version:
        ap.error("use --bump or --game-version, not both")
    try:
        if git("branch", "--show-current") != WORK_BRANCH:
            sys.exit(f"Release from the `{WORK_BRANCH}` branch.")
        if git("status", "--porcelain"):
            sys.exit("Working tree is not clean. Commit or stash first.")
        components: list[str] = list(a.components)
        fps: dict[str, str] = {}
        if not a.force:
            components, fps = skip_identical(components, a.game_version)
            if not components:
                print("Nothing changed since the last releases: no release made.")
                return 0
        if a.bump or a.game_version:
            before = git("rev-parse", "HEAD^{tree}")
            files = [f for c in components for f in bump(c, a.bump, a.game_version)]
            git("add", *files)
            names = ", ".join(f"{c} {common.version_string(c)}" for c in components)
            git("commit", "-m", f"Release {names}")
            after = git("rev-parse", "HEAD^{tree}")
            if verified.carry_over(before, after, files):
                print(
                    "Version bump of a verified tree: push hooks may skip local tests."
                )
        if not a.skip_verify:
            ensure_verified()
        cfg = common.project()
        parts = [
            (cfg["components"][c]["title"], common.version_string(c))
            for c in components
        ]
        for c in components:  # not known yet: --force, or a new game version
            if c not in fps:
                fps[c] = fingerprint.current(c)
        tags = [
            (common.tag_name(c), fingerprint.tag_message(title, version, fps[c]))
            for c, (title, version) in zip(components, parts, strict=True)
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
