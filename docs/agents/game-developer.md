# The game's developer (read before touching a new game version or a mod)

Town of Magic is still in active development. Earlier updates changed or renamed things
that mods depended on, and the maintainers expect that to continue, including changes
that make the scripts harder to read (scripts shipped only compiled, names that are
renamed or machine-made, code assembled at run time). Nothing here is a judgement of
the game or its author; it is the working assumption that keeps mods from silently
breaking.

## What follows from it
- **Never trust a new version.** `uv run tom-newversion` starts its report with section 0,
  a health check (`src/townofmagic/walkthrough/gamecheck.py`). A `BAD` line there means
  stop and find out why before editing the guide or the mod.
- **Mods are small patches that fail soft.** They touch the least possible, skip what is
  gone and write a `MCLG:` line to `log.txt`; they never copy the game's scripts. A
  mod must never crash the game because something it needs was renamed.
- **Every claim about a game version is read from that version's files**, never
  from memory of an older one. Values in a mod and in the guide come from
  `walkthrough/data/generated/versions/<version>/`.
- **Each mod change is a switch** a player can turn off in game, so a broken change can
  be turned off without removing the mod.
- **Reading only.** The health check and the extractors describe what is in the files.
  They never remove or bypass any protection, licence or paywall check.

## The health check (modular on purpose)
`gamecheck.py` is a registry of small independent checks (`decompile`, `dynamic_code`,
`odd_names`, `labels_kept`, `scripts_rewritten`, `game_folder`). Each takes the scan and
returns findings (`info`, `warn`, `bad`).
- Add a check: a function `def my_check(scan: Scan) -> list[Finding]` with the `@check`
  decorator, plus a test in `walkthrough/tests/test_gamecheck.py`.
- Remove one: delete the function. Tune one: the `LIMITS` table.
- Run alone: `uv run tom-gamecheck --scripts <decompiled dir> --game <game dir> --only <name>`.
- Each version's profile (names, counts, sizes, no script text) is saved as
  `walkthrough/data/generated/versions/<version>/gamecheck.json`; the next version is
  compared with it. A `--version` run rewrites that file, so run it on a clean game folder.
- If a check cries wolf on a legitimate change, fix the check or its limit and say so in
  the commit; do not silence it for one version.
