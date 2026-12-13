"""pyproject's version is the game version; tom-release keeps it in step."""

import tomllib

import pytest

from townofmagic.paths import ROOT
from townofmagic.release import common


def test_pyproject_version_is_the_walkthrough_game_version() -> None:
    """The mod may stay on an older game version, so only the guide is compared."""
    py = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = common.read_version("walkthrough")["game_version"]
    assert version == py["project"]["version"]


def test_rewrite_pyproject_version() -> None:
    text = '[project]\nname = "x"\nversion = "0.77.5"\n[tool.y]\nversion = "9"\n'
    out = common.rewrite_pyproject_version(text, "0.78.0")
    assert 'version = "0.78.0"' in out
    assert 'version = "9"' in out
    with pytest.raises(ValueError, match="no version"):
        common.rewrite_pyproject_version("[project]\n", "1")


def test_rewrite_version_file() -> None:
    text = 'game_version = "0.77.5"\nrevision = 2\n'
    assert (
        common.rewrite_version_file(text, "0.78.0", 1)
        == 'game_version = "0.78.0"\nrevision = 1\n'
    )
