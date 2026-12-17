"""tom-release makes no release of a component whose files did not change."""

import os
import subprocess
lazy from pathlib import Path

import pytest

from townofmagic.release import common, fingerprint, package, release


def test_only_the_revision_number_is_ignored() -> None:
    a = {"index.html": b'<a href="/tag/walkthrough/v0.77.5-r7">0.77.5-r7</a> text'}
    b = {"index.html": b'<a href="/tag/walkthrough/v0.77.5-r8">0.77.5-r8</a> text'}
    c = {"index.html": b'<a href="/tag/walkthrough/v0.77.5-r8">0.77.5-r8</a> text!'}
    assert fingerprint.fingerprint(a) == fingerprint.fingerprint(b)
    assert fingerprint.fingerprint(a) != fingerprint.fingerprint(c)
    # a new game version is a change
    d = {"index.html": b'<a href="/tag/walkthrough/v0.78.0-r1">0.78.0-r1</a> text'}
    assert fingerprint.fingerprint(d) == fingerprint.fingerprint(a)  # revision-shaped
    e = {"index.html": b"checked against 0.77.5 text"}
    f = {"index.html": b"checked against 0.78.0 text"}
    assert fingerprint.fingerprint(e) != fingerprint.fingerprint(f)


def test_line_endings_and_file_names_count_correctly() -> None:
    lf = {"game/a.rpy": b"x\ny\n"}
    crlf = {"game/a.rpy": b"x\r\ny\r\n"}
    assert fingerprint.fingerprint(lf) == fingerprint.fingerprint(crlf)
    assert fingerprint.fingerprint(lf) != fingerprint.fingerprint(
        {"game/b.rpy": b"x\ny\n"}
    )
    png = {"a.png": b"\x89PNG\r\n-r1"}  # binary: byte for byte
    assert fingerprint.fingerprint(png) != fingerprint.fingerprint(
        {"a.png": b"\x89PNG\n-r1"}
    )
    # moving bytes between names must not collide
    assert fingerprint.fingerprint({"ab": b"c"}) != fingerprint.fingerprint(
        {"a": b"bc"}
    )


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repo laid out like this one, with one commit tagged as MCLG release r1."""
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "T")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "t@example.invalid")
    monkeypatch.setattr(package, "ROOT", tmp_path)
    monkeypatch.setattr(fingerprint, "ROOT", tmp_path)

    def run(*a: str) -> None:
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)

    (tmp_path / "mods" / "mclg" / "game").mkdir(parents=True)
    (tmp_path / "mods" / "mclg" / "game" / "zz_patch.rpy").write_text("init 999:\n")
    (tmp_path / "mods" / "mclg" / "README.md").write_text("# MCLG 0.77.5-r1\n")
    (tmp_path / "CREDITS.md").write_text("credits\n")
    run("init", "-q", "-b", "dev")
    run("config", "core.hooksPath", os.devnull)
    run("config", "core.autocrlf", "false")
    run("add", ".")
    run("commit", "-q", "-m", "r1")
    run("tag", "-a", "mclg/v0.77.5-r1", "-m", "MCLG mod 0.77.5-r1")  # an old tag
    return tmp_path


def test_old_mclg_tags_are_fingerprinted_from_their_commit(repo: Path) -> None:
    now = fingerprint.fingerprint(fingerprint.files_now("mclg"))
    assert fingerprint.previous("mclg", cwd=repo) == ("mclg/v0.77.5-r1", now)


def test_a_change_to_the_mod_is_seen_and_a_revision_only_change_is_not(
    repo: Path,
) -> None:
    tag, old = fingerprint.previous("mclg", cwd=repo) or ("", None)
    readme = repo / "mods" / "mclg" / "README.md"
    readme.write_text("# MCLG 0.77.5-r2\n")  # only the revision
    assert fingerprint.current("mclg") == old
    (repo / "mods" / "mclg" / "game" / "zz_patch.rpy").write_text("init 999:\n  pass\n")
    assert fingerprint.current("mclg") != old
    assert tag == "mclg/v0.77.5-r1"


def test_the_newest_tag_wins_and_its_stored_fingerprint_is_used(repo: Path) -> None:
    msg = fingerprint.tag_message("MCLG mod", "0.77.5-r10", "ab" * 32)
    subprocess.run(
        ["git", "tag", "-a", "mclg/v0.77.5-r10", "-m", msg],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    assert fingerprint.previous("mclg", cwd=repo) == ("mclg/v0.77.5-r10", "ab" * 32)
    assert fingerprint.previous("walkthrough", cwd=repo) is None  # never released


def test_a_walkthrough_tag_without_a_fingerprint_is_unknown(repo: Path) -> None:
    subprocess.run(
        ["git", "tag", "-a", "walkthrough/v0.77.5-r7", "-m", "Walkthrough 0.77.5-r7"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    assert fingerprint.previous("walkthrough", cwd=repo) == (
        "walkthrough/v0.77.5-r7",
        None,
    )


def test_skip_identical_drops_unchanged_components_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    now = {"mclg": "same", "walkthrough": "new"}
    before = {
        "mclg": ("mclg/v1-r1", "same"),
        "walkthrough": ("walkthrough/v1-r7", "old"),
    }

    def current(component: str) -> str:
        return now[component]

    def previous(component: str, **_: object) -> tuple[str, str | None]:
        return before[component]

    monkeypatch.setattr(fingerprint, "current", current)
    monkeypatch.setattr(fingerprint, "previous", previous)
    keep, fps = release.skip_identical(["mclg", "walkthrough"], None)
    assert keep == ["walkthrough"] and fps == {"walkthrough": "new"}
    assert "mclg: identical to mclg/v1-r1" in capsys.readouterr().out


def test_unknown_or_missing_earlier_fingerprints_release(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def previous(component: str, **_: object) -> tuple[str, str | None] | None:
        return ("t", None) if component == "mclg" else None

    def current(component: str) -> str:
        return "x"

    monkeypatch.setattr(fingerprint, "current", current)
    monkeypatch.setattr(fingerprint, "previous", previous)
    keep, _ = release.skip_identical(["mclg", "walkthrough"], None)
    assert keep == ["mclg", "walkthrough"]


def test_a_new_game_version_is_always_released(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_: object, **__: object) -> None:
        raise AssertionError("no need to build anything for a new game version")

    monkeypatch.setattr(fingerprint, "current", boom)
    assert common.read_version("mclg")["game_version"] != "99.0"
    assert release.skip_identical(["mclg"], "99.0") == (["mclg"], {})


def test_the_tag_message_carries_the_fingerprint() -> None:
    assert fingerprint.tag_message("T", "1-r1", None) == "T 1-r1"
    msg = fingerprint.tag_message("T", "1-r1", "abc")
    assert msg.startswith("T 1-r1\n") and f"{fingerprint.PAYLOAD_LINE}abc" in msg
