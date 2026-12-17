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
| Game health check (hidden or machine-built code, vanished labels) | `src/townofmagic/walkthrough/gamecheck.py` (`uv run tom-gamecheck`), test `walkthrough/tests/test_gamecheck.py` |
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

## Task guides (read only the one you need)
| You are... | Read |
|---|---|
| updating for a new game version | `docs/agents/new-game-version.md` (and the next row, first) |
| touching a mod, a game update, or anything that reads game scripts | `docs/agents/game-developer.md` |
| bumping a version, tagging, releasing | `docs/agents/releases.md` |

The game is in active development and its updates have broken earlier mods before: treat
every new version as untrusted until `tom-newversion`'s section 0 (game health) is clean.

