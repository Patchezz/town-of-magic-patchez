<!-- public contributor guide: safe to publish -->
# Town of Magic guide and mods: guide for contributors and AI agents

An illustrated walkthrough for the Ren'Py game *Town of Magic* (by Deimus), published as a
one-page website and an A4 PDF, plus the MCLG mod ("More Celica, Less Grinding"). Read this
first instead of exploring the repo. Personal notes go in `CLAUDE.local.md` (gitignored).

Credits are part of the project: the original PDF guide is by **shadow** (last edition
0.67.009), the MCLG mod by **Fantasmic**, the game by **Deimus**. Keep them in `CREDITS.md`,
the README header, the site footer and every release note.

## Setup
- Python 3.15 via [uv](https://docs.astral.sh/uv/): `uv sync`, then
  `uv run playwright install chromium` once (PDF and browser tests).
- Optional: `prek install` (or pre-commit) runs ruff on each commit.
- The game is never in this repo. For extraction and game tests point at your own copy:
  env `TOM_GAME_DIR`, or `mods/mclg/tests/local.toml` (gitignored) with `game_dir = "..."`.

## Commands
- `uv run tom-verify --quick`: ruff, format, mypy, pyrefly, default tests, build check (~7 s).
- `uv run tom-verify`: everything, incl. the site, pdf, package and game tiers, in parallel
  with one shared site+PDF build (~20 s). Run it once
  before you call a change done, and report its summary block as printed.
- `uv run tom-build [--no-pdf] [--check]`: site into `public/index.html` (+ PDF, ~7 s; releases use `--small-pdf`).
- Targeted tests: `uv run pytest -q -m site -k <name>`. Plain `pytest` skips the
  site/pdf/game markers.
- `uv run tom-newversion` (whole new-version flow), `uv run tom-trace` (missable proof).
- `uv run tom-update --game <dir>` / `tom-extract`: re-read game data into
  `walkthrough/data/generated/` (refuses a modded game folder unless `--allow-modded`).

## Where things are
| Change | Edit |
|---|---|
| Guide text | `walkthrough/content/<chapter>/*.yaml` (format: `walkthrough/docs/SCHEMA.md`, voice: `STYLE.md`) |
| Front matter, FAQ, missable list | `walkthrough/content/front/` |
| Enemies, lewd-attack explainer | `walkthrough/content/enemies/` (`e_*.yaml`, `b_*.yaml`, `lewd_attacks.yaml`) |
| Grouping, item sources, humanized conditions, minors, versions, missables | `walkthrough/config/*.yaml` |
| Page layout | `walkthrough/templates/` (`base.html` top bar/sidebar, `index.html` body, `_blocks.html` macros, `print.html` PDF) |
| Browser behaviour (search, version switch, scroll-spy) | `walkthrough/static/site.js`, `style.css`; fonts in `static/fonts/` (Carlito, OFL) |
| Build pipeline | `src/townofmagic/walkthrough/build.py` (+ `book.py`, `sources.py`, `enemies.py`, `attacks.py`, `achievements.py`, `changes.py`, `humanize.py`, `minors.py`) |
| YAML reading/writing | `src/townofmagic/walkthrough/yamlio.py` only (yamlrocks; never import it elsewhere) |
| Images, downloads section | `src/townofmagic/site/` (`images.py`, `downloads.py`, `build_site.py`) |
| PDF | `src/townofmagic/walkthrough/pdf.py` |
| Game extraction | `src/townofmagic/walkthrough/` (`extract.py`, `extract_images.py`, `rpa.py`, `gamedata.py`) |
| Releases, host settings | `src/townofmagic/release/`, `project.toml` (only `release_base_url` is host-specific) |
| MCLG mod | `mods/mclg/game/zz_mclg_patch.rpy` (switches, sync, menu button), `mod.toml`, `UNPATCHED.md`, `README.md` (switches, new game version steps), `tests/` |
| MCLG targets, lust-attack scanner | `src/townofmagic/mclg/snapshot.py`, `lust.py` (`uv run tom-lust --game <decompiled dir>`) |
| Tests | `walkthrough/tests/` (`test_site_browser.py` = Playwright; shared builds in `conftest.py`) |
| CI | `.github/workflows/tests.yml` (gate), `publish.yml` (releases + Pages, all-or-nothing) |

## Rules
- **Content:** no sexual content involving any character who looks underage, ever. The
  sprite ids of underage-looking forms are listed in `walkthrough/config/minor_forms.yaml`;
  `tom-build --check` fails if one appears next to lewd content. When in doubt, leave it out.
- **Mods are patch files** (late `init` blocks / overrides), never copies of game scripts.
  The repo holds no game scripts or archives, only guide images.
- **`since:`** in content means "not in the 0.67 guide" and is shown only for that baseline.
  Changes between real game versions come from data snapshots in
  `walkthrough/data/generated/versions/<version>/`.
- **Site:** one page (Ctrl+F finds everything), stable `#id` anchors, lazy WebP images,
  every `<img>` with width and height. **PDF:** A4 with working internal links, external
  links and bookmarks; it is built on Linux in CI, so check layout changes there too.
- **Python:** 3.15, ruff (line length 88, broad rules), mypy `--strict` and pyrefly (strict)
  both clean with no ignore comments, tests parallel with pytest-xdist.
- **Report honestly:** only quote test results from runs you actually did.

## Versions and releases
- Version format `<game version>-r<N>` per component (`walkthrough/version.toml`,
  `mods/mclg/mod.toml`); tags `walkthrough/v0.77.5-r1`, `mclg/v0.77.5-r1`. A broken
  release is fixed by bumping N. `pyproject.toml`'s version follows the walkthrough's game
  version (PEP 440 cannot hold per-component revisions).
- A component whose release would be identical to its last one (same files apart from the
  revision number; `release/fingerprint.py`, stored in the tag) is not released and not bumped;
  `--force` overrides, a new `--game-version` is always released.
- Work happens on a local `dev` branch. `main` gets exactly one commit per release,
  written by `uv run tom-release <components> [--bump | --game-version X]` (a snapshot
  of dev); it first runs `tom-verify` on the tree unless that tree already passed (`--skip-verify` to
  skip), so the push hook does not rerun the slow tests. Push `main` and the new tags together: `git push --atomic origin main <tags>`.
  `publish.yml` then tests, packages every tagged component, and creates their releases
  only if all of them succeeded (never one alone); Pages deploys once the repo is public.

## New game version (outline)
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
