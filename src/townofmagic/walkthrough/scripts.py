"""Scan decompiled Ren'Py scripts line by line: conditions, effects, quests."""

import ast
import re
lazy from pathlib import Path

from townofmagic.walkthrough.gamedata import (
    conv,
    parse_python,
    py_blocks,
    read,
    ref,
    strip_tags,
)
lazy from townofmagic.walkthrough.models import Obj

RE_LABEL = re.compile(r"^(\s*)label\s+([\w.]+)\s*(\(.*\))?\s*:")
RE_IF = re.compile(r"^(\s*)(if|elif|while)\s+(.+):\s*$")
RE_ELSE = re.compile(r"^(\s*)else\s*:\s*$")
RE_CHOICE = re.compile(r'^(\s*)("(?:[^"\\]|\\.)*")\s*(?:if\s+(.+))?:\s*$')
RE_JUMP = re.compile(r"^\s*(call|jump)\s+([\w.]+)")

EFFECT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("flag", re.compile(r'flag_list\.add\(\s*"(event_\w+)"\s*,\s*"([^"]*)"')),
    (
        "affinity_inc",
        re.compile(r"affinity_inc\(\s*(e_\w+)\s*(?:,\s*(?:invalue\s*=\s*)?([-\d.]+))?"),
    ),
    (
        "affinity_dec",
        re.compile(r"affinity_dec\(\s*(e_\w+)\s*(?:,\s*(?:invalue\s*=\s*)?([-\d.]+))?"),
    ),
    (
        "affinity_set",
        re.compile(
            r"affinity_set\(\s*(e_\w+)\s*,\s*(?:invalue\s*=\s*)?([-\d.]+)"
            r"\s*(?:,\s*(?:idx\s*=\s*)?(\d))?"
        ),
    ),
    ("item", re.compile(r"got_item\(\s*(i_\w+)(?:\s*,\s*(?:in_qty\s*=\s*)?(\d+))?")),
    ("item", re.compile(r"inventory_add\(\s*inventory\s*,\s*(i_\w+)(?:\s*,\s*(\d+))?")),
    ("item_removed", re.compile(r"inventory_rem\(\s*inventory\s*,\s*(i_\w+)")),
    ("unlock", re.compile(r'area_rem_property\(\s*([lw]_\w+)\s*,\s*"hidden"')),
    ("lock", re.compile(r'area_add_property\(\s*([lw]_\w+)\s*,\s*"hidden"')),
    (
        "schedule",
        re.compile(r'scheduler_add\(\s*([\w"]+)\s*,\s*"(\w+)"(?:\s*,\s*(\d+))?'),
    ),
    ("shop_add", re.compile(r"inventory_add\(\s*(\w+_shop)\s*,\s*(i_\w+)")),
    ("crossrel", re.compile(r'crossrelationship_add\(\s*"(\w+)"')),
    ("ally", re.compile(r"permanent_allies\.append\(\s*(e_\w+)")),
    ("achievement", re.compile(r'achievement_activate\(\s*"([^"]+)"')),
    ("var_set", re.compile(r"\b(\w+var)_set\(\s*[\"'](\w+)[\"']")),
]

NOT_LAUNCH_FILES = (
    "pass_time_lists.rpy",
    "scheduler.rpy",
    "renpy_events_eventviewer.rpy",
    "renpy_system_version_fix.rpy",
)
"""Files that name events without starting them: event lists, the scheduler table (its
triggers are read separately), the debug event viewer and the old-save repairs."""
RE_MENTION = re.compile(r"[\"'](?:duringnight_(\w+)|(events_\w+))[\"']")
"""An event named in a string; the wake-up lists write `events_x` as `duringnight_x`."""
RE_NOT_A_LAUNCH = re.compile(
    r"scheduler_(?:has_run|day_run|run_successful|postpone|rem)\b"
    r"|\bscene_name\b|pass_time_check_event|interrupt_decide_takeover"
    r"|_event_list\b(?!\.append)"
)
RE_ASSIGN = re.compile(r"^(?:define\s+|default\s+)?[\w.]+\s*=")
RE_QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'")


class IfTracker:
    """Follows `if`/`elif`/`else` nesting by indentation while reading lines."""

    def __init__(self) -> None:
        self.stack: list[tuple[int, str]] = []  # (indent of the body, condition)
        self.siblings: dict[int, list[str]] = {}

    def reset(self) -> None:
        self.stack = []
        self.siblings = {}

    def enter_line(self, raw: str) -> None:
        """Pop the conditions that ended before this line."""
        indent = len(raw) - len(raw.lstrip())
        is_elif = raw.strip().startswith(("elif ", "else"))
        while self.stack and (
            indent < self.stack[-1][0] or (indent == self.stack[-1][0] and not is_elif)
        ):
            self.stack.pop()
        if is_elif:
            while self.stack and self.stack[-1][0] >= indent:
                self.stack.pop()
        for k in [k for k in self.siblings if k > indent]:
            del self.siblings[k]

    def handle_if(self, raw: str) -> bool:
        """Push the condition of an if/elif/else line; True if the line was one."""
        indent = len(raw) - len(raw.lstrip())
        m = RE_IF.match(raw)
        if m and m.group(2) in ("if", "elif"):
            cond = m.group(3).strip()
            prev = self.siblings.get(indent, []) if m.group(2) == "elif" else []
            self.siblings[indent] = [*prev, cond]
            self.stack.append((indent + 1, cond))
            return True
        if RE_ELSE.match(raw):
            prev = self.siblings.get(indent, [])
            cond = " and ".join(f"not ({p})" for p in prev) if prev else "else"
            self.stack.append((indent + 1, cond))
            return True
        return False

    def conditions(self) -> list[str]:
        return [c for _, c in self.stack]


def scan_script(path: Path, rel: str) -> tuple[dict[str, Obj], list[Obj]]:
    """Scan one .rpy file. Returns (labels, effects).

    labels:  {label: {file, line}}
    effects: list of {label, file, line, kind, args, conds}
    """
    labels: dict[str, Obj] = {}
    effects: list[Obj] = []
    track = IfTracker()
    cur_label: str | None = None
    scope: str | None = None  # the label the line really sits in (None: python/define)
    for no, raw in enumerate(read(path).split("\n"), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        track.enter_line(raw)
        if not raw[0].isspace() and not RE_LABEL.match(raw):
            scope = None
        m = RE_LABEL.match(raw)
        if m:
            indent = len(m.group(1))
            name = m.group(2)
            if name.startswith("."):
                name = (cur_label or "") + name
            if indent == 0 or "." not in name:
                cur_label = name.split(".")[0]
            labels[name] = {"file": rel, "line": no}
            scope = name.split(".")[0]
            track.stack = [s for s in track.stack if s[0] < indent]
            continue
        if track.handle_if(raw):
            continue
        cm = RE_CHOICE.match(raw)
        if cm and cur_label:
            cond = f'menu choice "{strip_tags(cm.group(2)[1:-1])}"'
            if cm.group(3):
                cond += f" (shown if {cm.group(3)})"
            track.stack.append((len(cm.group(1)) + 1, cond))
            continue
        effects.extend(line_effects(raw, no, rel, cur_label, track.conditions()))
        if rel not in NOT_LAUNCH_FILES:
            effects.extend(launch_effects(raw, no, rel, scope, track.conditions()))
    return labels, effects


def line_effects(
    raw: str, no: int, rel: str, label: str | None, conds: list[str]
) -> list[Obj]:
    out: list[Obj] = []
    stripped = raw.strip()
    base = {"label": label, "file": rel, "line": no, "conds": conds}
    for kind, rx in EFFECT_PATTERNS:
        out.extend(
            {**base, "kind": kind, "args": list(em.groups())}
            for em in rx.finditer(stripped)
        )
    jm = RE_JUMP.match(raw)
    if jm and label:
        out.append({**base, "kind": jm.group(1), "args": [jm.group(2)]})
    return out


def launch_effects(
    raw: str, no: int, rel: str, scope: str | None, conds: list[str]
) -> list[Obj]:
    """Events named in a string on this line (not as a bookkeeping call)."""
    line = raw.strip()
    bare = RE_ASSIGN.sub("", RE_QUOTED.sub("", line)).strip(" ,[]()")
    if RE_NOT_A_LAUNCH.search(line) or not bare:
        return []  # a bookkeeping call, or a list of names
    return [
        {
            "label": scope,
            "file": rel,
            "line": no,
            "conds": conds,
            "kind": "launch",
            "args": [m.group(2) or f"events_{m.group(1)}"],
        }
        for m in RE_MENTION.finditer(line)
    ]


def clean_say(s: str) -> str:
    s = re.sub(r"\[f(prefix|suffix)\]", "", s)
    s = re.sub(r"\{w=[^}]*\}", " ", s)
    s = re.sub(r"\{/?[a-z]+(=[^}]*)?\}", "", s)
    s = s.replace("\\'", "'").replace('\\"', '"')
    return re.sub(r"\s+", " ", s).strip()


def scan_says(path: Path, label: str, speaker: str) -> list[tuple[list[str], str, int]]:
    """Return [(conds, text, line)] for `speaker "text"` lines inside label."""
    out: list[tuple[list[str], str, int]] = []
    track = IfTracker()
    inside = False
    say_rx = re.compile(r"^\s*" + re.escape(speaker) + r'\s+"((?:[^"\\]|\\.)*)"')
    for no, raw in enumerate(read(path).split("\n"), 1):
        if not raw.strip():
            continue
        lm = RE_LABEL.match(raw)
        if lm and len(raw) - len(raw.lstrip()) == 0:
            inside = lm.group(2) == label
            track.reset()
            continue
        if not inside:
            continue
        track.enter_line(raw)
        if track.handle_if(raw):
            continue
        sm = say_rx.match(raw)
        if sm:
            out.append((track.conditions(), clean_say(sm.group(1)), no))
    return out


def split_and(conds: list[str]) -> list[str]:
    """Split each condition on top-level ' and ' for readability."""
    out: list[str] = []
    for c in conds:
        try:
            node = ast.parse(c, mode="eval").body
        except SyntaxError:
            out.append(c)
            continue
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And):
            out.extend(ast.unparse(v) for v in node.values)
        else:
            out.append(c)
    return out


def _walk_sched(
    stmts: list[ast.stmt], conds: list[str], out: list[Obj], off: int
) -> None:
    for st in stmts:
        if isinstance(st, ast.If):
            c = ast.unparse(st.test)
            _walk_sched(st.body, [*conds, c], out, off)
            if st.orelse:
                _walk_sched(st.orelse, [*conds, f"not ({c})"], out, off)
        elif isinstance(st, ast.For | ast.While):
            cond = ast.unparse(st.test if isinstance(st, ast.While) else st.iter)
            _walk_sched(st.body, [*conds, cond], out, off)
        elif (
            isinstance(st, ast.Expr)
            and isinstance(st.value, ast.Call)
            and isinstance(st.value.func, ast.Name)
            and st.value.func.id in ("scheduler_add", "scheduler_rem")
        ):
            args = [conv(a) for a in st.value.args]
            if len(args) < 2 or not isinstance(args[1], str):
                continue
            loc = args[0]
            out.append(
                {
                    "action": "add"
                    if st.value.func.id == "scheduler_add"
                    else "remove",
                    "event": args[1],
                    "location": ref(loc) or (loc if isinstance(loc, str) else None),
                    "priority": args[2] if len(args) > 2 else None,
                    "conditions": split_and(conds),
                    "line": st.lineno + off - 1,
                }
            )


def collect_scheduler(src: Path) -> list[Obj]:
    """The event trigger table: every scheduler_add/rem call with its conditions."""
    events: list[Obj] = []
    for line_no, block in py_blocks(read(src / "scheduler.rpy")):
        tree = parse_python(block, "scheduler.rpy")
        if not tree:
            continue
        for fn in tree.body:
            if isinstance(fn, ast.FunctionDef) and fn.name == "scheduler_manager":
                _walk_sched(fn.body, [], events, line_no)
    return events


def collect_quest_log(src: Path) -> list[Obj]:
    """Quest-log lines from screens_quests.rpy with their display conditions."""
    out: list[Obj] = []
    track = IfTracker()
    section: str | None = None
    txt_rx = re.compile(r'^\s*text\s+_\("((?:[^"\\]|\\.)*)"\)')
    for no, raw in enumerate(read(src / "screens_quests.rpy").split("\n"), 1):
        if not raw.strip():
            continue
        track.enter_line(raw)
        if track.handle_if(raw):
            continue
        tm = txt_rx.match(raw)
        if not tm:
            continue
        t = clean_say(tm.group(1))
        if t.isupper() and len(t) < 30:
            section = t.title()
            continue
        out.append(
            {
                "section": section,
                "text": t,
                "conditions": split_and(track.conditions()),
                "line": no,
            }
        )
    return out


def collect_fortune_hints(src: Path) -> list[Obj]:
    path = src / "renpy_events_fortuneteller.rpy"
    out: list[Obj] = []
    for conds, text, line in scan_says(
        path, "fortuneteller_relationship_talk", "fortuneteller"
    ):
        who = None
        for c in conds:
            m = re.match(r"affinity_get\((e_\w+)\)\s*>=?\s*[\d.]+$", c) or re.search(
                r'selected_character"\]\s*==\s*(e_\w+)', c
            )
            if m:
                who = m.group(1)
                break
        rest = [c for c in conds if not re.search(r'selected_character"\]', c)]
        out.append(
            {
                "character": who,
                "hint": text,
                "conditions": split_and(rest),
                "line": line,
            }
        )
    return out
