"""tom-release: one commit on main per release, holding dev's exact tree."""

import os
import subprocess
lazy from pathlib import Path

import pytest

from townofmagic import verified
from townofmagic.release import release


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "T")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "t@example.invalid")

    def run(*a: str) -> None:
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)

    run("init", "-q", "-b", "dev")
    run("config", "core.hooksPath", os.devnull)
    for i in range(3):  # a noisy dev history
        (tmp_path / "f.txt").write_text(f"v{i}")
        run("add", "f.txt")
        run("commit", "-q", "-m", f"wip {i}")
    return tmp_path


def log(repo: Path, ref: str) -> list[str]:
    return release.git("log", "--format=%s", ref, cwd=repo).splitlines()


def test_first_release_is_one_root_commit_with_dev_tree(repo: Path) -> None:
    sha, created = release.snapshot_release("G: Guide 1-r1", [("g/v1-r1", "x")], repo)
    assert created
    assert log(repo, "main") == ["G: Guide 1-r1"]
    assert release.git("rev-parse", "main^{tree}", cwd=repo) == release.git(
        "rev-parse", "dev^{tree}", cwd=repo
    )
    assert release.git("rev-parse", "g/v1-r1^{commit}", cwd=repo) == sha
    tz = release.git(
        "for-each-ref", "--format=%(taggerdate:raw)", "refs/tags", cwd=repo
    )
    assert tz.endswith("+0000")


def test_next_release_stacks_and_unchanged_tree_reuses_head(repo: Path) -> None:
    release.snapshot_release("G: Guide 1-r1", [("g/v1-r1", "x")], repo)
    (repo / "f.txt").write_text("v9")
    release.git("commit", "-qam", "more wip", cwd=repo)
    release.snapshot_release("G: Guide 1-r2", [("g/v1-r2", "x")], repo)
    assert log(repo, "main") == ["G: Guide 1-r2", "G: Guide 1-r1"]
    head = release.git("rev-parse", "main", cwd=repo)
    sha, created = release.snapshot_release("G: Mod 1-r1", [("m/v1-r1", "x")], repo)
    assert (sha, created) == (head, False)


def test_existing_tag_refuses_before_touching_main(repo: Path) -> None:
    release.snapshot_release("G: Guide 1-r1", [("g/v1-r1", "x")], repo)
    before = release.git("rev-parse", "main", cwd=repo)
    (repo / "f.txt").write_text("other")
    release.git("commit", "-qam", "wip", cwd=repo)
    with pytest.raises(release.GitError, match="already exists"):
        release.snapshot_release("G: Guide 1-r1", [("g/v1-r1", "x")], repo)
    assert release.git("rev-parse", "main", cwd=repo) == before


def test_release_title() -> None:
    parts = [("Walkthrough", "0.77.5-r1"), ("MCLG mod", "0.77.5-r1")]
    assert (
        release.release_title("Town of Magic", parts)
        == "Town of Magic: Walkthrough 0.77.5-r1, MCLG mod 0.77.5-r1"
    )


def tree(repo: Path) -> str:
    return release.git("rev-parse", "HEAD^{tree}", cwd=repo)


def commit(repo: Path, name: str, text: str) -> None:
    (repo / name).write_text(text)
    release.git("add", name, cwd=repo)
    release.git("commit", "-qm", f"change {name}", cwd=repo)


def test_version_bump_of_a_verified_tree_stays_verified(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo)
    verified.record(before := tree(repo), "tom-verify")
    commit(repo, "version.toml", "revision = 2")
    assert verified.carry_over(before, tree(repo), ["version.toml"])
    assert tree(repo) in verified.trees()


def test_bump_with_other_changes_or_unverified_base_is_not_carried(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo)
    unverified = tree(repo)
    commit(repo, "version.toml", "revision = 2")
    assert not verified.carry_over(unverified, tree(repo), ["version.toml"])
    verified.record(before := tree(repo), "tom-verify")
    commit(repo, "version.toml", "revision = 3")
    commit(repo, "f.txt", "sneaky")
    assert not verified.carry_over(before, tree(repo), ["version.toml"])
    assert tree(repo) not in verified.trees()


def test_release_verifies_an_unverified_tree_and_stops_on_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[list[str]] = []
    recorded: set[str] = set()

    class Done:
        returncode = 0

    def fake_run(cmd: list[str], **_kw: object) -> Done:
        seen.append(cmd)
        recorded.add("T1")
        return Done()

    def fake_git(*_args: str, **_kw: object) -> str:
        return "T1"

    def fake_trees() -> set[str]:
        return set(recorded)

    monkeypatch.setattr(release, "git", fake_git)
    monkeypatch.setattr(verified, "trees", fake_trees)
    monkeypatch.setattr(subprocess, "run", fake_run)
    release.ensure_verified()
    assert seen == [["uv", "run", "tom-verify"]]
    seen.clear()
    release.ensure_verified()  # now listed: nothing runs
    assert seen == []

    recorded.clear()
    Done.returncode = 1

    def failing_run(cmd: list[str], **_kw: object) -> Done:
        return Done()

    monkeypatch.setattr(subprocess, "run", failing_run)
    with pytest.raises(release.GitError, match="nothing was tagged"):
        release.ensure_verified()
