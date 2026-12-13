# Town of Magic guide

A continuation of shadow's PDF guide (last edition 0.67.009, [original PDF](https://attachments.f95zone.to/2023/12/3222779_Town_of_magic_guide_Ver_67_1_1.pdf)), updated for **Town of Magic 0.77.5**.
The guide is written as YAML files and built into a website that looks like the PDF:
chapters, pictures, drop lists and relationship walkthroughs. Everything links to everything else.

Build with `uv run tom-build` from the repository root, then open **`public/index.html`**
in a browser. `public/print.html` holds the whole guide on one page.
To get a PDF, open that page and use your browser's Print → Save as PDF, or run
`uv run tom-pdf` (needs `uv run playwright install chromium`); `tom-build` already builds it into `public/` unless you pass `--no-pdf`.

## Folder layout

```
content/            the guide text, one YAML file per section  <- this is what you edit
  book.yaml         title, intro, chapter order
  front/ items/ locations/ places/ quests/ characters/ story_characters/ enemies/
data/generated/     facts read from the game code (drop tables, prices, recipes, enemy
                    elements, event triggers, fortune-teller hints). Regenerated per version
assets/             pictures: game icons/maps/sprites + pictures from the old PDF
templates/ static/  page layout and style
(code lives in src/townofmagic/walkthrough: extract, extract_images, update, build, pdf)
docs/               SCHEMA.md (file format), STYLE.md (how to write), RESEARCH.md (finding facts)
```

## Editing

1. Change or add a file under `content/` (see `docs/SCHEMA.md`; copy a similar section).
2. Link anything with `[[id]]`, e.g. `[[l_forest]]`, `[[i_magic_beans|the beans]]`, `[[e_ghost]]`.
3. `uv run tom-build --check` reports typos in ids, missing pictures and bad YAML.
4. `uv run tom-build` rebuilds `public/` (run from the repository root).

Drop lists, shop prices, recipes, fusions and enemy weaknesses use `auto:` blocks. They are
filled in from the game data, so they stay correct when the game updates.

## When a new game version comes out

```
uv run tom-update --game-version <version> --game "<game folder>/game" --unrpyc <unrpyc checkout>
uv run tom-build --check
```

This re-reads the game's code and pictures. Auto tables update by themselves. `--check` lists
links to anything the new version renamed or removed. For new content: look at
`data/generated/events.yaml` (every scene: where and when it triggers, what it changes) and
`fortune_hints.yaml` (the developer's own relationship hints). Write the new steps, set
`game_version`/`game_series` in `content/book.yaml`, and mark new parts with `since:`.

## Older versions for the "Highlight changes since" switch

Download an official build from the developer's itch.io page, unpack it into a new empty
folder (never run it), then read it with our own tools:

```
uv run python -m townofmagic.walkthrough.rpa <game>/game/scripts.rpa <work> --ext .rpyc
python -E -s <unrpyc checkout>/unrpyc.py -c <work>      # decompile (Python 3.12 for unrpyc)
uv run tom-extract --src <work> --snapshot-only         # data/generated/versions/<version>/
```

Every snapshot becomes a button in the top bar (except the current version's). Put a label
(for example "DEV build") in `config/versions.yaml`.

Requires Python 3.15 (see `pyproject.toml`).
