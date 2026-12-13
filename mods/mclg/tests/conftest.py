import json
import os
import tomllib
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
MOD = HERE.parent
FIXTURE = HERE / "fixtures" / "game-0.77.5-targets.json"


def find_game_dir() -> Path | None:
    """Game folder (holds TownOfMagic.exe): env TOM_GAME_DIR or tests/local.toml."""
    cand = os.environ.get("TOM_GAME_DIR")
    local = HERE / "local.toml"
    if not cand and local.is_file():
        cand = tomllib.loads(local.read_text(encoding="utf-8")).get("game_dir")
    if not cand:
        return None
    p = Path(cand)
    return p if (p / "game").is_dir() and (p / "renpy").is_dir() else None


NO_GAME_HELP = (
    "Town of Magic game folder not found. Set the environment variable "
    "TOM_GAME_DIR to the folder "
    "that contains TownOfMagic.exe, or create mods/mclg/tests/local.toml "
    "(it is gitignored) with:\n"
    '    game_dir = "<path to the game folder>"'
)


@pytest.fixture(scope="session")
def snapshot() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return loaded


@pytest.fixture(scope="session")
def game_dir() -> Path:
    p = find_game_dir()
    if p is None:
        if os.environ.get("MCLG_REQUIRE_GAME") == "1":
            pytest.fail(NO_GAME_HELP, pytrace=False)
        pytest.skip(NO_GAME_HELP)
    return p
