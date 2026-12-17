# New game version (read when the game updates)
Read [game-developer.md](game-developer.md) first: this developer's updates can break or hide
things, so the report's section 0 (game health) is read before anything else.

1. `uv run tom-newversion --game <new game dir>/game --unrpyc <unrpyc checkout>
   [--game-version X]` (a stock unrpyc clone, v2.0.4; runs on 3.15 via `unrpyc_site/`): runs `tom-update` (data snapshot), then
   writes `work/newversion-<version>.md`: the rows added/changed/removed against the last
   snapshot, new enemies/locations/shops no guide page names yet, the build check, new
   achievements (added to `config/availability.yaml` with the tracer's verdict) and the MCLG
   targets re-read from the new scripts (`MISSING` = patch must change; it writes the new
   `game-<version>-targets.json`). It commits and releases nothing.
2. Write guide text for the report's gaps; review the "changes since" lists on the site.
3. MCLG: fix the patch for every `MISSING` target (the report also lists the enemy attacks the
   lust rule now hits: check they make sense), point `FIXTURE` in
   `mods/mclg/tests/conftest.py` at the new file, `tom-verify` with the game tier.
4. `uv run tom-release walkthrough mclg --game-version <new>`.

`uv run tom-trace [--apply] [--report]` tries to prove that scenes and achievements of
`config/availability.yaml` marked `unverified` cannot be missed, from `events.yaml` (entry
points, story stages, rival scenes; see its docstring). It is strict on purpose: it only
proves what is safe, so most entries stay `unverified`. `--report` writes
`work/trace-report.md`, the exact blockers per entry with file and line, as the reading
list for manual research; `--apply` writes only what is proven.
