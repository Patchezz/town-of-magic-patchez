"""Tiny symbolic evaluator used by the CI tier (no game, no Ren'Py needed).

Game objects (i_coin, a_allure, ...) become `Sym` placeholders, so a statement such as
`i_x.equip_attribure_dict = {a_willpower:5}` can be executed and compared as text.
"""

import builtins
import textwrap
from typing import Any, override
lazy from collections.abc import Iterable


class Sym:
    def __init__(self, name: str, expr: bool = False) -> None:
        self.name, self.expr = name, expr

    @override
    def __repr__(self) -> str:
        return self.name

    @override
    def __hash__(self) -> int:
        return hash(self.name)

    @override
    def __eq__(self, other: object) -> bool:
        return isinstance(other, Sym) and other.name == self.name

    def __getattr__(self, attr: str) -> Sym:
        if attr.startswith("__"):
            raise AttributeError(attr)
        return Sym(f"{self.name}.{attr}", True)

    def __call__(self, *a: object, **k: object) -> Sym:
        args = [fmt(x) for x in a] + [f"{key}={fmt(v)}" for key, v in k.items()]
        return Sym(f"{self.name}({', '.join(args)})", True)

    def __add__(self, o: object) -> Sym:
        return Sym(f"{self.name}+{fmt(o)}", True)

    def __radd__(self, o: object) -> Sym:
        return Sym(f"{fmt(o)}+{self.name}", True)

    def __neg__(self) -> Sym:
        return Sym(f"-{self.name}", True)


class Item:
    """Stand-in for the game's Item class: records constructor args and writes."""

    def __init__(self, **kw: object) -> None:
        self.__dict__.update(kw)

    def set_desc(self, text: str) -> None:
        self.desc = text


class Env(dict[str, Any]):
    """Namespace: unknown names are symbols; `created` ones raise NameError."""

    def __init__(self, created: Iterable[str] = ()) -> None:
        super().__init__()
        self.created = set(created)
        self["Item"] = Item
        self["Image"] = Sym("Image")

    def __missing__(self, key: str) -> object:
        if key.startswith("__"):
            raise KeyError(
                key
            )  # module machinery (e.g. __lazy_modules__) expects KeyError
        if key in self.created:
            raise NameError(key)
        if hasattr(builtins, key):
            return getattr(builtins, key)
        s = Sym(key)
        self[key] = s
        return s


def fmt(v: object) -> str:
    """Canonical text for a value (same rules as the in-game probe)."""
    if isinstance(v, Sym):
        return v.name
    if isinstance(v, list):
        return "[" + ", ".join(fmt(x) for x in v) + "]"
    if isinstance(v, tuple):
        return "(" + ", ".join(fmt(x) for x in v) + ("," if len(v) == 1 else "") + ")"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{fmt(k)}: {fmt(x)}" for k, x in v.items()) + "}"
    return repr(v)


def has_expr(v: object) -> bool:
    """True if the value holds composed symbolic expressions (not game-comparable)."""
    if isinstance(v, Sym):
        return v.expr
    if isinstance(v, (list, tuple)):
        return any(has_expr(x) for x in v)
    if isinstance(v, dict):
        return any(has_expr(k) or has_expr(x) for k, x in v.items())
    return False


def run_item_block(code: str, created: Iterable[str]) -> dict[str, dict[str, Any]]:
    """Run a block of `try: i_x ... except NameError: ...` item definitions.

    Returns {item_name: {attribute: python value}}.
    """
    names = list(created)
    env = Env(names)
    # the patch's own item definitions run against symbolic stand-ins, never the game
    exec(compile(textwrap.dedent(code), "<items>", "exec"), env)  # noqa: S102
    out: dict[str, dict[str, Any]] = {}
    for name in names:
        obj = env[name]
        out[name] = dict(vars(obj))
    return out
