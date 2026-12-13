"""Item sources: shops with price and conditions, drops, recipes, events, start."""

import pytest

from townofmagic.walkthrough.sources import KINDS, NO_SOURCE
lazy from townofmagic.walkthrough.book import Book

# the tests of this file share the loaded book (and site): one xdist worker
pytestmark = pytest.mark.xdist_group("book")


def kinds(book: Book, item: str) -> set[str]:
    return {s.kind for s in book.sources.of(item)}


def test_shops_show_the_shop_price_and_conditions(book: Book) -> None:
    text = " ".join(s.text for s in book.sources.of("i_normal_wallet"))
    assert "Sold at [[l_pawnshop|Pawn Shop]]" in text
    assert "coins" in text
    assert "(" in text  # the conditions: coins carried, fusion intro seen


def test_shop_price_comes_from_the_item(book: Book) -> None:
    cost = book.item("i_silver_dice")["cost"]
    text = " ".join(s.text for s in book.sources.of("i_silver_dice"))
    assert f"for {cost} coins" in text


def test_an_item_lists_all_of_its_sources(book: Book) -> None:
    several = [i for i in book.data["items"] if len(kinds(book, i)) >= 2]
    assert several, "some item has two kinds of source"
    lines = book.source_lines(several[0])
    assert len(lines) >= 2


def test_enemy_drops_name_the_enemy_and_the_chance(book: Book) -> None:
    drops = [s.text for s in book.sources.of("i_soul_gem") if s.kind == "drop"]
    assert drops
    assert "(always" in drops[0]


def test_every_kind_is_used(book: Book) -> None:
    used = {s.kind for lst in book.sources.by_item.values() for s in lst}
    assert used == set(KINDS)


def test_main_source_groups_the_catalog(book: Book) -> None:
    groups = dict(book.catalog_groups())
    assert set(groups) <= {*KINDS.values(), NO_SOURCE}
    for title, ids in groups.items():
        for iid in ids:
            assert book.sources.group_title(iid) == title
    other = groups.get(NO_SOURCE, [])
    assert set(other) == set(book.sources.without_source()) - set(book.item_homes)


def test_every_item_has_a_source_or_a_reason_it_has_none(book: Book) -> None:
    assert book.sources.without_source() == []


def test_unobtainable_items_say_so(book: Book) -> None:
    for item in ("i_icearmorpanties", "i_book_equipslot"):
        assert [s.kind for s in book.sources.of(item)] == ["unobtainable"]
    assert book.sources.group_title("i_book_equipslot") == "Not obtainable in 0.77.5"


def test_violets_suits_and_glaces_armor_name_their_event(book: Book) -> None:
    for item in (
        "i_slimesuit",
        "i_slimesuitfull",
        "i_slimepanties",
        "i_slimesuitlatex",
    ):
        assert [s.kind for s in book.sources.of(item)] == ["event"]
        assert "Violet" in book.sources.of(item)[0].text
    assert "Glace" in book.sources.of("i_icearmorfull")[0].text


def test_every_item_has_a_page(book: Book) -> None:
    hidden = book.hidden_items()
    missing = [
        i for i in book.data["items"] if i not in hidden and i not in book.targets
    ]
    assert not missing
