"""The guide-picture maker finds the button by comparing two screenshots."""

lazy from pathlib import Path

from PIL import Image, ImageDraw

from townofmagic.mclg import shots


def pair(tmp: Path) -> tuple[Path, Path]:
    plain = Image.new("RGB", (400, 200), (20, 10, 30))
    shown = plain.copy()
    ImageDraw.Draw(shown).rectangle((300, 10, 380, 40), fill=(200, 200, 200))
    a, b = tmp / "shown.png", tmp / "plain.png"
    shown.save(a)
    plain.save(b)
    return a, b


def test_button_box_is_where_the_pictures_differ(tmp_path: Path) -> None:
    shown, plain = pair(tmp_path)
    assert shots.button_box(shown, plain) == (300, 10, 381, 41)


def test_identical_pictures_mean_no_button(tmp_path: Path) -> None:
    _, plain = pair(tmp_path)
    try:
        shots.button_box(plain, plain)
    except SystemExit as e:
        assert "no MCLG button" in str(e)
    else:
        raise AssertionError("no error for identical pictures")


def test_annotate_marks_the_box_and_stays_inside_the_picture(tmp_path: Path) -> None:
    shown, _ = pair(tmp_path)
    out = tmp_path / "out" / "x.png"
    shots.annotate(shown, out, (300, 10, 381, 41), number=1, ellipse=True)
    img = Image.open(out).convert("RGB")
    assert img.size == (800, 400)
    raw = img.tobytes()
    reds = sum(
        1
        for i in range(0, len(raw), 3)
        if raw[i] > 200 and raw[i + 1] < 80 and raw[i + 2] < 80
    )
    assert reds > 200
