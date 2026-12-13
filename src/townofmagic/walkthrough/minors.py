"""The hard rule for pictures of children and teens (config/minor_forms.yaml).

Their standing pictures may only appear in sections of the allowed chapters that have no
lewd content. `violations` is pure so that the rule can be tested without building the
guide; `Book` feeds it the pictures each section really uses.
"""

import fnmatch
from dataclasses import dataclass
from typing import TYPE_CHECKING

from townofmagic.walkthrough import yamlio

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path


@dataclass(frozen=True)
class MinorRules:
    sprites: frozenset[str] = frozenset()
    patterns: tuple[str, ...] = ()
    allowed_chapters: frozenset[str] = frozenset()

    def is_minor(self, sprite: str) -> bool:
        return sprite in self.sprites or any(
            fnmatch.fnmatchcase(sprite, p) for p in self.patterns
        )


@dataclass(frozen=True)
class SectionFacts:
    """What the rule needs to know about one guide section."""

    chapter: str
    lewd: tuple[str, ...] = ()  # why the section counts as lewd (empty: it does not)


@dataclass(frozen=True)
class ImageUse:
    section: str | None  # None: not inside a guide section
    sprite: str


def load_rules(path: Path) -> MinorRules:
    doc = yamlio.load_file(path) or {}
    return MinorRules(
        sprites=frozenset(doc.get("sprites") or []),
        patterns=tuple(doc.get("patterns") or []),
        allowed_chapters=frozenset(doc.get("allowed_chapters") or []),
    )


def violations(
    rules: MinorRules,
    uses: Iterable[ImageUse],
    sections: Mapping[str, SectionFacts],
) -> list[str]:
    """Every use of a minor's picture that breaks the rule, as readable messages."""
    out: list[str] = []
    for use in uses:
        if not rules.is_minor(use.sprite):
            continue
        facts = sections.get(use.section or "")
        if facts is None:
            out.append(f"{use.sprite}: shown outside a guide section")
        elif facts.chapter not in rules.allowed_chapters:
            out.append(
                f"{use.sprite}: shown in {use.section}, chapter {facts.chapter} "
                "is not an allowed chapter"
            )
        elif facts.lewd:
            out.append(
                f"{use.sprite}: shown in {use.section}, which has lewd content "
                f"({'; '.join(facts.lewd)})"
            )
    return sorted(set(out))
