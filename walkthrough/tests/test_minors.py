"""The hard rule: pictures of children and teens only on non-lewd story entries."""

import copy

import pytest

from townofmagic.paths import GUIDE
from townofmagic.walkthrough import minors
from townofmagic.walkthrough.build import render_pages
lazy from townofmagic.walkthrough.book import Book

# the tests of this file share the loaded book (and site): one xdist worker
pytestmark = pytest.mark.xdist_group("minors")

RULES = minors.MinorRules(
    sprites=frozenset({"celicachild", "odd_sprite"}),
    patterns=("*child", "*teen"),
    allowed_chapters=frozenset({"quests", "story_characters"}),
)
SECTIONS = {
    "q_time": minors.SectionFacts("quests"),
    "e_fairy": minors.SectionFacts("quests", ("Dark Fairy has lewd attacks",)),
    "e_battle": minors.SectionFacts("enemies"),
}


def test_listed_sprites_and_patterns_are_minor() -> None:
    assert RULES.is_minor("celicachild")
    assert RULES.is_minor("odd_sprite")
    assert RULES.is_minor("anythingteen")  # the *teen pattern
    assert RULES.is_minor("newchild")  # the *child pattern
    assert not RULES.is_minor("celica")
    assert not RULES.is_minor("ghost")


def test_a_minor_on_a_clean_story_entry_is_fine() -> None:
    assert not minors.violations(
        RULES, [minors.ImageUse("q_time", "celicachild")], SECTIONS
    )


def test_a_minor_on_an_entry_with_lewd_content_fails() -> None:
    found = minors.violations(
        RULES, [minors.ImageUse("e_fairy", "celicachild")], SECTIONS
    )
    assert len(found) == 1
    assert "lewd attacks" in found[0]


def test_a_minor_in_another_chapter_or_outside_a_section_fails() -> None:
    uses = [minors.ImageUse("e_battle", "celicachild"), minors.ImageUse(None, "x_teen")]
    found = minors.violations(RULES, uses, SECTIONS)
    assert len(found) == 2


def test_other_pictures_are_never_flagged() -> None:
    uses = [minors.ImageUse("e_fairy", "celica"), minors.ImageUse("e_battle", "ghost")]
    assert not minors.violations(RULES, uses, SECTIONS)


def test_the_real_guide_obeys_the_rule(book: Book) -> None:
    fresh = copy.deepcopy(book)  # rendering changes the book
    render_pages(fresh, {})
    fresh.check_minor_forms()
    assert not [p for p in fresh.problems if "minor_forms" in p]


def test_check_fails_when_a_minor_lands_on_a_lewd_entry(book: Book) -> None:
    """tom-build --check must fail if a child picture is put on a lewd attack entry.

    No page is rendered: the picture's use is recorded as rendering would record it.
    """
    fresh = copy.deepcopy(book)
    assert "lewd attacks" in " ".join(fresh.section_facts()["e_darkfairy_A"].lewd)
    fresh.image_uses.append(minors.ImageUse("e_darkfairy_A", "celicachild"))
    fresh.check_minor_forms()
    assert any("minor_forms" in p and "celicachild" in p for p in fresh.problems)


def test_the_config_lists_the_reviewed_sprites() -> None:
    rules = minors.load_rules(GUIDE / "config" / "minor_forms.yaml")
    for name in (
        "celicachild",
        "cephrinachild",
        "elithchild",
        "elithteen",
    ):
        assert rules.is_minor(name)
    assert not rules.is_minor("darkfairy")  # adult-looking (reviewed)
    assert "enemies" not in rules.allowed_chapters
