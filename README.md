# Town of Magic: walkthrough and MCLG mod

> **Credits.** Game: **Deimus** (Town of Magic). MCLG mod ("More Celica, Less Grinding"): original by **Fantasmic** ([thread](https://f95zone.to/threads/town-of-magic-more-celica-less-grinding-mod-0-77-002b-deimus.139846/)).
> Guide: original PDF by **shadow** (last edition 0.67.009, [PDF](https://attachments.f95zone.to/2023/12/3222779_Town_of_magic_guide_Ver_67_1_1.pdf)).
> Updated for 0.77.5 by **Patchez**. Details in [CREDITS.md](CREDITS.md).

| Part | What it is | Version |
| --- | --- | --- |
| [Walkthrough](walkthrough/) | Illustrated guide as a website and an A4 PDF with working links | see `walkthrough/version.toml` |
| [MCLG mod](mods/mclg/) | MCLG for 0.77.5 as one patch file (no game files copied) | see `mods/mclg/mod.toml` |

Versions look like `0.77.5-r2`: the game version, then a revision that goes up whenever a
release is fixed. Downloads are on the Releases page, tagged `walkthrough/v0.77.5-r1` and
`mclg/v0.77.5-r1`. Read the guide online on the project's GitHub Pages site.

## What Patchez changed

- Ported the MCLG mod to 0.77.5 as a patch file (`zz_mclg_patch.rpy`).
- Updated and rebuilt the guide for 0.77.5.

## Build the site and run the tests

Needs [uv](https://docs.astral.sh/uv/) (Python 3.15).

```
uv run tom-build                              # guide + Downloads page + PDF into public/
uv run tom-build --check                      # validate content and links only
uv run tom-build --no-pdf                     # skip the PDF (no browser needed)
uv run playwright install chromium            # once, for the PDF
uv run tom-pdf                                # only the PDF (after tom-build --no-pdf)
uv run pytest                                  # quick tests (no game, no browser)
uv run pytest -m pdf                           # builds the PDF, checks its links
uv run pytest -m site                          # opens every page at 1366x768, checks anchors
uv run pytest -m game                          # boots the real game (needs its folder)
uv run mypy                                    # strict type check (src and tests)
uv run pyrefly check                           # second strict type check
```

Tests run in parallel (pytest-xdist, `-n auto` capped at 6 workers, set in `pyproject.toml`).
The site, the PDF and the loaded guide data are built once per run and shared by all
workers (a file lock in `walkthrough/tests/conftest.py`); each worker keeps one Chromium
and opens a fresh page per test. mypy (`--strict`) and pyrefly (strict preset) both run
on every commit and must pass; the stub of the untyped PyMuPDF lives in `typings/`.

Tests that need the game or a browser are described in [mods/mclg/README.md](mods/mclg/README.md);
the game tests run locally only (the game is not redistributed).

## Releasing (maintainer)

Day-to-day work happens on a local `dev` branch. Each release becomes exactly one commit
on `main` (a snapshot of `dev`), so the public history is one commit per update.

```
uv run tom-release walkthrough mclg --bump   # new revisions, one release commit, tags
uv run tom-package mclg                      # optional local zip: dist/TownOfMagic-MCLG-<version>.zip
git push --atomic origin main <tags>         # publish: all components released together, or none
```

Host settings (GitHub / GitLab / Codeberg) live in `project.toml` only.
