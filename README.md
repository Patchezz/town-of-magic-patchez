# Town of Magic: illustrated guide and MCLG mod

[![Guide release](https://img.shields.io/github/v/release/Patchezz/town-of-magic-patchez?filter=walkthrough/*&label=guide)](https://github.com/Patchezz/town-of-magic-patchez/releases)
[![MCLG release](https://img.shields.io/github/v/release/Patchezz/town-of-magic-patchez?filter=mclg/*&label=MCLG%20mod)](https://github.com/Patchezz/town-of-magic-patchez/releases)

An illustrated guide and a small mod for the game **Town of Magic** (by Deimus), updated for
game version **0.77.5**.

| I want to... | Go here |
| --- | --- |
| **Read the guide online** (one page, Ctrl+F searches everything) | [Guide website](https://patchezz.github.io/town-of-magic-patchez/) |
| **Read it as a PDF** or **offline** | [Releases](https://github.com/Patchezz/town-of-magic-patchez/releases): `TownOfMagic-Walkthrough-...pdf` / `.zip` |
| **Get the MCLG mod** (More Celica, Less Grinding) | [Releases](https://github.com/Patchezz/town-of-magic-patchez/releases): `TownOfMagic-MCLG-...zip`, install steps in [mods/mclg](mods/mclg/README.md) |
| **Report a mistake or a bug** | [Open an issue](https://github.com/Patchezz/town-of-magic-patchez/issues/new/choose) |

Versions look like `0.77.5-r2`: the game version, then a revision number that goes up whenever
a release is fixed. The badges above always show the latest of each.

## The guide

Chapters for items, locations, places, quests, characters, enemies and achievements, with
pictures, drop lists and relationship walkthroughs. Everything links to everything else.
A "Highlight changes since" switch in the top bar marks what is new compared with an older
game version. The PDF is A4 with working links and bookmarks.

## The MCLG mod

Less grinding: more coins, xp and sp from enemies, better treasure chests,
and 11 extra outfit items. It is a single patch file (`zz_mclg_patch.rpy`), so no game files
are copied, and you remove it by deleting that file.

It is designed and tested for **Town of Magic 0.77.5 on a clean game, and for this mod
alone**. Other mods that touch the same enemies, items or daily reset may conflict, and no
combination with other mods has been tested. Full details: [mods/mclg/README.md](mods/mclg/README.md).

## Credits

- Game: **Deimus** ([Town of Magic](https://www.townofmagic.com)).
- MCLG mod: original by **Fantasmic** ([thread](https://f95zone.to/threads/town-of-magic-more-celica-less-grinding-mod-0-77-002b-deimus.139846/)).
- Guide: original PDF by **shadow** (last edition 0.67.009, [PDF](https://attachments.f95zone.to/2023/12/3222779_Town_of_magic_guide_Ver_67_1_1.pdf)).
- Updated for 0.77.5 by **Patchez**. Details in [CREDITS.md](CREDITS.md). If you are one of
  the original authors and want something changed or removed, open an issue.

## For contributors and maintainers

<details>
<summary>Build, test and release</summary>

Needs [uv](https://docs.astral.sh/uv/) (Python 3.15). Contributor guide and repo map:
[CLAUDE.md](CLAUDE.md). Guide text is YAML under `walkthrough/content/`
(see [walkthrough/README.md](walkthrough/README.md)).

```
uv run tom-build                              # guide + Downloads page + PDF into public/
uv run tom-build --check                      # validate content and links only
uv run tom-build --no-pdf                     # skip the PDF (no browser needed)
uv run playwright install chromium            # once, for the PDF
uv run tom-pdf                                # only the PDF (after tom-build --no-pdf)
uv run pytest                                 # quick tests (no game, no browser)
uv run pytest -m pdf                          # builds the PDF, checks its links
uv run pytest -m site                         # opens every page at 1366x768, checks anchors
uv run pytest -m game                         # boots the real game (needs its folder)
uv run tom-verify                             # everything in parallel (~20 s)
```

Tests run in parallel (pytest-xdist). The site, the PDF and the loaded guide data are built
once per run and shared by all workers. mypy (`--strict`) and pyrefly (strict preset) must
pass; the stub of the untyped PyMuPDF lives in `typings/`. Game tests run locally only (the
game is not redistributed); see [mods/mclg/README.md](mods/mclg/README.md).

Day-to-day work happens on a local `dev` branch. Each release becomes exactly one commit on
`main` (a snapshot of `dev`):

```
uv run tom-release walkthrough mclg --bump   # new revisions, one release commit, tags
uv run tom-package mclg                      # optional local zip: dist/TownOfMagic-MCLG-<version>.zip
git push --atomic origin main <tags>         # publish: all components released together, or none
```

Host settings (GitHub / GitLab / Codeberg) live in `project.toml` only.

</details>
