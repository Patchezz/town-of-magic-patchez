# MCLG mod for Town of Magic 0.77.5

"More Celica, Less Grinding" (MCLG), original mod by **Fantasmic** ([original thread](https://f95zone.to/threads/town-of-magic-more-celica-less-grinding-mod-0-77-002b-deimus.139846/)). Ported to 0.77.5 as a patch file by **Patchez**.
Game by **Deimus**. See [../../CREDITS.md](../../CREDITS.md).

## Compatibility

Designed and tested only for Town of Magic **0.77.5** on a **clean** game, and for this mod
alone. Other mods that change the same enemies, items, or the daily reset may conflict; no
combination with other mods has been tested.

## Install

1. Use a clean Town of Magic **0.77.5** (remove any older full-copy MCLG files from `game/`).
2. Unzip the release into the game's main folder (the one with `TownOfMagic.exe`) so that `game/zz_mclg_patch.rpy` and
   `game/images/ICON/attire_*.png` end up inside the game's own `game/` folder.
3. Start the game. To remove the mod, delete `game/zz_mclg_patch.rpy` (and its `.rpyc`).

The patch has no copies of the game's scripts. If a game update renames something it needs, that
part is skipped and a line starting with `MCLG:` is written to `log.txt`.

## What it changes

- Coin, xp and sp rewards of 37 enemies are multiplied by 1.5; the soul gem drops of 9 of them
  are raised (5 to 8, 10 to 15).
- Treasure rarity weights: the "common" weight is 4000 instead of 10000 (more silver and gold
  chests), in exploration and in the treasure list.
- 11 new outfit items (Bra only, Demonic Bra only, Panties only, Demonic Panties, Topless,
  Bottomless, Braless, Commando, Nude, Barefoot, Speedster's Blessing), added to the inventory at
  the daily reset.
- A credit line in the About screen.

One change of the original port is not applied: see [UNPATCHED.md](UNPATCHED.md).

## How it works

`init 999 python` sets values after the game defined them and patches two functions' constants.
Three labels (`initialize_variables_enemies`, `initialize_variables_clothes`, `reset_day`) are
wrapped with `config.label_overrides`: the wrapper calls the real label, then applies the mod.

## Testing

Two tiers, both in `mods/mclg/tests/`. The expected values are the committed checklist
`tests/fixtures/game-0.77.5-targets.json` (facts only: object, attribute, original value,
expected value).

1. **Static** (no game): `uv run pytest mods`.
   Parses the patch, checks every snapshot target is set to the expected value and that the
   patch touches nothing that is not in the snapshot.
2. **Game** (local only, `-m game`): copies the clean game to a temp folder, adds the mod and
   `tests/zz_test_probe.rpy`, boots the game headless (about 15 s), reads the real in-game values,
   compares them, and runs Ren'Py lint. Point it at a **clean** game with the environment variable
   `TOM_GAME_DIR` (folder containing `TownOfMagic.exe`) or a gitignored
   `mods/mclg/tests/local.toml`:

   ```toml
   game_dir = "<path to the game folder>"
   ```

   `uv run pytest mods -m game`. Without a game it skips; set `MCLG_REQUIRE_GAME=1` to make
   a missing game an error instead (the maintainer runs it that way before every release).

### New game version

Decompile the new game's scripts (`uv run tom-update` or `townofmagic.walkthrough.rpa` + unrpyc), then:

```
uv run python -m townofmagic.mclg.snapshot --game <decompiled game dir> \
    --from-snapshot mods/mclg/tests/fixtures/game-0.77.5-targets.json \
    --out mods/mclg/tests/fixtures/game-<new>-targets.json --game-version <new>
```

It keeps the expected values and re-reads the originals. Targets that were renamed or removed are
printed as `MISSING` and make `test_snapshot_has_no_missing_targets` fail with their names.
Fix the patch, point `FIXTURE` in `tests/conftest.py` at the new file, and bump the version with
`uv run tom-release mclg --game-version <new>`.
