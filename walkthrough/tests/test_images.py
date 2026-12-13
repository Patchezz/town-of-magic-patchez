"""Composing standing pictures: Celica's layers and the headless check."""

from PIL import Image

from townofmagic.walkthrough import extract_images as ei


def layer(box: tuple[int, int, int, int]) -> Image.Image:
    im = Image.new("RGBA", (100, 200), (0, 0, 0, 0))
    im.paste((200, 100, 100, 255), box)
    return im


def test_a_body_without_its_head_is_headless() -> None:
    body = layer((40, 80, 60, 200))  # neck and torso only
    assert ei.is_headless(body, body)


def test_adding_a_head_layer_fixes_it() -> None:
    body = layer((40, 80, 60, 200))
    full = body.copy()
    full.alpha_composite(layer((30, 10, 70, 80)))  # the head
    assert not ei.is_headless(body, full)


def test_celica_is_stacked_from_her_layers() -> None:
    recipe = ei.COMPOSED_BY_RECIPE["celica"]
    assert "celica_headforward" in recipe
    assert "celica_face_normal" in recipe
    assert recipe.index("celica_headforwardhair_normalb") < recipe.index(
        "celica_headforward"
    )
    assert ei.is_wanted("celica", "celica_headforward")
    assert not ei.is_wanted("celica", "celica_kiss_armsbehind")
    assert not ei.is_wanted("celica", "celica_face_aroused")


def test_compose_uses_the_recipe_and_skips_missing_layers() -> None:
    layers = {
        "celica": layer((40, 80, 60, 200)),
        "celica_headforward": layer((30, 10, 70, 80)),
    }
    canvas = ei.compose_canvas("celica", layers, set())
    assert canvas is not None
    assert canvas.getbbox() == (30, 10, 70, 200)
    assert not ei.is_headless(layers["celica"], canvas)
