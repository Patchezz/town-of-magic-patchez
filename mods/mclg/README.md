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

Each change below is a switch you can turn on and off in game (see "Switches").

- **More rewards:** coin, xp and sp rewards of 37 enemies are multiplied by 1.5, and so are the
  rewards of their colour variants (slime B and C, cyclopus B and C, ...), which reuse the same
  reward list.
- **More soul gems:** the soul gem drops of 9 enemies are raised (5 to 8, 10 to 15).
- **More treasure:** the "common" treasure weight is 4000 instead of 10000 (more silver and gold
  chests), in exploration and in the treasure list.
- **Extra outfits:** 11 new outfit items (Bra only, Demonic Bra only, Panties only, Demonic
  Panties, Topless, Bottomless, Braless, Commando, Nude, Barefoot, Speedster's Blessing), added
  to the inventory at the daily reset. Turning this off stops new ones; the ones you have stay.
- **Weaker Glace:** Glace's HP multiplier is 1.1 instead of 1.5 (Fantasmic did this on purpose, to
  make the fight easier).
- **Enemies climax faster:** every enemy attack that has an `activearousalinc` value (the arousal
  the *enemy* gains from its own lewd attack) gets twice that value. In 0.77.5 these are 22
  attacks of 17 enemies. It is a rule, not a list, so it follows game updates: `uv run tom-lust
  --game <decompiled game>` lists what it hits in any version.
- A credit line in the About screen (always on).

One change of the original port is not applied: see [UNPATCHED.md](UNPATCHED.md).

## Switches

Right-click (or Esc) to open the game menu and press **MCLG mod** at the top right. Click a change
to turn it on or off; it takes effect at once, is kept for every save, and "All on" / "All off"
are at the bottom. The mod's changes are remembered inside the save, so turning one off puts the
original values back exactly (it never divides). Enemies are rebuilt by the game at every battle
and the mod applies its changes again then.

## How it works

`init 999 python` records the mod's changes as tables and patches two functions' constants.
Three labels (`initialize_variables_enemies`, `initialize_variables_clothes`, `reset_day`) are
wrapped with `config.label_overrides`: the wrapper calls the real label, then applies the mod.
Every effect goes through one function, `mclg_sync_all`, which makes the game match the
switches; it keeps the original values in the save (`mclg_state`), forgets them for enemies the
game has just rebuilt, and is also run after loading a save and when a switch is pressed. The
button is added to the game's own menu from an interaction callback, so none of the game's
screens are copied.

## Testing

Two tiers, both in `mods/mclg/tests/`. The expected values are the committed checklist
`tests/fixtures/game-0.77.5-targets.json` (facts only: object, attribute, original value,
expected value).

1. **Static** (no game): `uv run pytest mods`.
   Parses the patch, checks every snapshot target is set to the expected value and that the
   patch touches nothing that is not in the snapshot. It also runs the patch's logic against a
   fake game: every switch on and off, enemies the game rebuilds, shared lists, odd data.
2. **Game** (local only, `-m game`): copies the clean game to a temp folder, adds the mod and
   `tests/zz_test_probe.rpy`, boots the game headless (about 15 s), reads the real in-game values,
   compares them, runs Ren'Py lint, and then drives the mod like a player would: every switch off,
   each one off, all on again; attacks that exist only in some game states (forced); the daily
   outfits; the game's own right-click menu with the MCLG button and its page; a real save. The
   game's saves and persistent file go to the sandbox, never to your real ones (the test checks
   that). A screenshot of the page is left in `work/last-menu-screenshot.png`. Point it at a **clean** game with the environment variable
   `TOM_GAME_DIR` (folder containing `TownOfMagic.exe`) or a gitignored
   `mods/mclg/tests/local.toml`:

   ```toml
   game_dir = "<path to the game folder>"
   ```

   `uv run pytest mods -m game`. Without a game it skips; set `MCLG_REQUIRE_GAME=1` to make
   a missing game an error instead (the maintainer runs it that way before every release).

### New game version

Run `uv run tom-newversion` (it does everything below), or by hand: decompile the new game's
scripts (`uv run tom-update` or `townofmagic.walkthrough.rpa` + unrpyc), then:

```
uv run python -m townofmagic.mclg.snapshot --game <decompiled game dir> \
    --from-snapshot mods/mclg/tests/fixtures/game-0.77.5-targets.json \
    --out mods/mclg/tests/fixtures/game-<new>-targets.json --game-version <new>
```

It keeps the expected values and re-reads the originals. Targets that were renamed or removed are
printed as `MISSING` and make `test_snapshot_has_no_missing_targets` fail with their names.
The targets that come from rules (colour variants, Glace, the lust attacks) are recomputed from
the new scripts every time; attacks that gained or lost the lust field are printed as
`LUST ADDED` / `LUST REMOVED` / `LUST CHANGED` (and listed in `tom-newversion`'s report).
Fix the patch, point `FIXTURE` in `tests/conftest.py` at the new file, and bump the version with
`uv run tom-release mclg --game-version <new>`.
