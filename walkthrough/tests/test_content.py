"""Content checks: enemy entries, readable achievement conditions, pictures."""

import pytest

from townofmagic.paths import GUIDE
from townofmagic.walkthrough import yamlio
from townofmagic.walkthrough.humanize import Humanizer
lazy from townofmagic.walkthrough.book import Book

pytestmark = pytest.mark.xdist_group("book")


def test_every_fought_enemy_has_a_section(book: Book) -> None:
    bare = [e["name"] for e in book.enemy_index.rendered if e["id"] not in book.targets]
    assert bare == []


def test_the_story_characters_have_their_own_entries(book: Book) -> None:
    for ident in ("e_booty", "e_busty", "e_cozzy", "e_fargrim", "e_graham", "e_kael"):
        assert ident in book.targets
        assert book.sections[ident]["chapter"] == "enemies"


def test_no_achievement_condition_is_left_as_game_code(book: Book) -> None:
    assert book.raw_conditions() == []


def test_a_drops_row_lists_coins_xp_and_items(book: Book) -> None:
    text = str(book.reward_text(book.data["enemies"]["e_giantslime"]))
    assert text == "75 Coins, 500 XP, 100 SP"


def test_dark_fairy_is_adult_looking_so_her_picture_is_shown(book: Book) -> None:
    assert not book.minor_rules.is_minor("darkfairy")
    assert book.sections["e_darkfairy_A"]["image"] == "char:darkfairy"


def test_the_humanizer_drops_guards_and_joins_alternatives() -> None:
    h = Humanizer(GUIDE / "config" / "humanize.yaml")
    readable, raw = h.describe_all(
        "flag_list.get_num('times_battle_win') != None and "
        "flag_list.get_num('times_battle_win') >= 500"
    )
    assert readable == ["win at least 500 battles"]
    assert raw == []
    readable, raw = h.describe_all(
        "i_lantern.read_times_owned() > 0 or i_coin.read_times_owned() > 0"
    )
    assert readable == ["you have owned [[i_lantern]] **or** you have owned [[i_coin]]"]
    assert raw == []
    assert h.describe_all("is_fusion_enabled()")[0] == ["fusion is unlocked"]
    assert h.describe_all("something_unknown(1)")[1] == ["something_unknown(1)"]


def test_the_config_loads_with_the_c_parser() -> None:
    assert yamlio.load_text("a: [1, 2]") == {"a": [1, 2]}
