"""Extract structured guide data from decompiled Town of Magic scripts.

Reads the *.rpy files produced by unrpyc and writes YAML files into
walkthrough/data/generated/. Nothing here executes game code: data definitions are
read with Python's ``ast`` module and Ren'Py script is scanned line by line.

    uv run tom-extract --src path/to/decompiled/game
    uv run tom-extract --src path/to/old/decompiled/game --snapshot-only

Besides the current data, a trimmed snapshot of the tables that readers compare between
versions is written to data/generated/versions/<game version>/ (see `SNAPSHOT_FIELDS`).
The site's "Highlight changes since" switch diffs the current data against these.
"""

import argparse
import ast
import datetime
import math
import re
import sys
from collections import defaultdict
from pathlib import Path
lazy from collections.abc import Iterator

from townofmagic.paths import GENERATED
from townofmagic.walkthrough import scripts, yamlio
from townofmagic.walkthrough.achievements import collect_achievements
from townofmagic.walkthrough.attacks import attack, move_dict
from townofmagic.walkthrough.gamedata import (
    ELEMENTS,
    REF,
    collect_objects,
    conv,
    find_function,
    read,
    ref,
    strip_tags,
)
from townofmagic.walkthrough.models import SNAPSHOT_FIELDS, Obj, Reward

VAR_NAMES = {
    "money": "Coins",
    "xp_name": "XP",
    "sp_name": "SP",
    "attribute_points_name": "Attribute points",
}

# functions that decide which enemies appear in a location (file, function name)
ENEMY_PICKERS = [
    ("renpy_events_explore_find.rpy", "get_location_enemies"),
    ("renpy_events_darkworld.rpy", "location_darkworld_get_enemies"),
]


# ---------------------------------------------------------------------------
# small collectors
# ---------------------------------------------------------------------------


def collect_fusions(src: Path) -> list[Obj]:
    fn = find_function(src / "renpy_events_fusion.rpy", "print_fusion_recipe_list")
    out: list[Obj] = []
    if not fn:
        return out
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.List):
            for el in node.value.elts:
                v = conv(el)
                if isinstance(v, list) and len(v) == 3:
                    out.append({"inputs": [ref(v[0]), ref(v[1])], "result": ref(v[2])})
    return out


def _location_names(test: ast.expr, loc: list[str] | None) -> list[str] | None:
    """The locations named by an `inlocation == l_x` / `in [l_x, ...]` test."""
    if not (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "inlocation"
    ):
        return loc
    right = test.comparators[0]
    if isinstance(right, ast.Name):
        return [right.id]
    if isinstance(right, ast.List | ast.Tuple):
        return [e.id for e in right.elts if isinstance(e, ast.Name)]
    return loc


def _visit_picker(
    stmts: list[ast.stmt], loc: list[str] | None, result: dict[str, Obj]
) -> None:
    for st in stmts:
        if isinstance(st, ast.If):
            _visit_picker(st.body, _location_names(st.test, loc), result)
            _visit_picker(st.orelse, loc, result)
        elif (
            isinstance(st, ast.Return)
            and loc
            and isinstance(st.value, ast.Tuple)
            and len(st.value.elts) >= 2
        ):
            first, second = st.value.elts[0], st.value.elts[1]
            enemies = (
                [e.id for e in first.elts if isinstance(e, ast.Name)]
                if isinstance(first, ast.List)
                else []
            )
            levels = (
                [conv(e) for e in second.elts] if isinstance(second, ast.List) else []
            )
            for name in loc:
                r = result.setdefault(name, {"enemies": set(), "levels": []})
                r["enemies"].update(enemies)
                r["levels"].extend(x for x in levels if isinstance(x, int | float))
        elif hasattr(st, "body") and isinstance(st.body, list):
            _visit_picker(st.body, loc, result)


def collect_location_enemies(src: Path) -> dict[str, Obj]:
    result: dict[str, Obj] = {}
    for fname, func in ENEMY_PICKERS:
        if (src / fname).exists() and (fn := find_function(src / fname, func)):
            _visit_picker(fn.body, None, result)
    return {
        k: {
            "enemies": sorted(v["enemies"]),
            "level_min": min(v["levels"]) if v["levels"] else None,
            "level_max": max(v["levels"]) if v["levels"] else None,
        }
        for k, v in result.items()
    }


def _eval_element_test(test: ast.expr, env: dict[str, str]) -> bool:
    """Evaluate one rule of element_dmg_multiplier() for an attack/defend pair."""
    if isinstance(test, ast.BoolOp):
        vals = [_eval_element_test(v, env) for v in test.values]
        return all(vals) if isinstance(test.op, ast.And) else any(vals)
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        left = env.get(getattr(test.left, "id", ""))
        node = test.comparators[0]
        right = env.get(node.id) if isinstance(node, ast.Name) else conv(node)
        op = test.ops[0]
        if isinstance(op, ast.Eq):
            return left == right
        if isinstance(op, ast.In | ast.NotIn):
            if isinstance(right, list):
                inside = left in right
            elif isinstance(right, str):
                inside = left is not None and left in right
            else:
                raise ValueError(ast.unparse(test))
            return inside == isinstance(op, ast.In)
    raise ValueError(ast.unparse(test))


def collect_element_table(src: Path) -> dict[str, dict[str, float]]:
    """Read element_dmg_multiplier() rules into a {attack: {defend: mult}} table."""
    fn = find_function(src / "procedures.rpy", "element_dmg_multiplier")
    table = {a: dict.fromkeys(ELEMENTS, 1.0) for a in ELEMENTS}
    if not fn:
        return table
    rules: list[tuple[ast.expr, str, float]] = []
    for node in ast.walk(fn):
        if (
            isinstance(node, ast.If)
            and len(node.body) == 1
            and isinstance(node.body[0], ast.Assign)
        ):
            val = node.body[0].value
            if (
                isinstance(val, ast.BinOp)
                and isinstance(val.right, ast.Constant)
                and isinstance(val.right.value, int | float)
            ):
                rules.append((node.test, type(val.op).__name__, val.right.value))
    for a in ELEMENTS:
        for d in ELEMENTS:
            m = 1.0
            for test, op, k in rules:
                try:
                    hit = _eval_element_test(
                        test, {"attack_element": a, "defend_element": d}
                    )
                except ValueError:
                    continue
                if hit:
                    m = m * k if op == "Mult" else m / k
            table[a][d] = round(m, 3)
    return table


def collect_affinity_caps(src: Path) -> list[Obj]:
    m = re.search(
        r"define affinities_max_list\s*=\s*(\[.*?\])\s*\n\s*\n",
        read(src / "script.rpy"),
        re.DOTALL,
    )
    if not m:
        return []
    return [{"names": n, "max": v} for n, v in ast.literal_eval(m.group(1))]


# ---------------------------------------------------------------------------
# shaping into guide entities
# ---------------------------------------------------------------------------


def _source(o: Obj) -> str:
    """Where a game object is defined: `file:line`."""
    return f"{o.get('_file')}:{o.get('_line')}"


def _of_class(objects: dict[str, Obj], cls: str) -> Iterator[tuple[str, Obj]]:
    """The (id, object) pairs of one Ren'Py class (Item, Enemy, Formula, ...)."""
    return ((k, o) for k, o in objects.items() if o.get("_class") == cls)


def _strings(values: object) -> list[str]:
    """The str members of a game list (property lists may hold other nodes)."""
    return [v for v in values if isinstance(v, str)] if isinstance(values, list) else []


def _extra(o: Obj) -> Obj:
    """The `extra` dict of a game object (empty when it has none)."""
    extra = o.get("extra")
    return extra if isinstance(extra, dict) else {}


def _clean(d: Obj) -> Obj:
    return {k: v for k, v in d.items() if v not in (None, [], {})}


def shape_items(objects: dict[str, Obj]) -> dict[str, Obj]:
    items: dict[str, Obj] = {}
    for k, o in _of_class(objects, "Item"):
        props = o.get("properties") or []
        name = o.get("name")
        mv = move_dict(o.get("move")) if o.get("move") else None
        if isinstance(name, str) and name.startswith(REF):
            name = VAR_NAMES.get(name[1:])
        if mv and isinstance(name, str) and name.strip() == "Book of":
            name = f"Book of {mv['name']}"
        stats = {}
        for sk, sv in (o.get("equip_attribure_dict") or {}).items():
            label = sk[1:] if isinstance(sk, str) and sk.startswith(REF) else sk
            stats[label] = strip_tags(sv) if isinstance(sv, str) else sv
        extra = _extra(o)
        it: Obj = {
            "id": k,
            "name": name or k,
            "type": o.get("type"),
            "description": strip_tags(o.get("desc"))
            if isinstance(o.get("desc"), str)
            else None,
            "cost": o.get("cost"),
            "rarity": o.get("rarity"),
            "properties": _strings(props),
            "image": o.get("image"),
            "source": _source(o),
        }
        if "hidden" in props:
            it["hidden"] = True
        if stats:
            it["stats"] = stats
        if mv:
            it["spell"] = mv
        if extra.get("extra_cost"):
            it["craft_materials"] = [
                {"item": ref(x[0]), "qty": x[1]}
                for x in extra["extra_cost"]
                if isinstance(x, list) and ref(x[0])
            ]
        if ref(o.get("attribute")):
            it["effect_status"] = ref(o.get("attribute"))
        if o.get("pin_list"):
            pins = o["pin_list"]
            it["mastery"] = (
                [ref(p) for p in pins if ref(p)]
                if isinstance(pins, list)
                else [ref(pins)]
            )
        items[k] = _clean(it)
    return items


def _treasure_tables(tbl_by_tier: Obj) -> Obj:
    return {
        tier: [
            {
                "item": ref(i),
                "weight": v[0] if isinstance(v, list) else v,
                "max": v[2] if isinstance(v, list) and len(v) > 2 else None,
            }
            for i, v in tbl.items()
            if ref(i)
        ]
        for tier, tbl in tbl_by_tier.items()
        if isinstance(tbl, dict)
    }


def shape_locations(
    objects: dict[str, Obj], treasures: Obj, loc_enemies: dict[str, Obj]
) -> tuple[dict[str, Obj], dict[str, Obj]]:
    locs: dict[str, Obj] = {}
    worlds: dict[str, Obj] = {}
    for k, o in objects.items():
        source = _source(o)
        if o.get("_class") == "World":
            worlds[k] = {
                "id": k,
                "name": o.get("name"),
                "order": o.get("order"),
                "properties": o.get("properties"),
                "source": source,
            }
        if o.get("_class") != "Location":
            continue
        props = o.get("properties") or []
        loc: Obj = {
            "id": k,
            "name": o.get("name"),
            "world": ref(o.get("world")),
            "order": o.get("order"),
            "properties": _strings(props),
            "explorable": "explorable" in props,
            "open_hours": list(o["time_active"])
            if isinstance(o.get("time_active"), list)
            else None,
            "music": o.get("music"),
            "map_image": o.get("mapimage") or None,
            "image": o.get("image"),
            "source": source,
        }
        if k in treasures:
            loc["treasures"] = _treasure_tables(treasures[k])
        if k in loc_enemies:
            loc["enemies"] = loc_enemies[k]["enemies"]
            loc["enemy_levels"] = [
                loc_enemies[k]["level_min"],
                loc_enemies[k]["level_max"],
            ]
        locs[k] = _clean(loc)
    return locs, worlds


def _rewards(o: Obj) -> list[Reward]:
    reward: list[Reward] = []
    for r in o.get("reward") or []:
        if isinstance(r, list) and r and ref(r[0]):
            entry = Reward(item=str(ref(r[0])), qty=r[1] if len(r) > 1 else 1)
            if len(r) > 2:
                entry["chance"] = r[2]
            reward.append(entry)
    return reward


def shape_enemies(
    objects: dict[str, Obj],
    loc_enemies: dict[str, Obj],
    element_table: dict[str, dict[str, float]],
) -> dict[str, Obj]:
    found_at: defaultdict[str, list[str]] = defaultdict(list)
    for loc, v in loc_enemies.items():
        for enemy_id in v["enemies"]:
            found_at[enemy_id].append(loc)
    out: dict[str, Obj] = {}
    for k, o in _of_class(objects, "Enemy"):
        props = _strings(o.get("properties"))
        elements = [p for p in props if p in ELEMENTS]
        attacks = [a for m in (o.get("moves") or []) if (a := attack(m))]
        extra = _extra(o)
        kind = "ally" if "ally" in props else ("enemy" if "enemy" in props else None)
        e: Obj = {
            "id": k,
            "name": o.get("name"),
            "kind": kind,
            "elements": elements or ["Normal"],
            "properties": [p for p in props if p not in ELEMENTS],
            "speed": o.get("speed"),
            "sprite": o.get("image"),
            "strengths": [ref(x) or x for x in (o.get("strengths") or [])],
            "weaknesses": [ref(x) or x for x in (o.get("weaknesses") or [])],
            "reward": _rewards(o),
            "found_at": sorted(found_at.get(k, [])),
            "original_name": extra.get("original_name"),
            "attacks": attacks,
            "source": _source(o),
        }
        if elements:
            e["damage_taken"] = {
                a: round(math.prod(element_table[a][d] for d in elements), 3)
                for a in ELEMENTS
            }
        out[k] = _clean(e)
    return out


def shape_formulas(objects: dict[str, Obj]) -> dict[str, Obj]:
    out: dict[str, Obj] = {}
    for k, o in _of_class(objects, "Formula"):
        ings = [
            {"item": ref(x[0]), "qty": x[1] if len(x) > 1 else 1}
            for x in o.get("ingredients") or []
            if isinstance(x, list) and ref(x[0])
        ]
        out[k] = {
            "id": k,
            "result": ref(o.get("result")),
            "ingredients": ings,
            "alchemy_level": o.get("level"),
            "properties": o.get("properties"),
            "source": _source(o),
        }
    return out


def shape_statuses(objects: dict[str, Obj]) -> dict[str, Obj]:
    out: dict[str, Obj] = {}
    for k, o in _of_class(objects, "Status"):
        s = {
            "id": k,
            "name": o.get("name"),
            "description": strip_tags(o.get("bookdesc") or o.get("desc") or None),
            "properties": o.get("properties"),
            "source": _source(o),
        }
        out[k] = {kk: vv for kk, vv in s.items() if vv not in (None, "", [])}
    return out


def shape_attributes(objects: dict[str, Obj]) -> dict[str, Obj]:
    return {
        k: {
            "id": k,
            "name": o.get("name"),
            "max": o.get("max_value"),
            "source": _source(o),
        }
        for k, o in _of_class(objects, "Attribute")
    }


def shape_pins(objects: dict[str, Obj]) -> dict[str, Obj]:
    out: dict[str, Obj] = {}
    for k, o in _of_class(objects, "Pin"):
        d = {
            kk: (strip_tags(vv) if isinstance(vv, str) else vv)
            for kk, vv in o.items()
            if not kk.startswith("_") and isinstance(vv, str | int | float)
        }
        d["id"] = k
        d["source"] = _source(o)
        out[k] = d
    return out


def shape_characters(objects: dict[str, Obj], caps: list[Obj]) -> dict[str, Obj]:
    """Relationship characters: affinity caps and the enemy object that shows them."""
    by_original: dict[str, str] = {}
    for k, o in objects.items():
        ex = _extra(o)
        on = ex.get("original_name")
        if o.get("_class") == "Enemy" and isinstance(on, str):
            by_original.setdefault(on.lower(), k)
    chars: dict[str, Obj] = {}
    for c in caps:
        eid = next((by_original[n] for n in c["names"] if n in by_original), None)
        if not eid:
            eid = next(("e_" + n for n in c["names"] if "e_" + n in objects), None)
        key = eid or "e_" + c["names"][0]
        chars[key] = {
            "id": key,
            "names": c["names"],
            "display_name": objects.get(key, {}).get("name") or c["names"][-1].title(),
            "affinity_max": c["max"],
            "story_flag": "event_" + key[2:] if key.startswith("e_") else None,
        }
    return chars


_SHOP_PLUMBING = (
    r"\.count\(\) < inventory_get_total_items_showing|^not (related_)?item_exists\("
)


def shape_shops(objects: dict[str, Obj], effects: list[Obj]) -> dict[str, Obj]:
    shops: dict[str, Obj] = {}
    for k, o in objects.items():
        if o.get("_class") == "Inventory" and k.endswith("_shop"):
            shops[k] = {"id": k, "name": o.get("name"), "stock": []}
    for k, o in objects.items():
        ex = o.get("extra")
        if k in shops and isinstance(ex, dict) and ref(ex.get("shop_location")):
            shops[k]["location"] = ref(ex.get("shop_location"))
    seen: set[tuple[str, str]] = set()
    for e in effects:
        if e["kind"] != "shop_add":
            continue
        shop, item = e["args"][0], e["args"][1]
        if shop not in shops or (shop, item) in seen:
            continue
        seen.add((shop, item))
        conds = [
            c
            for c in scripts.split_and(e["conds"])
            if not re.search(_SHOP_PLUMBING + item + r"\)$", c)
        ]
        shops[shop]["stock"].append(
            {"item": item, "conditions": conds, "source": f"{e['file']}:{e['line']}"}
        )
    return shops


# ---------------------------------------------------------------------------
# events
# ---------------------------------------------------------------------------


def _effect_record(e: Obj, events: dict[str, Obj]) -> tuple[str, Obj] | None:
    """The event-table entry (list name, fields) that one scanned effect produces."""
    k, a, lab = e["kind"], e["args"], e["label"]
    simple: dict[str, tuple[str, Obj]] = {
        "flag": ("story_flags", {"flag": a[0], "value": a[1] if len(a) > 1 else None}),
        "item_removed": ("items_lost", {"item": a[0]}),
        "unlock": ("unlocks", {"area": a[0]}),
        "lock": ("locks", {"area": a[0]}),
        "crossrel": ("cross_flags", {"flag": a[0]}),
        "ally": ("allies_gained", {"character": a[0]}),
        "achievement": ("achievements", {"name": a[0]}),
        "var_set": ("var_sets", {"var": a[0], "key": a[1] if len(a) > 1 else None}),
    }
    if k in simple:
        return simple[k]
    if k.startswith("affinity"):
        default = 0.1 if k != "affinity_set" else None
        rec: Obj = {
            "character": a[0],
            "op": k.split("_")[1],
            "value": float(a[1]) if a[1] not in (None, "") else default,
        }
        if len(a) > 2 and a[2]:
            rec["slot"] = int(a[2])
        return "affinity", rec
    if k == "item":
        return "items_gained", {"item": a[0], "qty": int(a[1]) if a[1] else 1}
    if k == "schedule":
        return "schedules", {"event": a[1], "location": a[0].strip('"')}
    if k in ("call", "jump"):
        tgt = a[0].split(".")[0]
        if tgt != lab and tgt in events and tgt.startswith(("events", "fortune")):
            return "leads_to", {"event": tgt}
    return None


def _add_launch(events: dict[str, Obj], e: Obj) -> None:
    """Record where else an event is started: the label (if any) and what must hold."""
    target = e["args"][0]
    if target not in events or e["label"] == target:
        return
    site: Obj = {"from": e["label"], "source": f"{e['file']}:{e['line']}"}
    if e["conds"]:
        site["when"] = scripts.split_and(e["conds"])
    sites = events[target].setdefault("launched_from", [])
    if site not in sites:
        sites.append(site)


def shape_events(
    labels: dict[str, Obj], effects: list[Obj], sched: list[Obj]
) -> dict[str, Obj]:
    """One entry per top-level event label with triggers and effects."""
    events: dict[str, Obj] = {}
    scheduled = {s["event"] for s in sched}
    for name, info in labels.items():
        if "." in name:
            continue
        if info["file"].startswith("renpy_events") or name in scheduled:
            events[name] = {"id": name, "file": info["file"], "line": info["line"]}
    for s in sched:
        ev = events.setdefault(s["event"], {"id": s["event"]})
        own = (
            f"not scheduler_has_run('{s['event']}')",
            f'not scheduler_has_run("{s["event"]}")',
        )
        ev.setdefault("triggers", []).append(
            {
                "action": s["action"],
                "location": s["location"],
                "priority": s["priority"],
                "conditions": [c for c in s["conditions"] if c not in own],
                "source": f"scheduler.rpy:{s['line']}",
            }
        )
    for e in effects:
        if e["kind"] == "launch":
            _add_launch(events, e)
            continue
        if not e["label"] or e["label"] not in events:
            continue
        rec = _effect_record(e, events)
        if not rec:
            continue
        key, val = rec
        if e["conds"]:
            val["when"] = scripts.split_and(e["conds"])
        val["line"] = e["line"]
        lst = events[e["label"]].setdefault(key, [])
        sig = {kk: vv for kk, vv in val.items() if kk != "line"}
        if all({kk: vv for kk, vv in x.items() if kk != "line"} != sig for x in lst):
            lst.append(val)
    return events


# ---------------------------------------------------------------------------
# output
# ---------------------------------------------------------------------------


def dump(path: Path, data: object, header: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + yamlio.dump_yaml(data), encoding="utf-8", newline="\n")


def snapshot_tables(outputs: dict[str, object]) -> dict[str, Obj]:
    """The trimmed tables stored per game version."""
    snap: dict[str, Obj] = {}
    for table, fields in SNAPSHOT_FIELDS.items():
        rows = outputs.get(table)
        if not isinstance(rows, dict):
            continue
        snap[table] = {
            rid: {f: row[f] for f in fields if f in row} for rid, row in rows.items()
        }
    return snap


def modded_scripts(game: Path) -> list[str]:
    """Loose .rpy/.rpyc under `game` that shadow a script inside a .rpa archive.

    Ren'Py prefers loose files over archives, so such a folder is modded and its
    extracted data would not be the developer's.
    """
    from townofmagic.walkthrough.rpa import read_index  # noqa: PLC0415

    packed: set[str] = set()
    for rpa in game.glob("*.rpa"):
        packed |= {
            n.rsplit(".", 1)[0]
            for n in read_index(rpa)
            if n.endswith((".rpy", ".rpyc"))
        }
    loose = {
        p.relative_to(game).with_suffix("").as_posix()
        for ext in ("*.rpy", "*.rpyc")
        for p in game.rglob(ext)
    }
    return sorted(loose & packed)


def check_not_modded(game: Path, *, allow_modded: bool) -> str:
    """Refuse a modded game folder; returns the source kind for _meta.yaml."""
    shadow = modded_scripts(game)
    if not shadow:
        return "archive"
    if not allow_modded:
        raise SystemExit(
            f"{game} is modded: {len(shadow)} loose scripts override the archive "
            f"(e.g. {', '.join(shadow[:3])}). Use a vanilla game folder, or pass "
            "--allow-modded."
        )
    return "loose (modded, allowed)"


def game_version(src: Path, override: str | None) -> str:
    if override:
        return override
    m = re.search(r'config\.version\s*=\s*"([^"]+)"', read(src / "options.rpy"))
    return m.group(1) if m else "unknown"


def build_outputs(src: Path) -> dict[str, object]:
    print("collecting object definitions ...")
    col = collect_objects(src)
    print(f"  {len(col.objects)} objects")
    print("scanning event scripts ...")
    labels: dict[str, Obj] = {}
    effects: list[Obj] = []
    for path in sorted(src.glob("*.rpy")):
        lab, eff = scripts.scan_script(path, path.name)
        labels.update(lab)
        effects.extend(eff)
    print(f"  {len(labels)} labels, {len(effects)} effect statements")
    sched = scripts.collect_scheduler(src)
    print(f"  {len(sched)} scheduler rules")
    loc_enemies = collect_location_enemies(src)
    element_table = collect_element_table(src)
    locations, worlds = shape_locations(col.objects, col.treasures, loc_enemies)
    return {
        "items": shape_items(col.objects),
        "locations": locations,
        "worlds": worlds,
        "enemies": shape_enemies(col.objects, loc_enemies, element_table),
        "achievements": collect_achievements(src),
        "formulas": shape_formulas(col.objects),
        "statuses": shape_statuses(col.objects),
        "attributes": shape_attributes(col.objects),
        "masteries": shape_pins(col.objects),
        "characters": shape_characters(col.objects, collect_affinity_caps(src)),
        "shops": shape_shops(col.objects, effects),
        "events": shape_events(labels, effects, sched),
        "fusions": collect_fusions(src),
        "quest_log": scripts.collect_quest_log(src),
        "fortune_hints": scripts.collect_fortune_hints(src),
        "elements": element_table,
    }


def run(
    src: Path,
    out: Path,
    *,
    version: str | None = None,
    snapshot: bool = True,
    snapshot_only: bool = False,
    source: str = "unknown",
) -> None:
    """Extract `src` (decompiled scripts) into `out`, and the version snapshot."""
    ver = game_version(src, version)
    print("game version:", ver)
    outputs = build_outputs(src)
    header = (
        f"# GENERATED by tom-extract from Town of Magic {ver} - do not edit by hand.\n"
    )
    if snapshot or snapshot_only:
        for table, rows in snapshot_tables(outputs).items():
            dump(out / "versions" / ver / f"{table}.yaml", rows, header)
    if snapshot_only:
        return
    meta: Obj = {
        "game_version": ver,
        "extracted": datetime.date.today().isoformat(),
        "source": source,
        "counts": {
            name: len(data)
            for name, data in outputs.items()
            if isinstance(data, (dict, list))
        },
    }
    for name, data in outputs.items():
        dump(out / f"{name}.yaml", data, header)
    dump(out / "_meta.yaml", meta, header)
    for k, v in meta["counts"].items():
        print(f"  {k:14s} {v}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", required=True, type=Path, help="decompiled game/ folder")
    ap.add_argument("--out", type=Path, default=GENERATED)
    ap.add_argument("--game-version", default=None)
    ap.add_argument(
        "--snapshot-only",
        action="store_true",
        help="only write versions/<version>/ (for an older game version)",
    )
    ap.add_argument("--no-snapshot", action="store_true")
    ap.add_argument("--game", type=Path, help="the game/ folder --src came from")
    ap.add_argument("--allow-modded", action="store_true")
    a = ap.parse_args(argv)
    source = (
        check_not_modded(a.game, allow_modded=a.allow_modded) if a.game else "unknown"
    )
    run(
        a.src,
        a.out,
        version=a.game_version,
        snapshot=not a.no_snapshot,
        snapshot_only=a.snapshot_only,
        source=source,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
