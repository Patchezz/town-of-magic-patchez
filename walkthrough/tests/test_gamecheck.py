"""The game-version health checks: quiet on a normal game, loud on hidden code."""

lazy from pathlib import Path

from townofmagic.walkthrough import gamecheck

GOOD = "label start:\n    $ x = 1\n" + "    pass\n" * 40
RPYC = b"x" * 200


def scripts(tmp_path: Path, files: dict[str, str]) -> Path:
    tmp_path.mkdir(exist_ok=True)
    for name, text in files.items():
        (tmp_path / f"{name}.rpy").write_text(text, encoding="utf8")
        (tmp_path / f"{name}.rpyc").write_bytes(RPYC)
    return tmp_path


def levels(findings: list[gamecheck.Finding]) -> set[tuple[str, str]]:
    return {(f.check, f.level) for f in findings}


def test_plain_game_is_quiet(tmp_path: Path) -> None:
    scan = gamecheck.Scan(scripts(tmp_path, {"a": GOOD}))
    assert gamecheck.run(scan, ["decompile", "dynamic_code", "odd_names"]) == []


def test_every_check_is_registered_and_documented() -> None:
    assert len(gamecheck.CHECKS) >= 6
    assert all(fn.__doc__ for fn in gamecheck.CHECKS.values())


def test_missing_decompile_is_bad(tmp_path: Path) -> None:
    (tmp_path / "a.rpyc").write_bytes(RPYC)
    findings = gamecheck.run(gamecheck.Scan(tmp_path), ["decompile"])
    assert ("decompile", "bad") in levels(findings)


def test_empty_decompile_is_bad(tmp_path: Path) -> None:
    findings = gamecheck.run(
        gamecheck.Scan(scripts(tmp_path, {"a": "#"})), ["decompile"]
    )
    assert ("decompile", "bad") in levels(findings)


def test_runtime_built_code_is_flagged_against_the_previous_version(
    tmp_path: Path,
) -> None:
    old = gamecheck.profile(gamecheck.Scan(scripts(tmp_path / "o", {"a": GOOD})))
    bad = GOOD + "init python:\n    exec(base64.b64decode(blob))\n"
    scan = gamecheck.Scan(scripts(tmp_path / "n", {"a": bad}), previous=old)
    kinds = [f.message for f in gamecheck.run(scan, ["dynamic_code"])]
    assert any(m.startswith("exec/eval/compile") for m in kinds)
    assert any(m.startswith("base64/zlib/marshal") for m in kinds)


def test_re_compile_is_not_dynamic_code(tmp_path: Path) -> None:
    text = GOOD + "init python:\n    rx = re.compile('a')\n"
    scan = gamecheck.Scan(scripts(tmp_path, {"a": text}))
    assert scan.dynamic["exec/eval/compile"] == 0


def test_machine_made_names_are_bad(tmp_path: Path) -> None:
    names = "".join(f"label {'Il1' * 3}{'O0' * i}:\n    pass\n" for i in range(1, 7))
    scan = gamecheck.Scan(scripts(tmp_path, {"a": GOOD + names}))
    assert ("odd_names", "bad") in levels(gamecheck.run(scan, ["odd_names"]))


def test_vanished_labels_and_the_mods_own_label(tmp_path: Path) -> None:
    wrapped = gamecheck.mod_labels()
    assert "initialize_variables_enemies" in wrapped
    prev = {"labels": [f"l{i}" for i in range(50)] + wrapped}
    scan = gamecheck.Scan(scripts(tmp_path, {"a": GOOD}), previous=prev)
    found = gamecheck.run(scan, ["labels_kept"])
    assert any(f.level == "bad" and "initialize_variables" in f.message for f in found)
    assert any("vanished" in f.message for f in found)


def test_loose_code_in_game_folder_is_bad(tmp_path: Path) -> None:
    game = tmp_path / "game"
    game.mkdir()
    (game / "scripts.rpa").write_bytes(b"x")
    (game / "extra.rpy").write_text("label x:\n    pass\n", encoding="utf8")
    scan = gamecheck.Scan(scripts(tmp_path / "s", {"a": GOOD}), game)
    assert ("game_folder", "bad") in levels(gamecheck.run(scan, ["game_folder"]))


def test_a_new_check_can_be_added_and_removed() -> None:
    @gamecheck.check
    def always(scan: gamecheck.Scan) -> list[gamecheck.Finding]:
        """Test check."""
        return [gamecheck.Finding("always", "info", "hello")]

    try:
        assert "always" in gamecheck.CHECKS
    finally:
        del gamecheck.CHECKS["always"]


def test_version_order_is_numeric() -> None:
    assert gamecheck.version_key("0.77.5") > gamecheck.version_key("0.77.002")
    assert gamecheck.version_key("0.100") > gamecheck.version_key("0.99")


def test_main_exit_code_follows_bad(tmp_path: Path) -> None:
    (tmp_path / "a.rpyc").write_bytes(RPYC)
    assert gamecheck.main(["--scripts", str(tmp_path), "--only", "decompile"]) == 1
    scripts(tmp_path / "ok", {"a": GOOD})
    assert (
        gamecheck.main(["--scripts", str(tmp_path / "ok"), "--only", "decompile"]) == 0
    )
