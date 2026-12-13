# Roadmap

Ideas in rough priority order, each with the first small step and where it would live.
Nothing here is built yet unless it says so.

## Built
- `tom-newversion`: one command for a new game version (data diff, guide gaps, MCLG
  targets, report).
- `tom-trace`: tries to prove missable/exclusive status from the game data; `--report`
  lists what blocks the proof. Strict: most entries stay `unverified` (see its docstring).
- `tom-notes`: release text for GitHub and the f95 thread, from `changelog.yaml`.
- `tom-doctor`: checks this machine can build, test and update.

## 1. Spoiler-safe mode (reader feature)
A toggle in the top bar that collapses sexual-content-heavy scenes, endings and the
missable list behind "show" buttons, remembered in `localStorage`.
- First step: a `spoiler: true` flag on blocks in `content/**/*.yaml` (SCHEMA.md), rendered
  as `<details>` by `templates/_blocks.html`; no JavaScript needed for the default.
- Then: the top-bar switch in `static/site.js` setting a class on `<html>` that opens or
  closes all of them; PDF always prints everything open.
- Test: `walkthrough/tests/test_site.py` (flag renders) and `test_site_browser.py` (switch).

## 2. Progress checklist (reader feature)
Tick off achievements, scenes and quests; stored in `localStorage` only (no server).
- First step: stable ids exist already (`#id` anchors); add a checkbox per achievement row
  in the achievements chapter and a counter in the sidebar.
- Export/import the ticks as a small text string so progress moves between browsers.
- Keep it off the PDF and the offline copy's print layout.

## 3. Missable research (content)
17 scenes and 30 achievements are `unverified` in `config/availability.yaml`.
- `uv run tom-trace --report` lists, per entry, which scenes can skip it and which
  conditions the tool could not read, with file and line in the game scripts.
- Known extractor gaps: events started through dynamic calls (for example
  `masquerade_get_event()`), menu choices that close a branch, counters with
  thresholds above 1.

## 4. Fight write-ups (content)
Check the Saya, Graham, Kael and Citadel resident fight texts against `enemies.yaml`.
- First step: a `tom-check-fights` test comparing numbers in the guide text (HP, skills)
  with the extracted data.

## 5. Reuse for another game (engineering)
Most of the build is not specific to this game: the content schema, site and PDF build,
release and version flow, data diff. Specific to this game: `extract.py`, `gamedata.py`
and the content.
- First step: do not split yet. Write down which modules import `extract`/`gamedata`
  (only the update path) so the boundary is known.
- When a second game needs it: move the generic parts into one package, keep each game
  as content + an extraction adapter + `project.toml`.
