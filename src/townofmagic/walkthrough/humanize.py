"""Turn raw game conditions into readable text, using config/humanize.yaml rules."""

import re
from dataclasses import dataclass
lazy from pathlib import Path

from townofmagic.walkthrough import yamlio


@dataclass(frozen=True)
class Rule:
    pattern: re.Pattern[str]
    text: str


class Humanizer:
    """Rules are tried in order; the first that matches the whole condition wins."""

    def __init__(self, config: Path) -> None:
        doc = yamlio.load_file(config) or {}
        self.ops: dict[str, str] = doc.get("ops", {})
        self.rules = [Rule(re.compile(r["match"]), r["text"]) for r in doc["rules"]]

    def describe(self, cond: str) -> str | None:
        """Markdown text (with [[id]] links) for `cond`, or None if no rule matches."""
        cond = " ".join(cond.split()).replace('"', "'")
        for rule in self.rules:
            m = rule.pattern.fullmatch(cond)
            if m:
                text = m.expand(rule.text)
                return re.sub(
                    r"\{op:([^}]+)\}", lambda o: self.ops.get(o[1], o[1]), text
                )
        return None

    def describe_all(self, cond: str) -> tuple[list[str], list[str]]:
        """Split `cond` on `and`: (readable parts, raw leftovers).

        A part whose rule has an empty text (a guard such as `x != None`) is dropped.
        """
        readable: list[str] = []
        raw: list[str] = []
        for part in split_top(cond, "and"):
            text = self.describe_part(part)
            if text is None:
                raw.append(part)
            elif text:
                readable.append(text)
        return readable, raw

    def describe_part(self, part: str) -> str | None:
        """One `and` part: a rule, or several rules joined by `or`."""
        part = strip_parens(part)
        text = self.describe(part)
        if text is not None:
            return text
        for word, joiner in (("or", " **or** "), ("and", " and ")):
            options = split_top(part, word)
            if len(options) < 2:
                continue
            texts = [self.describe_part(o) for o in options]
            if any(t is None for t in texts):
                return None
            return joiner.join(t for t in texts if t)
        return None


def strip_parens(text: str) -> str:
    """Remove parentheses that wrap the whole text, e.g. `(a and b)`."""
    text = text.strip()
    while text.startswith("(") and text.endswith(")"):
        depth = 0
        for i, ch in enumerate(text):
            depth += (ch == "(") - (ch == ")")
            if depth == 0 and i < len(text) - 1:
                return text  # the first "(" closes before the end
        text = text[1:-1].strip()
    return text


def split_top(text: str, word: str) -> list[str]:
    """Split on ` word ` outside parentheses, brackets and quotes."""
    parts: list[str] = []
    depth = 0
    quote = ""
    start = 0
    marker = f" {word} "
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and text.startswith(marker, i):
            parts.append(text[start:i].strip())
            i += len(marker)
            start = i
            continue
        i += 1
    parts.append(text[start:].strip())
    return [p for p in parts if p]
