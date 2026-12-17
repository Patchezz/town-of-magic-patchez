"""Annotated screenshots for the MCLG "how to find the switches" guide.

    uv run pytest mods -m game -k screens_render     # renders the raw pictures
    uv run tom-mclg-shots                            # circles/borders them

The game test leaves three screenshots in `work/`: the game menu with the MCLG
button (`shot-menu.png`), the same menu without it (`shot-menu-plain.png`) and the
mod's page (`last-menu-screenshot.png`). The button's box is not typed in: it is the
region where the first two differ, so the circle follows the button if the layout
changes. Output goes to `mods/mclg/docs/img/`.
"""

import argparse
import sys
lazy from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from townofmagic.paths import ROOT

WORK = ROOT / "work"
OUT = ROOT / "mods" / "mclg" / "docs" / "img"
RED = (235, 40, 40, 255)
SCALE = 2
BADGE_R = 16 * SCALE // 2 + 6
Box = tuple[int, int, int, int]


def button_box(with_button: Path, without: Path) -> Box:
    """Where the two pictures differ (the button), as (left, top, right, bottom)."""
    a = Image.open(with_button).convert("RGB")
    b = Image.open(without).convert("RGB")
    box = ImageChops.difference(a, b).getbbox()
    if box is None:
        msg = "the two menu screenshots are identical: no MCLG button was drawn"
        raise SystemExit(msg)
    return box


def badge(draw: ImageDraw.ImageDraw, at: tuple[int, int], number: int) -> None:
    """A red disc with a white step number, centred on `at`."""
    r = BADGE_R
    x, y = at
    draw.ellipse((x - r, y - r, x + r, y + r), fill=RED, outline=(255, 255, 255, 255))
    font = ImageFont.load_default(size=22 * SCALE // 2)
    draw.text((x, y), str(number), fill="white", font=font, anchor="mm")


def annotate(
    src: Path, dest: Path, box: Box, *, number: int, ellipse: bool, pad: int = 10
) -> None:
    """Draw a red circle (or border) around `box` plus a step badge; save to `dest`."""
    img = Image.open(src).convert("RGBA")
    img = img.resize((img.width * SCALE, img.height * SCALE), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(img)
    left, top, right, bottom = (v * SCALE for v in box)
    pad *= SCALE
    grow = (right - left) // 6 if ellipse else 0  # an ellipse needs more room
    shape = (
        max(left - pad - grow, 3),
        max(top - pad - grow // 2, 3),
        min(right + pad + grow, img.width - 3),
        min(bottom + pad + grow // 2, img.height - 3),
    )
    width = 4 * SCALE // 2 + 1
    if ellipse:
        draw.ellipse(shape, outline=RED, width=width)
    else:
        draw.rounded_rectangle(shape, radius=8 * SCALE, outline=RED, width=width)
    r = BADGE_R + 2
    badge(draw, (max(shape[0], r), max(shape[1], r)), number)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(dest, optimize=True)


def make(work: Path = WORK, out: Path = OUT) -> list[Path]:
    needed = ["shot-menu.png", "shot-menu-plain.png", "last-menu-screenshot.png"]
    missing = [n for n in needed if not (work / n).exists()]
    if missing:
        msg = f"missing {missing} in {work}: run the game tier's screens test first"
        raise SystemExit(msg)
    button = button_box(work / "shot-menu.png", work / "shot-menu-plain.png")
    page = Image.open(work / "last-menu-screenshot.png")
    # the list of switches: from under the intro text to above the bottom bar
    switches = (278, 175, page.width - 40, page.height - 25)
    done = [
        out / "step-1-menu-button.png",
        out / "step-2-switches.png",
    ]
    annotate(work / "shot-menu.png", done[0], button, number=1, ellipse=True)
    annotate(
        work / "last-menu-screenshot.png",
        done[1],
        switches,
        number=2,
        ellipse=False,
        pad=0,
    )
    return done


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    for path in make():
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
