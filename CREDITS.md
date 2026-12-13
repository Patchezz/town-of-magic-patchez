# Credits

This repository continues the work of other people. Please credit them first.

| Work | Original author | Link |
| --- | --- | --- |
| **Town of Magic** (the game) | **Deimus** | https://www.townofmagic.com , https://www.patreon.com/townofmagic |
| **MCLG mod**, "More Celica, Less Grinding" (original, for 0.77.002b) | **Fantasmic** | https://f95zone.to/threads/town-of-magic-more-celica-less-grinding-mod-0-77-002b-deimus.139846/ |
| **Town of Magic guide** (PDF, last edition 0.67.009) | **shadow** | Original PDF: https://attachments.f95zone.to/2023/12/3222779_Town_of_magic_guide_Ver_67_1_1.pdf (the guide's thread is not known) |
| **Carlito** (the font of the site and PDF; Calibri-compatible) | **Carlito Project Authors** (Lukasz Dziedzic, Google), SIL Open Font License 1.1 | https://github.com/googlefonts/carlito , licence: `walkthrough/static/fonts/OFL.txt` |

Names are taken from the game's own About text (Deimus), from the original MCLG files
(`MCLG Mod by Fantasmic`) and from the original guide ("Created by shadow").

## What Patchez changed

- **MCLG mod:** ported the mod to Town of Magic 0.77.5 and rewrote it as a patch file
  (`mods/mclg/game/zz_mclg_patch.rpy`). It no longer ships copies of the game's script files:
  it changes values after the game has defined them.
- **Guide:** updated shadow's guide for 0.77.5 (new content, checked against the game's
  code) and rebuilt it as a website and an A4 PDF with working links.
- Release tooling, tests and this repository layout.

All credit for the game, the original mod ideas and the original guide text belongs to the
authors above. If you are one of them and want something changed or removed, open an issue.
