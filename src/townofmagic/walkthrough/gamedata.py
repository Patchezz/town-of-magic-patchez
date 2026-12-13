"""Read the game's data definitions (`initialize_variables_*.rpy`) without running them.

Python blocks are parsed with `ast` and reduced to plain data: references to other game
objects become "@name", expressions that cannot be reduced become "=<source>".
"""

import ast
import re
import sys
from collections import defaultdict
lazy from collections.abc import Iterator
lazy from pathlib import Path

lazy from townofmagic.walkthrough.models import Obj

REF = "@"  # prefix used for references to other game objects
EXPR = "="  # prefix used for expressions we could not reduce to a value
ELEMENTS = ["Fire", "Ice", "Wind", "Earth", "Electric", "Water", "Dark", "Light"]
PY_BLOCK = re.compile(r"^(\s*)(?:init\s+[-\d]*\s*)?python(?:\s+early|\s+hide)?\s*:\s*$")
COPY_REF = re.compile(r"^=([a-zA-Z_]\w*)\.(\w+)$")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def ref(v: object) -> str | None:
    """'@i_coin' -> 'i_coin'; anything else -> None"""
    if isinstance(v, str) and v.startswith(REF):
        return v[1:].split(".")[0]
    return None


def strip_tags(s: str | None) -> str | None:
    """Remove Ren'Py text tags such as {b} and turn |nl| into a newline."""
    if not isinstance(s, str):
        return s
    s = re.sub(r"\{/?[a-z]+(=[^}]*)?\}", "", s)
    return s.replace("|nl|", "\n").strip()


def conv(node: ast.expr | None) -> object:
    """Turn an AST expression into plain YAML-able data."""
    result: object
    if isinstance(node, ast.Constant):
        result = node.value
    elif isinstance(node, ast.List | ast.Tuple | ast.Set):
        result = [conv(e) for e in node.elts]
    elif isinstance(node, ast.Dict):
        table: dict[str | int | float | bool, object] = {}
        for k, v in zip(node.keys, node.values, strict=False):
            key = conv(k) if k is not None else "**"
            if not isinstance(key, str | int | float | bool):
                key = str(key)
            table[key] = conv(v)
        result = table
    elif isinstance(node, ast.Name):
        result = REF + node.id
    elif (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and isinstance(node.operand, ast.Constant)
        and isinstance(node.operand.value, int | float)
    ):
        result = -node.operand.value
    elif (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "get_name"
        and isinstance(node.func.value, ast.Name)
    ):
        result = REF + node.func.value.id + ".name"
    else:
        result = EXPR + ast.unparse(node) if node is not None else None
    return result


def bracket_delta(line: str) -> int:
    """Net count of opening minus closing brackets, ignoring string contents."""
    d, quote, esc = 0, None, False
    for ch in line:
        if quote:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            break
        elif ch in "([{":
            d += 1
        elif ch in ")]}":
            d -= 1
    return d


def _block_end(lines: list[str], start: int, indent: int) -> int:
    depth = 0
    j = start
    while j < len(lines):
        ln = lines[j]
        if ln.strip() and depth == 0 and (len(ln) - len(ln.lstrip())) <= indent:
            break
        depth = max(0, depth + bracket_delta(ln))
        j += 1
    return j


def py_blocks(text: str) -> Iterator[tuple[int, str]]:
    """Yield (first_line_no, dedented_source) for every python: block."""
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        m = PY_BLOCK.match(lines[i])
        if not m:
            i += 1
            continue
        start = i + 1
        j = _block_end(lines, start, len(m.group(1)))
        body = lines[start:j]
        first = next((ln for ln in body if ln.strip()), "")
        cut = len(first) - len(first.lstrip())
        body = [ln[cut:] if ln[:cut].strip() == "" else ln.lstrip() for ln in body]
        yield start + 1, "\n".join(body)
        i = j


def parse_python(src: str, where: str) -> ast.Module | None:
    try:
        return ast.parse(src)
    except SyntaxError as e:
        print(f"  ! could not parse python block in {where}: {e}", file=sys.stderr)
        return None


def find_function(src_file: Path, func_name: str) -> ast.FunctionDef | None:
    """The first `def func_name` found in any python block of `src_file`."""
    for _, block in py_blocks(read(src_file)):
        if f"def {func_name}" not in block:
            continue
        tree = parse_python(block, str(src_file))
        if not tree:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == func_name:
                return node
    return None


class ObjectCollector:
    """Collects `x = Class(...)`, `x.attr = v` and `x.method(...)` statements."""

    def __init__(self) -> None:
        self.objects: dict[str, Obj] = {}
        self.treasures: defaultdict[str, Obj] = defaultdict(dict)
        self.global_calls: list[Obj] = []

    def obj(self, name: str) -> Obj:
        return self.objects.setdefault(name, {"_id": name})

    def walk(self, stmts: list[ast.stmt], src_file: str, line_offset: int) -> None:
        for st in stmts:
            line = st.lineno + line_offset - 1
            if isinstance(st, ast.Try):
                self.walk(st.body, src_file, line_offset)
                for h in st.handlers:
                    self.walk(h.body, src_file, line_offset)
                self.walk(st.orelse, src_file, line_offset)
            elif isinstance(st, ast.If):
                self.walk(st.body, src_file, line_offset)
                self.walk(st.orelse, src_file, line_offset)
            elif isinstance(st, ast.For | ast.While | ast.With):
                self.walk(st.body, src_file, line_offset)
            elif isinstance(st, ast.Assign):
                for tgt in st.targets:
                    self.assign(tgt, st.value, src_file, line)
            elif isinstance(st, ast.AugAssign):
                self.augassign(st)
            elif isinstance(st, ast.Expr) and isinstance(st.value, ast.Call):
                self.call(st.value, src_file, line)

    def augassign(self, st: ast.AugAssign) -> None:
        if not (
            isinstance(st.target, ast.Attribute)
            and isinstance(st.target.value, ast.Name)
        ):
            return
        o = self.obj(st.target.value.id)
        attr = st.target.attr
        prev, val = o.get(attr), conv(st.value)
        if isinstance(prev, list) and isinstance(val, list):
            o[attr] = prev + val
        else:
            o.setdefault("_extra_" + attr, []).append(val)

    def assign(self, tgt: ast.expr, value: ast.expr, src_file: str, line: int) -> None:
        if isinstance(tgt, ast.Name):
            if (
                isinstance(value, ast.Call)
                and isinstance(value.func, ast.Name)
                and value.func.id[:1].isupper()
            ):
                o = self.obj(tgt.id)
                o["_class"] = value.func.id
                o["_file"] = src_file
                o["_line"] = line
                for kw in value.keywords:
                    if kw.arg:
                        o[kw.arg] = conv(kw.value)
                for idx, a in enumerate(value.args):
                    o[f"_arg{idx}"] = conv(a)
        elif isinstance(tgt, ast.Attribute) and isinstance(tgt.value, ast.Name):
            self.obj(tgt.value.id)[tgt.attr] = conv(value)

    def call(self, call: ast.Call, src_file: str, line: int) -> None:
        f = call.func
        args = [conv(a) for a in call.args]
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
            name, meth = f.value.id, f.attr
            if meth in ("set_desc", "set_music") and args:
                self.obj(name)["desc" if meth == "set_desc" else "music"] = args[0]
            elif meth not in ("add", "has", "in_list"):
                self.obj(name).setdefault("_calls", []).append({meth: args})
        elif isinstance(f, ast.Name):
            first = args[0] if args else None
            if f.id == "spellbook_move" and len(args) >= 2 and isinstance(first, str):
                self.obj(first[1:])["move"] = args[1]
            elif f.id == "update_location_treasures" and len(args) >= 3:
                loc = first[1:] if isinstance(first, str) else str(first)
                self.treasures[loc][str(args[1])] = args[2]
            else:
                self.global_calls.append(
                    {"func": f.id, "args": args, "file": src_file, "line": line}
                )


def resolve_copies(objects: dict[str, Obj]) -> None:
    """Resolve `e_slime_B.reward = e_slime_A.reward` style references."""
    for _ in range(3):
        for o in objects.values():
            for k, v in list(o.items()):
                m = COPY_REF.match(v) if isinstance(v, str) else None
                if m and m.group(1) in objects and m.group(2) in objects[m.group(1)]:
                    o[k] = objects[m.group(1)][m.group(2)]


def collect_objects(src: Path) -> ObjectCollector:
    col = ObjectCollector()
    for path in sorted(src.glob("initialize_variables*.rpy")):
        for line_no, block in py_blocks(read(path)):
            tree = parse_python(block, path.name)
            if tree:
                col.walk(tree.body, path.name, line_no)
    resolve_copies(col.objects)
    return col
