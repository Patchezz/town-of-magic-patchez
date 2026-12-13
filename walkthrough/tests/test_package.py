"""tom-package works in a fresh checkout (no dist/ folder yet), as in CI."""

import zipfile
lazy from pathlib import Path

lazy import pytest

from townofmagic.release import common, package


def test_package_creates_dist_in_a_fresh_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "mods" / "mclg" / "game").mkdir(parents=True)
    (tmp_path / "mods" / "mclg" / "game" / "zz_patch.rpy").write_text("init 999:\n")
    (tmp_path / "mods" / "mclg" / "README.md").write_text("# MCLG\n")
    (tmp_path / "CREDITS.md").write_text("credits\n")
    monkeypatch.setattr(package, "ROOT", tmp_path)
    (out,) = package.package("mclg")
    assert out.parent == tmp_path / "dist"
    with zipfile.ZipFile(out) as z:
        assert set(z.namelist()) == {"CREDITS.md", "README.md", "game/zz_patch.rpy"}


def test_expect_tag_must_match_the_version_file() -> None:
    assert package.main(["mclg", "--expect-tag", common.tag_name("mclg")]) == 0
    assert package.main(["mclg", "--expect-tag", "mclg/v0.0.1-r9"]) == 1


def test_walkthrough_release_builds_the_smallest_pdf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, object] = {}

    def fake_build_all(out: Path, **kwargs: object) -> int:
        seen.update(kwargs)
        return 1  # stop before anything is written

    monkeypatch.setattr(package, "build_all", fake_build_all)
    with pytest.raises(SystemExit):
        package.package("walkthrough")
    assert seen.get("small_pdf") is True
