# Content format (content/**/*.yaml)

The guide is written as YAML files under `content/`. Each file holds **one section**,
which is one heading in the guide (a location, a character, a quest, a shop, an FAQ page...).
`uv run tom-build` turns them into the website. `uv run tom-build --check` validates
everything (bad YAML, unknown links, missing pictures, duplicate ids) without writing files.

The chapter order and titles live in `content/book.yaml`.

## A section

```yaml
id: l_forest                 # unique. Use the game's own id when there is one (see "Ids")
chapter: locations           # one of the chapter ids in content/book.yaml
order: 10                    # position inside the chapter (sorts ascending)
group: Bosses                # optional sub-heading; consecutive sections with the same group are shown under it
title: Deepwood forest       # shown as the centered heading
subtitle: (Ghost girl)       # optional, shown small next to the title
image: pdf:p040_4            # optional picture above the title (or `images: [a, b]`)
since: "0.77"                # set ONLY if the whole section is not in the 0.67 guide. Shown (as "not in the 0.67 guide") only when the reader picks the 0.67 guide baseline in the top bar's "Highlight changes since" switch. `since:` also works on blocks and on list/level/qa/row entries.
aliases: [e_nel]             # optional extra ids that should link to this section
blocks:                      # the body, top to bottom
  - heading: How to unlock
    text: |
      Markdown text. Links: [[l_eastgate]] or [[l_eastgate|Main Eastern Gate]].
```

## Blocks

Every block may have `heading:` (centered, like the PDF's "Drop list" / "Events" labels),
`since: "0.77"` (marks the block as new) and `image:` / `images:`. Then one of:

| key | what it is | example |
|---|---|---|
| `text` | markdown paragraph(s) | `text: Go to the guild…` |
| `list` | the PDF's "-" bullet list. Items are strings or `{text: …, since: "0.77"}` | events of a location |
| `levels` | relationship walkthrough rows | `- {range: "1 – 1.9", text: "…"}` (also `since`) |
| `steps` | numbered steps; strings or `{text, image, since}` | special quests |
| `qa` | question/answer pairs | `- {q: "…?", a: "…"}` (FAQ) |
| `items` | icon + text rows like the PDF's Clothes/Equipment tables | `- {item: i_witchtop, text: "Arcane +10, …"}` (`name:`/`icon:` to override) |
| `table` | free table | `{columns: [A, B], rows: [[a1, b1]]}` |
| `note` | highlighted remark | `note: Be careful…` |
| `auto` | a table generated from the game files (see below) | `auto: drops` |

### `auto` blocks (filled from data/generated, never typed by hand)

| auto | options | shows |
|---|---|---|
| `drops` | `of: l_x` (default: section id) | the 3-chest drop list of a location |
| `shop` | `shop: tailor_shop`, `notes: {i_x: "text"}`, `only: [...]`, `hide: [...]` | items with icon and price (+ tailor materials) |
| `enemy` | `of: e_x` or `of: [e_x_A, e_x_B]` | Type, Best and Worst spells (computed from the element chart), Location |
| `item_grid` | `types: [Spell Book, Book]` or `items: [...]` | icon grid like the PDF's item list pages |
| `drop_index` | `types: [...]` or `items: [...]`, `notes: {i_x: "…"}` | "Item: where it drops / is sold / is fused" lines |
| `sources` | `of: i_x` | where one item comes from |
| `recipes` | | all alchemy recipes |
| `fusions` | | all Morden's Lab fusions |
| `spells` | | all spell books with element/power/MP |
| `element_chart` | | the element damage chart |

Shop names for `shop:`: alchemy_shop, bakery_shop, clothing_shop (= Accessories and Equipment),
eleth_shop, eleth_faylen_shop, grocery_shop, lucina_shop, magic_shop, pawn_shop, tailor_shop, wagon_shop.

## Ids

Use the game's ids so that links and auto blocks work, and so the next version can be
re-extracted without breaking anything:

* items `i_…`, locations `l_…`, map areas `w_…`, characters and enemies `e_…`. Look them up in
  `data/generated/items.yaml`, `locations.yaml`, `enemies.yaml`, `characters.yaml`.
  Relationship characters use the enemy id: Nel = `e_ghost`, Violet = `e_slimegirl`,
  Capt. Ceres = `e_pirate`, Glace = `e_icearmor`, Lily = `e_fairy`, Kimiko = `e_kitsune`, …
* Sections without a game id use a readable id: `faq`, `tips`, `q_dark_nova`, `clothes`, …

`[[id]]` links work for **every** game item: the link goes to the item's row in the item
chapters or, for items no section describes, to its card in "More items". Places and enemies
without a section are named but not linked (`tom-build --check` counts them). The link text
defaults to the section title or game name, so write `[[i_magic_beans|the beans]]` when you
need other words.

## Pictures

| reference | picture |
|---|---|
| `pdf:p101_1` | picture from the old PDF. `assets/pdf/index.yaml` lists them, `assets/pdf/pages/p101.png` shows the page |
| `char:ghost` | game sprite (full body). Files in `assets/char/` |
| `chibi:ghost` | small portrait. Files `assets/game/GUI/chibi_*.png` |
| `map:l_forest` | the location's world-map tile |
| `icon:i_witchtop` | an item's icon |
| `game:GUI/fire.png` | any file under `assets/game/` |

## Automatic blocks (`- auto: <kind>`)

`item_catalog` ("More items": every item no other section describes, grouped by main source,
with all its sources) and `achievements` (one card per achievement: icon, name, hidden tag,
description, unlock condition) are generated from `data/generated/`. There are no appendix
chapters: find anything with the top-bar search (built from every section, item and
achievement name into `static/search_index.json`); the PDF ends with a names-only A-Z index.
Enemy attacks are listed per enemy; sexual attacks carry a **lewd attack** tag and are not
counted as scenes. `walkthrough/config/enemy_groups.yaml` lists the enemies that are not
fought and why. `chibi:<name>` pictures use the full standing picture when the game has one.

### Item sources

Every item row (`items:` blocks) and every `drop_index` line ends with the item's complete
list of sources, read from the game data: shops (name, price, conditions), treasure chests,
enemy drops, alchemy and fusion recipes, event rewards, starting items. Facts the script scan
cannot see go in `config/item_sources.yaml`. The first kind in that order is the item's
*main* source, which groups the cards of "More items"; "Other (no source found)" holds the
rest, and `tom-build --check` prints how many there are and the first 20 names.

### Pictures of underage-looking characters

`config/minor_forms.yaml` lists the sprites (and `*child` / `*teen` patterns) of characters
who are or look young. Their pictures may only appear in sections of the allowed chapters and
never in a section with lewd content (an enemy with lewd attacks, or `lewd: true` on the
section). `tom-build --check` fails if one does.
