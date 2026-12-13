"""tom-extract / tom-update refuse a game folder with loose scripts over an archive."""

import pickle
import zlib
lazy from pathlib import Path

import pytest

from townofmagic.walkthrough import extract


def _make_rpa(path: Path, names: list[str]) -> None:
    key = 0x42
    body = b"x = 1\n"
    index = {
        n: [(len(b"RPA-3.0 0000000000000000 00000042\n") ^ key, len(body) ^ key, "")]
        for n in names
    }
    off = len(b"RPA-3.0 0000000000000000 00000042\n") + len(body)
    head = f"RPA-3.0 {off:016x} {key:08x}\n".encode()
    path.write_bytes(head + body + zlib.compress(pickle.dumps(index, 2)))


def test_vanilla_folder_is_archive(tmp_path: Path) -> None:
    _make_rpa(tmp_path / "scripts.rpa", ["options.rpyc"])
    assert extract.check_not_modded(tmp_path, allow_modded=False) == "archive"


def test_modded_folder_refused(tmp_path: Path) -> None:
    _make_rpa(tmp_path / "scripts.rpa", ["options.rpyc", "items.rpyc"])
    (tmp_path / "items.rpy").write_text("# mod\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="modded"):
        extract.check_not_modded(tmp_path, allow_modded=False)
    assert "modded" in extract.check_not_modded(tmp_path, allow_modded=True)


def test_new_loose_script_is_not_a_shadow(tmp_path: Path) -> None:
    _make_rpa(tmp_path / "scripts.rpa", ["options.rpyc"])
    (tmp_path / "zz_mod.rpy").write_text("# new\n", encoding="utf-8")
    assert extract.check_not_modded(tmp_path, allow_modded=False) == "archive"
