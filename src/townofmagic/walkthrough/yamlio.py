"""The one place that reads and writes YAML (yamlrocks, YAML 1.2, Rust parser)."""

lazy from pathlib import Path
lazy from typing import Any

import yamlrocks

YAMLError = yamlrocks.YAMLRocksError

_LOAD = yamlrocks.OPT_DUPLICATE_KEYS_ERROR
# the layout the generated data files have always had: lists not indented, `null`
_DUMP = (
    yamlrocks.OPT_INDENT_2
    | yamlrocks.OPT_INDENTLESS_SEQUENCES
    | yamlrocks.OPT_NULL_AS_KEYWORD
)


def load_text(text: str) -> Any:  # noqa: ANN401 - YAML is untyped by nature
    """Parse YAML text (safe: only plain data). A duplicate key is an error."""
    return yamlrocks.loads(text, option=_LOAD)


def load_file(path: Path) -> Any:  # noqa: ANN401 - YAML is untyped by nature
    return load_text(path.read_text(encoding="utf-8"))


def dump_yaml(data: object, *, width: int = 1_000_000) -> str:
    """YAML text of plain data, keys in insertion order, multi-line text as blocks."""
    return yamlrocks.dumps(data, option=_DUMP, width=width).decode("utf-8")
