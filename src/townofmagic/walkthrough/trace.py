"""Prove which scenes and achievements cannot be missed.

Settles the `unverified` entries of config/availability.yaml.

    uv run tom-trace            # print the verdict for every unverified entry
    uv run tom-trace --apply    # write the proven ones into config/availability.yaml

Only `data/generated/events.yaml` is used (no game files needed). The tracer computes
the set of *safe* scenes as a least fixpoint: a scene is safe when one of its entry
paths (a scheduler trigger, a place in the scripts that starts it, or a scene that
leads to it) works with only things already proven:

* every scene it needs (`scheduler_has_run`) is safe, and so is the parent that
  starts it;
* every story stage it needs (`flag_list...prefixnum('F') >= N`) is set by a safe
  scene;
* no *other* scene can move story flag F past an upper bound of its window (`== N`,
  `< N`, ...) without needing this scene first (a "rival");
* all other conditions are recognised as things the player does (items, level, time of
  day); they are listed, not checked. Anything unrecognised (an `or`, a menu choice, an
  exact affinity value) keeps the scene `unverified`.

Achievements are settled through the scenes, items, cross-flags and counters that grant
them. Finding no proof is not a finding of "missable": it only means a human has to read
the named code.
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
lazy from collections.abc import Callable

from townofmagic.paths import GENERATED, GUIDE, ROOT
from townofmagic.walkthrough import yamlio
lazy from townofmagic.walkthrough.models import Obj

AVAILABILITY = GUIDE / "config" / "availability.yaml"
INF = 10**6

_STAGE = re.compile(
    r"""\(*flag_list\.get_value_prefixnum\(\s*['"](\w+)['"]\s*\)\s*
        (?:(==|>=|<=|>|<)\s*(\d+)|in\s*\[([\d,\s]+)\])\)*""",
    re.VERBOSE,
)
_HAS_RUN = re.compile(r"\(*scheduler_has_run\(\s*['\"](\w+)['\"]\s*\)\)*")
_STATE = re.compile(
    r"^(?:not\s+)?\(*(?:time_between|enemy_has_status|noxtar_clothes_enabled|"
    r"relationship_\w+|scheduler_day_run|[\w.]+\.has_property|get_enemy_player\(\)\s*==|"
    r"enemy_get_possession_status|count_item\([^)]*\)\s*(?:>|>=)|"
    r"enemy_get_level\([^)]*\)\s*(?:>|>=)|affinity_get\([^)]*\)\s*(?:>|>=))"
)
_IGNORED = re.compile(r"^pass_time_check_event\(")

Window = tuple[int, int]
Windows = dict[str, Window]


def parse_windows(conditions: list[str]) -> Windows:
    """Story-flag ranges demanded by an AND of conditions: flag -> (lo, hi)."""
    out: Windows = {}
    for cond in conditions:
        m = _STAGE.fullmatch(cond.strip())
        if not m:
            continue
        flag, op, num, members = m.groups()
        if members:
            vals = [int(v) for v in members.split(",") if v.strip()]
            lo, hi = min(vals), max(vals)
        else:
            n = int(num)
            lo, hi = {
                "==": (n, n),
                ">=": (n, INF),
                "<=": (-INF, n),
                ">": (n + 1, INF),
                "<": (-INF, n - 1),
            }[op]
        old = out.get(flag, (-INF, INF))
        out[flag] = (max(old[0], lo), min(old[1], hi))
    return out


def stage_number(value: object) -> int | None:
    head = str(value).split("_", 1)[0]
    return int(head) if head.isdigit() else None


def classify(cond: str) -> str:
    """Kind of a condition: stage, has_run, state, ignore or unknown."""
    c = cond.strip()
    if _STAGE.fullmatch(c):
        return "stage"
    if _HAS_RUN.fullmatch(c):
        return "has_run"
    if _IGNORED.match(c):
        return "ignore"
    if " or " in c or "menu choice" in c or _PERSISTENT.search(c):
        return "unknown"
    return "state" if _STATE.match(c) or _situational(c) else "unknown"


_PERSISTENT = re.compile(
    r"get_value_prefixnum|flag_list|scheduler_|crossrelationship|var_get|main_vars|"
    r"affinity|inventory|read_times|count_item|relationship_|attribute_get|"
    r"permanent_allies|body_|possess|celestian|get_num|\.has\("
)
"""Things the game remembers: a condition touching them is not just momentary."""


def _situational(cond: str) -> bool:
    """A condition about the moment (place, time, who is on screen), nothing saved."""
    return not _PERSISTENT.search(cond) and bool(
        re.search(
            r"player_in_onsen|get_enemy_player|c_enemy|inenemy|get_location|"
            r"current_location|time_between|is_clothes_enabled|ally_count|"
            r"get_visible_enemy_list|get_home",
            cond,
        )
    )


def _merge(a: Windows, b: Windows) -> Windows:
    out = dict(a)
    for flag, (lo, hi) in b.items():
        old = out.get(flag, (-INF, INF))
        out[flag] = (max(old[0], lo), min(old[1], hi))
    return out


@dataclass
class Entry:
    """One way an event can start: what must hold, and the event it runs inside."""

    conds: list[str]
    parent: str | None = None
    source: str = ""


@dataclass
class Path:
    """An entry reduced to what rivals are judged on: stage windows, scenes needed."""

    windows: Windows = field(default_factory=dict)
    needs: frozenset[str] = frozenset()


@dataclass
class Verdict:
    scene: str
    status: str  # "always" | "unverified"
    why: str
    problems: list[str] = field(default_factory=list)


class Trace:
    def __init__(
        self, events: dict[str, Obj], item_names: dict[str, str] | None = None
    ) -> None:
        self.events = events
        self.item_names = item_names or {}
        self.entries: dict[str, list[Entry]] = {e: [] for e in events}
        for eid, ev in events.items():
            own = {f"not scheduler_has_run('{eid}')", f'not scheduler_has_run("{eid}")'}
            for trig in ev.get("triggers", []):
                conds = [c for c in trig.get("conditions", []) if c not in own]
                self.entries[eid].append(Entry(conds, None, trig.get("source", "")))
            for site in ev.get("launched_from", []):
                parent = site.get("from")
                conds = [c for c in site.get("when", []) if c not in own]
                self.entries[eid].append(
                    Entry(conds, parent if parent in events else None, site["source"])
                )
            for link in ev.get("leads_to", []):
                if link["event"] in events and link["event"] != eid:
                    conds = [c for c in link.get("when", []) if c not in own]
                    self.entries[link["event"]].append(
                        Entry(conds, eid, f"{ev.get('file')}:{link.get('line')}")
                    )
        self._path_cache: dict[str, tuple[Path, ...]] = {}
        self.safe: set[str] = set()
        self._solve()

    # -- paths (for rivals) ------------------------------------------------------

    def _paths(self, eid: str) -> tuple[Path, ...]:
        if eid not in self._path_cache:
            self._path_cache[eid] = tuple(self._walk(eid, frozenset()))
        return self._path_cache[eid]

    def _walk(self, eid: str, seen: frozenset[str]) -> list[Path]:
        out: list[Path] = []
        for en in self.entries.get(eid, []):
            win = parse_windows(en.conds)
            needs = frozenset(
                m.group(1) for c in en.conds if (m := _HAS_RUN.fullmatch(c.strip()))
            )
            if en.parent and en.parent not in seen and en.parent != eid:
                for p in self._walk(en.parent, seen | {eid}):
                    merged = _merge(p.windows, win)
                    out.append(Path(merged, p.needs | needs | {en.parent}))
            else:
                out.append(Path(win, needs))
        return out or [Path()]  # no known entry: assume no gate (the safe direction)

    def _closure(
        self, needs: frozenset[str], seen: frozenset[str] = frozenset()
    ) -> set[str]:
        out = set(needs)
        for n in needs - seen:
            paths = self._paths(n)
            out |= set.intersection(
                *(self._closure(p.needs, seen | needs) for p in paths)
            )
        return out

    # -- rivals --------------------------------------------------------------------

    def setters(self, flag: str, lo: int, hi: int = INF) -> list[tuple[str, Windows]]:
        """(event, own windows) for each story_flags entry setting `flag` to lo..hi."""
        out: list[tuple[str, Windows]] = []
        for eid, ev in self.events.items():
            for sf in ev.get("story_flags", []):
                m = stage_number(sf.get("value"))
                if sf.get("flag") == flag and m is not None and lo <= m <= hi:
                    out.append((eid, parse_windows(sf.get("when", []))))
        return out

    def blocked(self, eid: str, scene: str, own: Windows, seen: frozenset[str]) -> bool:
        """True when `eid` cannot happen before `scene` has (every path is closed)."""
        if eid == scene or eid in seen:
            return True
        seen = seen | {eid}
        return all(
            self._path_blocked(p, own, scene, eid, seen) for p in self._paths(eid)
        )

    def _path_blocked(
        self, p: Path, own: Windows, scene: str, eid: str, seen: frozenset[str]
    ) -> bool:
        if scene in self._closure(p.needs):
            return True
        for flag, (lo, hi) in _merge(p.windows, own).items():
            if lo <= 0:
                continue
            cands = [(e, w) for e, w in self.setters(flag, lo, hi) if e != eid]
            if cands and all(self.blocked(e, scene, w, seen) for e, w in cands):
                return True
        return False

    def competitors(self, scene: str, flag: str, stage: int) -> list[str]:
        """Events that can move `flag` past `stage` without `scene` having run."""
        out: set[str] = set()
        for eid, own in self.setters(flag, stage + 1):
            if eid == scene:
                continue
            for p in self._paths(eid):
                if _merge(p.windows, own).get(flag, (-INF, INF))[0] > stage:
                    continue
                if not self._path_blocked(p, own, scene, eid, frozenset({eid})):
                    out.add(eid)
        return sorted(out)

    # -- the proof -----------------------------------------------------------------

    def _check(
        self, eid: str, en: Entry, safe: set[str]
    ) -> tuple[list[str], list[str]]:
        """(problems, things the player does) for one entry path, given `safe`."""
        problems: list[str] = []
        state: list[str] = []
        if en.parent and en.parent.startswith("events_") and en.parent not in safe:
            problems.append(f"it runs inside {en.parent}, which is not proven")
        for cond in en.conds:
            kind = classify(cond)
            if kind == "unknown":
                problems.append(f"condition not understood: {cond}")
            elif kind == "state":
                state.append(cond)
            elif kind == "has_run":
                need = _HAS_RUN.fullmatch(cond.strip())
                assert need is not None
                if need.group(1) not in safe:
                    problems.append(f"needs scene {need.group(1)}, which is not proven")
        for flag, (lo, hi) in parse_windows(en.conds).items():
            if lo > 0:
                sets = [e for e, _ in self.setters(flag, lo, hi) if e != eid]
                if not any(e in safe for e in sets):
                    names = ", ".join(sets) or "no scene"
                    problems.append(f"{flag} {lo}-{hi} is set only by: {names}")
            if hi < INF:
                problems.extend(
                    f"{r} can move {flag} past {hi} first"
                    for r in self.competitors(eid, flag, hi)
                )
        return problems, state

    def _solve(self) -> None:
        changed = True
        while changed:
            changed = False
            for eid in self.events:
                if eid in self.safe:
                    continue
                if any(
                    not self._check(eid, en, self.safe)[0] for en in self.entries[eid]
                ):
                    self.safe.add(eid)
                    changed = True

    def judge(self, scene: str) -> Verdict:
        if scene not in self.events:
            return Verdict(scene, "unverified", "Not found in the scripts.")
        entries = self.entries[scene]
        if not entries:
            ev = self.events[scene]
            return Verdict(
                scene,
                "unverified",
                "No place in the scripts starts it that the extractor can read; see "
                f"{ev.get('file')}:{ev.get('line')} and where the game calls it.",
                ["no known entry"],
            )
        results = [(self._check(scene, en, self.safe), en) for en in entries]
        if scene in self.safe:
            (_, state), _en = min(
                (r for r in results if not r[0][0]), key=lambda r: len(r[0][1])
            )
            todo = f" You still need: {'; '.join(state)}." if state else ""
            return Verdict(
                scene,
                "always",
                "Every scene and story stage it needs can always be reached, and no "
                "other scene can move the story past it first." + todo,
            )
        (problems, _), en = min(results, key=lambda r: len(r[0][0]))
        return Verdict(
            scene,
            "unverified",
            f"Not proven ({en.source}): " + "; ".join(problems),
            problems,
        )

    # -- achievements ---------------------------------------------------------------

    def _name(self, item: str) -> str:
        return self.item_names.get(item, item)

    def _title(self, scene: str) -> str:
        return scene.removeprefix("events_").replace("_", " ")

    def item_verdict(self, item: str, stocked: set[str]) -> Verdict:
        """Can the player always get `item`? A shop that always stocks it counts."""
        if item in stocked:
            return Verdict(item, "always", f"{self._name(item)} is always on sale")
        makers = [
            e
            for e, ev in self.events.items()
            if any(g.get("item") == item for g in ev.get("items_gained", []))
        ]
        return self._via(item, makers, f"{self._name(item)} comes from")

    def _via(self, ident: str, makers: list[str], lead: str) -> Verdict:
        ok = [m for m in makers if m in self.safe]
        if ok:
            return Verdict(
                ident,
                "always",
                f'{lead} the scene "{self._title(ok[0])}", which cannot be missed',
            )
        return Verdict(
            ident,
            "unverified",
            f"{lead} " + (", ".join(makers) or "no scene found") + ", none proven",
        )

    def judge_achievement(
        self, unlock: str, stocked: set[str], name: str = ""
    ) -> Verdict:
        """Settle an unlock condition made of scene, item, flag and counter terms."""
        if " or " in unlock and " and " in unlock:
            return Verdict("", "unverified", "Mixed and/or condition: read by hand.")
        verdicts: list[Verdict] = []
        for raw in re.split(r"\s+(?:and|or)\s+", unlock):
            term = _unwrap(raw)
            v = self._term(term, stocked, name)
            if v is None:
                continue
            if v.status == "stop":
                return Verdict("", "unverified", v.why)
            verdicts.append(v)
        if not verdicts:
            return Verdict("", "unverified", "Nothing to trace in this condition.")
        good = any if " or " in unlock else all
        if good(v.status == "always" for v in verdicts):
            why = "; ".join(v.why for v in verdicts if v.status == "always")
            return Verdict("", "always", why)
        bad = [v for v in verdicts if v.status != "always"]
        return Verdict("", "unverified", " / ".join(f"{v.scene}: {v.why}" for v in bad))

    def _makers(self, table: str, test: Callable[[Obj], bool]) -> list[str]:
        return [
            e
            for e, ev in self.events.items()
            if any(test(x) for x in ev.get(table, []))
        ]

    def _term(self, term: str, stocked: set[str], name: str) -> Verdict | None:
        """Verdict of one term; None if it needs nothing, "stop" if unreadable."""
        if term == "False":  # awarded directly by a scene
            made = self._makers("achievements", lambda x: x.get("name") == name)
            return self._via(name, made, "It is awarded by")
        if m := _HAS_RUN.fullmatch(term):
            return self.judge(m.group(1))
        if m := re.fullmatch(r"count_item\((i_\w+)\)\s*>\s*0", term):
            return self.item_verdict(m.group(1), stocked)
        if m := re.fullmatch(r"is_crossrelationship\(['\"](\w+)['\"]\)", term):
            flag = m.group(1)
            made = self._makers("cross_flags", lambda x: x.get("flag") == flag)
            return self._via(flag, made, "It is set by")
        return self._var_term(term)

    def _var_term(self, term: str) -> Verdict | None:
        if re.fullmatch(r"(\w+var)_get\(['\"](\w+)['\"]\)\s*!=\s*None", term):
            return None  # the value test follows
        if m := re.fullmatch(r"(\w+var)_get\(['\"](\w+)['\"]\)\s*(>|>=)\s*(\d+)", term):
            need = int(m.group(4)) + (m.group(3) == ">")
            return self._counter(m.group(1), m.group(2), need)
        if _STAGE.fullmatch(term):
            return self._stage_verdict(term)
        if classify(term) in ("state", "ignore"):
            return None
        return Verdict(term, "stop", f"Not understood: {term}")

    def _counter(self, var: str, key: str, need: int) -> Verdict:
        if need > 1:
            return Verdict(
                key, "stop", f"Needs {need} repeats of a scene: read by hand."
            )
        made = self._makers(
            "var_sets", lambda x: x.get("var") == var and x.get("key") == key
        )
        return self._via(key, made, f"The counter {key} is raised by")

    def _stage_verdict(self, term: str) -> Verdict:
        ((flag, (lo, hi)),) = parse_windows([term]).items()
        sets = [e for e, _ in self.setters(flag, max(lo, 1), hi)]
        return self._via(flag, sets, f"The story stage {flag} {lo} is reached by")


def _unwrap(term: str) -> str:
    """Drop one pair of parentheses around the whole term."""
    t = term.strip()
    while t.startswith("(") and t.endswith(")") and t.count("(") == t.count(")"):
        inner = t[1:-1]
        depth = 0
        for ch in inner:
            depth += (ch == "(") - (ch == ")")
            if depth < 0:
                return t
        t = inner.strip()
    return t


def patch_entry(text: str, ident: str, status: str, why: str) -> str:
    """Set status and why (the last field) of one entry; the rest stays identical."""
    head = re.search(rf"^(?:  {ident}:|- id: {ident})[ \t]*\r?$", text, re.MULTILINE)
    if not head:
        msg = f"{ident} not found in availability.yaml"
        raise KeyError(msg)
    stop = r"^(?:  \S|- |\S)" if head.group(0).startswith("  ") else r"^(?:- |\S)"
    nxt = re.compile(stop, re.MULTILINE).search(text, head.end() + 1)
    end = nxt.start() if nxt else len(text)
    body = text[head.end() : end]
    nl = "\r\n" if "\r\n" in body else "\n"
    body = re.sub(r"status: \w+", f"status: {status}", body, count=1)
    new_why = f"why: {json.dumps(why, ensure_ascii=False)}{nl}"
    body = re.sub(r"(?s)why:.*\Z", lambda _: new_why, body, count=1)
    return text[: head.end()] + body + text[end:]


def add_achievements(text: str, rows: dict[str, tuple[str, str]]) -> str:
    """Append `ident: (status, why)` entries to the achievements part of the file."""
    nl = "\r\n" if "\r\n" in text else "\n"
    block = "".join(
        f"  {ident}:{nl}    status: {status}{nl}"
        f"    why: {json.dumps(why, ensure_ascii=False)}{nl}"
        for ident, (status, why) in rows.items()
    )
    marker = f"{nl}scenes:"
    at = text.index(marker) + len(nl)
    return text[:at] + block + text[at:]


def judge_new_achievements(
    idents: list[str], avail_text: str
) -> tuple[str, dict[str, Verdict]]:
    """Add the achievements the file lacks, each with the tracer's verdict."""
    trace, ach, stocked = load()
    verdicts = {i: _judge_ach(trace, ach[i], stocked) for i in idents}
    rows = {i: (v.status, v.why) for i, v in verdicts.items()}
    return (add_achievements(avail_text, rows) if rows else avail_text), verdicts


def load() -> tuple[Trace, Obj, set[str]]:
    events = yamlio.load_file(GENERATED / "events.yaml")
    items = yamlio.load_file(GENERATED / "items.yaml")
    ach = yamlio.load_file(GENERATED / "achievements.yaml")
    shops = yamlio.load_file(GENERATED / "shops.yaml")
    stocked = {
        str(s["item"])
        for shop in shops.values()
        for s in shop.get("stock", [])
        if not s.get("conditions")
    }
    names = {k: str(v.get("name", k)) for k, v in items.items()}
    return Trace(events, names), ach, stocked


def _judge_ach(trace: Trace, row: Obj, stocked: set[str]) -> Verdict:
    return trace.judge_achievement(row["unlock_condition"], stocked, row["name"])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="write proven entries")
    ap.add_argument(
        "--report",
        action="store_true",
        help="write work/trace-report.md: what blocks each unproven entry",
    )
    ap.add_argument(
        "--recheck",
        action="store_true",
        help="also re-judge entries already marked always and list the unproven",
    )
    a = ap.parse_args(argv)
    trace, ach, stocked = load()
    avail = yamlio.load_file(AVAILABILITY)
    text = AVAILABILITY.read_bytes().decode("utf8")
    changed = 0
    for sc in avail.get("scenes", []):
        if sc["status"] != "unverified" and not a.recheck:
            continue
        v = trace.judge(sc["id"])
        if sc["status"] != "unverified" and v.status == "always":
            continue
        print(
            f"{v.status:10} {sc['id']} (file says {sc['status']})\n           {v.why}"
        )
        if a.apply and sc["status"] == "unverified" and v.status == "always":
            text = patch_entry(text, sc["id"], "always", v.why)
            changed += 1
    for ident, row in avail.get("achievements", {}).items():
        if row["status"] != "unverified" and not a.recheck:
            continue
        v = _judge_ach(trace, ach[ident], stocked)
        if row["status"] != "unverified" and v.status == "always":
            continue
        print(f"{v.status:10} {ident} (file says {row['status']})\n           {v.why}")
        if a.apply and row["status"] == "unverified" and v.status == "always":
            text = patch_entry(text, ident, "always", v.why)
            changed += 1
    if a.apply and changed:
        AVAILABILITY.write_bytes(text.encode("utf8"))
        print(f"updated {changed} entries in {AVAILABILITY.name}")
    if a.report:
        write_report(trace, avail, ach, stocked)
    return 0


def write_report(trace: Trace, avail: Obj, ach: Obj, stocked: set[str]) -> None:
    """The reading list: for every unproven entry, what the tracer could not settle."""
    out = ["# What blocks the proof (tom-trace)", ""]
    out += ["## Scenes", ""]
    for sc in avail.get("scenes", []):
        v = trace.judge(sc["id"])
        if v.status != "always" and sc["status"] == "unverified":
            out += [f"### {sc['title']} (`{sc['id']}`)", ""]
            out += [f"- {p}" for p in v.problems or [v.why]]
            out.append("")
    out += ["## Achievements", ""]
    for ident, row in avail.get("achievements", {}).items():
        v = _judge_ach(trace, ach[ident], stocked)
        if v.status != "always" and row["status"] == "unverified":
            out += [f"### {ach[ident]['name']} (`{ident}`)", "", f"- {v.why}", ""]
    path = ROOT / "work" / "trace-report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf8")
    print(f"report: {path}")


if __name__ == "__main__":
    sys.exit(main())
