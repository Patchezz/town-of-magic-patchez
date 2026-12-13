"""Collect the pictures used by the guide.

    uv run python -m townofmagic.walkthrough.extract_images \\
        --game "path/to/Town_of_Magic-pc/game" [--pdf old_guide.pdf]

Writes into walkthrough/assets/ (copied into the site at build time):
    game/ICON/*.png        item icons            -> image: icon:i_magic_beans
    game/MAP/*.png         world-map tiles       -> image: map:l_forest
    game/GUI/chibi_*.png   small portraits       -> image: chibi:ghost
    game/GUI/*.png         elements, achievements, coin
    game/EVENT/*chest.png  treasure chests
    char/<name>.png        the full standing picture of a character or enemy, composed
                           like the game does it (see `compose`)   -> image: char:ghost
    pdf/pNNN_K.png         pictures from the original PDF guide    -> image: pdf:p101_1
    pdf/pages/pNNN.png     low-res render of each PDF page (reference only)

Standing pictures are layered in the game. The base file only holds the shadow; the
body (with the default outfit), the bra/breasts and the face (eyes, mouth) are separate
files. The default appearance is: base, bra, breasts, panties layer, then the face
with the default expression on top (`get_enemy_clothes_urlist` in animations.rpy).
Celica is the exception: she is stacked from separate head, hair, face and clothes
files (`COMPOSED_BY_RECIPE`). After composing, every character whose head is a separate
layer is checked with `is_headless` (the top quarter must have grown compared with the
base body); `game_assets` prints and returns the ones that fail.
"""

import argparse
import io
import re
from pathlib import Path

from PIL import Image

from townofmagic.paths import GENERATED, GUIDE
from townofmagic.walkthrough import yamlio
from townofmagic.walkthrough.rpa import read_index, read_member

WANT = re.compile(
    r"^images/(ICON/.*\.png"
    r"|MAP/(?!.*_(outline|lights?|lightglow|glow\d?)\.png).*\.png"
    r"|GUI/(chibi_.*|ach_.*|fire|ice|wind|earth|electric|water|dark|light|coin)\.png"
    r"|EVENT/(common|silver|gold|dark|mimic)chest\.png)$"
)
CHAR_FILE = re.compile(r"^images/CHAR/([^/]+)/([a-z0-9_]+)-(\d+)-(\d+)-(\d+)\.png$")

# Celica is not drawn from one body file: the game stacks the headless body, the head,
# the face, the hair and the clothes (`image_add_composite` in animations.rpy, levels in
# `get_celica_*_strlevel`). This is her standing picture in the witch outfit, bottom
# layer first, in the game's own order (hair behind her, clothes, head, face, front
# hair, hat, boots, arms).
COMPOSED_BY_RECIPE: dict[str, tuple[str, ...]] = {
    "celica": (
        "celica_headforwardhair_normalb",
        "celica_headforward_witchb",
        "celica_top_witch",
        "celica_bottom_witch",
        "celica_headforward",
        "celica_face_normal",
        "celica_headforwardhair_normal",
        "celica_headforward_witch",
        "celica_feet_witch",
        "celica_arms_down",
    )
}
# Characters whose head is a separate layer file (`<who>_head*` or `<who>_hair*`):
# a picture composed without one of them is headless.
HEAD_LAYER = re.compile(r"^(?P<who>[a-z0-9]+)_(head|hair)")

type Layers = dict[str, Image.Image]
"""layer file stem (e.g. `liam_face_normal`) -> first animation frame"""


def first_frame(data: bytes, w: int, h: int) -> Image.Image:
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    return im.crop((0, 0, min(w, im.width), min(h, im.height)))


PARTS = ("normalbra", "breasts", "normalpanties")
MOODS = ("normal", "bright", "merry", "calm", "mind", "adore")  # default face first


def is_wanted(who: str, stem: str) -> bool:
    """Is `stem` the body, a resting face, or an underwear layer of `who`?"""
    if stem == who or stem in COMPOSED_BY_RECIPE.get(who, ()):
        return True
    if who in COMPOSED_BY_RECIPE:
        return False
    prefix = f"{who}_face_"
    if not stem.startswith(prefix):
        return False
    rest = stem.removeprefix(prefix)
    for part in PARTS:
        rest = rest.removesuffix(f"_{part}")
    return "_" not in rest  # drops _talk, _gloweyes, _back variants and the like


def default_mood(who: str, layers: Layers) -> str | None:
    """The resting face the game shows first: `normal`, else the first mood found."""
    moods = sorted(
        {
            stem.removeprefix(f"{who}_face_").split("_")[0]
            for stem in layers
            if stem.startswith(f"{who}_face_")
        }
    )
    return next((m for m in MOODS if m in moods), moods[0] if moods else None)


def layer_names(who: str, props: set[str], mood: str | None = "normal") -> list[str]:
    """File stems of the default appearance of `who`, bottom layer first."""
    face = f"{who}_face_{mood}"
    prefix = face if "hasface" in props else who
    names = []
    if "hasbra" in props:
        names.append(f"{prefix}_normalbra")
    if "hasbreasts" in props and "hasbra" not in props:
        names.append(f"{prefix}_breasts")
    if "haspanties" in props:
        names.append(f"{prefix}_normalpanties")
    if "hasface" in props:
        names.append(face)
    return names


def compose_canvas(who: str, layers: Layers, props: set[str]) -> Image.Image | None:
    """The default standing picture of `who` on the full canvas of its layer files."""
    base = layers.get(who)
    if base is None:
        return None
    im = base.copy()
    names = COMPOSED_BY_RECIPE.get(who) or layer_names(
        who, props, default_mood(who, layers)
    )
    for name in names:
        layer = layers.get(name)
        if layer is not None and layer.size == im.size:
            im.alpha_composite(layer)
    return im


def compose(who: str, layers: Layers, props: set[str]) -> Image.Image | None:
    """The default standing picture of `who`, cropped to its content."""
    im = compose_canvas(who, layers, props)
    box = im.getbbox() if im else None
    return im.crop(box) if im and box else None


def opaque_pixels(im: Image.Image, top: int, bottom: int) -> int:
    """Number of visible pixels of `im` between the rows `top` and `bottom`."""
    band = im.crop((0, top, im.width, bottom)).getchannel("A")
    return band.point(lambda v: 255 if v > 8 else 0).histogram()[255]


def is_headless(base: Image.Image, composed: Image.Image) -> bool:
    """Did composing add nothing to the top quarter of the picture?

    `composed` is the finished picture on the full canvas, `base` the body file alone.
    A figure whose head is a separate layer, composed without it, has the same (almost
    empty) top quarter as its base body.
    """
    box = composed.getbbox()
    if box is None:
        return True
    top, bottom = box[1], box[3]
    edge = top + (bottom - top) // 4
    return opaque_pixels(composed, top, edge) <= opaque_pixels(base, top, edge) * 1.05


def sprite_properties() -> dict[str, set[str]]:
    """sprite name -> game properties of the first enemy that uses it."""
    path = GENERATED / "enemies.yaml"
    if not path.is_file():
        return {}
    enemies = yamlio.load_file(path) or {}
    out: dict[str, set[str]] = {}
    for e in enemies.values():
        sprite = e.get("sprite")
        if sprite:
            out.setdefault(sprite, set()).update(e.get("properties", []))
    return out


def collect_layers(game: Path, out: Path) -> tuple[dict[str, Layers], set[str]]:
    """Copy the plain assets to `out/game`.

    Returns the layers of each character and the characters whose head is a separate
    layer file (`HEAD_LAYER`).
    """
    chars: dict[str, Layers] = {}
    headed: set[str] = set()
    for arc in sorted(game.glob("images*.rpa")):
        with arc.open("rb") as f:
            for name, entry in read_index(arc).items():
                m = CHAR_FILE.match(name)
                if m:
                    who, stem = m.group(1), m.group(2)
                    if (h := HEAD_LAYER.match(stem)) and h["who"] == who:
                        headed.add(who)
                    if is_wanted(who, stem):
                        data = read_member(f, entry)
                        chars.setdefault(who, {})[stem] = first_frame(
                            data, int(m.group(3)), int(m.group(4))
                        )
                elif WANT.match(name):
                    dest = out / "game" / name.removeprefix("images/")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(read_member(f, entry))
    return chars, headed


def game_assets(game: Path, out: Path) -> list[str]:
    """Write the standing pictures; returns the headless ones (should be empty)."""
    chars, headed = collect_layers(game, out)
    props = sprite_properties()
    char_dir = out / "char"
    char_dir.mkdir(parents=True, exist_ok=True)
    for old in char_dir.glob("*.png"):
        old.unlink()
    n = 0
    headless: list[str] = []
    for who, layers in sorted(chars.items()):
        canvas = compose_canvas(who, layers, props.get(who, set()))
        if canvas is None or (box := canvas.getbbox()) is None:
            continue
        if who in headed and is_headless(layers[who], canvas):
            headless.append(who)
        canvas.crop(box).save(char_dir / f"{who}.png")
        n += 1
    total = sum(1 for _ in (out / "game").rglob("*.png"))
    print(f"game assets: {total} files, {n} standing pictures")
    if headless:
        print("HEADLESS pictures (head layer missing):", ", ".join(headless))
    return headless


def pdf_assets(pdf: Path, out: Path) -> None:
    import pymupdf  # noqa: PLC0415 - only needed for the one-off import of an old PDF

    doc = pymupdf.open(pdf)
    (out / "pdf" / "pages").mkdir(parents=True, exist_ok=True)
    index = []
    for pno, page in enumerate(doc.pages(), 1):
        page.get_pixmap(dpi=50).save(out / "pdf" / "pages" / f"p{pno:03d}.png")
        for k, img in enumerate(page.get_images(full=True), 1):
            pix = pymupdf.Pixmap(doc, img[0])
            if pix.n - pix.alpha >= 4:
                pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
            if img[1]:  # soft mask -> transparency
                try:
                    base = pymupdf.Pixmap(pix, 0) if pix.alpha else pix
                    pix = pymupdf.Pixmap(base, pymupdf.Pixmap(doc, img[1]))
                except (RuntimeError, ValueError) as e:
                    print(f"  ! p{pno}_{k}: could not apply transparency ({e})")
            pix.save(out / "pdf" / f"p{pno:03d}_{k}.png")
            rects = page.get_image_rects(img[0])
            r = rects[0] if rects else None
            index.append(
                {
                    "id": f"p{pno:03d}_{k}",
                    "page": pno,
                    "w": pix.width,
                    "h": pix.height,
                    "top": round(r.y0) if r else None,
                    "left": round(r.x0) if r else None,
                }
            )
    header = (
        "# pictures from the original PDF; top/left = position on the page (points)\n"
    )
    (out / "pdf" / "index.yaml").write_text(
        header + yamlio.dump_yaml(index), encoding="utf-8"
    )
    print(f"pdf images: {len(index)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", type=Path, help="the game's game/ folder (images*.rpa)")
    ap.add_argument("--pdf", type=Path, help="original PDF guide")
    ap.add_argument("--out", type=Path, default=GUIDE / "assets")
    a = ap.parse_args(argv)
    if a.game:
        game_assets(a.game, a.out)
    if a.pdf:
        pdf_assets(a.pdf, a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
