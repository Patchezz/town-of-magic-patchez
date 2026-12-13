"""Compare the current data with the snapshots of older game versions.

`data/generated/versions/<version>/<table>.yaml` holds a trimmed copy of the tables that
were current in that version (written by tom-extract). For every snapshot this module
computes which rows were added, changed (with the old value as text) and removed; the
result is embedded in the site and applied by the "Highlight changes since" switch.
"""

from dataclasses import dataclass, field
lazy from pathlib import Path

from townofmagic.walkthrough import yamlio
from townofmagic.walkthrough.models import SNAPSHOT_FIELDS, Obj


@dataclass
class VersionChanges:
    version: str
    added: dict[str, list[str]] = field(default_factory=dict)
    changed: dict[str, dict[str, dict[str, str]]] = field(default_factory=dict)
    removed: dict[str, list[Obj]] = field(default_factory=dict)

    def as_json(self) -> Obj:
        return {
            "added": self.added,
            "changed": self.changed,
            "removed": self.removed,
        }

    def counts(self) -> dict[str, int]:
        return {
            "added": sum(map(len, self.added.values())),
            "changed": sum(map(len, self.changed.values())),
            "removed": sum(map(len, self.removed.values())),
        }


def version_key(version: str) -> tuple[int, ...]:
    """'0.77.5' -> (0, 77, 5); non-numeric parts are ignored."""
    return tuple(int(p) for p in version.split(".") if p.isdigit())


def fmt_value(value: object) -> str:
    """Plain text of a data value, used for the 'was: ...' hover text."""
    if isinstance(value, dict):
        if "name" in value and len(value) <= 4:
            return str(value["name"])
        return ", ".join(f"{k}: {fmt_value(v)}" for k, v in value.items())
    if isinstance(value, list):
        return ", ".join(fmt_value(v) for v in value) or "(none)"
    return "(none)" if value in (None, "") else str(value)


ATTACK_SHOWN = ("name", "elements", "power", "mp_cost", "status", "lewd")
"""The attack fields the guide shows; wording of descriptions is not a change."""


def _attacks(value: object) -> dict[str, Obj]:
    rows = value if isinstance(value, list) else []
    return {
        str(a.get("id", a.get("name"))): {k: a.get(k) for k in ATTACK_SHOWN}
        for a in rows
        if isinstance(a, dict)
    }


def comparable(field: str, value: object) -> object:
    """The part of a value that counts as a change (what the guide shows of it)."""
    if field == "attacks":
        return _attacks(value)
    if field == "stock":
        return [
            s["item"] if isinstance(s, dict) else s
            for s in (value if isinstance(value, list) else [])
        ]
    return value


def describe_was(field: str, before: object, after: object) -> str:
    """The old value as text; for attacks, what differs from now."""
    if field == "attacks":
        old, new = _attacks(before), _attacks(after)
        if not old:
            return "(no attacks listed)"
        out = [
            f"{old[i]['name']}: {k} {fmt_value(old[i][k])} (now {fmt_value(new[i][k])})"
            for i in old
            if i in new
            for k in ATTACK_SHOWN
            if old[i][k] != new[i][k]
        ]
        out += [f"{old[i]['name']} (since removed)" for i in old if i not in new]
        out += [f"{new[i]['name']} (new)" for i in new if i not in old]
        return "; ".join(out)
    if field == "stock":
        return fmt_value(comparable(field, before))
    return fmt_value(before)


def load_snapshots(root: Path, skip: str = "") -> dict[str, dict[str, Obj]]:
    """version -> table -> id -> row, for every versions/<version>/ folder.

    The snapshot of the current version (`skip`) is kept on disk as the baseline for the
    next update but compares equal to the data, so it is not offered.
    """
    out: dict[str, dict[str, Obj]] = {}
    if not root.is_dir():
        return out
    for vdir in sorted(p for p in root.iterdir() if p.is_dir() and p.name != skip):
        out[vdir.name] = {
            f.stem: yamlio.load_file(f) or {} for f in vdir.glob("*.yaml")
        }
    return out


def current_tables(data: dict[str, Obj]) -> dict[str, Obj]:
    """The current data trimmed to the same fields as the snapshots."""
    return {
        table: {
            rid: {f: row[f] for f in fields if f in row}
            for rid, row in data.get(table, {}).items()
        }
        for table, fields in SNAPSHOT_FIELDS.items()
    }


def diff(version: str, old: dict[str, Obj], new: dict[str, Obj]) -> VersionChanges:
    res = VersionChanges(version)
    for table in SNAPSHOT_FIELDS:
        before, after = old.get(table), new.get(table, {})
        if before is None:
            continue
        if added := [rid for rid in after if rid not in before]:
            res.added[table] = added
        for rid, row in after.items():
            if rid not in before:
                continue
            was = {
                f: describe_was(f, before[rid].get(f), row.get(f))
                for f in SNAPSHOT_FIELDS[table]
                if comparable(f, before[rid].get(f)) != comparable(f, row.get(f))
            }
            if was:
                res.changed.setdefault(table, {})[rid] = was
        if gone := [
            {"id": rid, "name": str(row.get("name", rid))}
            for rid, row in before.items()
            if rid not in after
        ]:
            res.removed[table] = gone
    return res


def compute(
    versions_dir: Path, data: dict[str, Obj], skip: str = ""
) -> dict[str, VersionChanges]:
    snaps = load_snapshots(versions_dir, skip)
    now = current_tables(data)
    return {v: diff(v, tables, now) for v, tables in snaps.items()}
