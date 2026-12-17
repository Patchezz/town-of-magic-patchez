"""Tier 1: checks the patch file against the facts snapshot. No game needed."""

import ast
import re
import textwrap
import types
from pathlib import Path
from typing import Any

import pytest

from townofmagic.mclg import lust
from townofmagic.mclg.sim import Env, fmt, run_item_block

type Target = dict[str, Any]
type Snapshot = dict[str, Any]

PATCH = Path(__file__).resolve().parents[1] / "game" / "zz_mclg_patch.rpy"
TEXT = PATCH.read_text(encoding="utf-8")
LINES = TEXT.split("\n")


def block_after(header: str, indent: int) -> str:
    """Body (lines indented deeper than `indent`) after the line starting `header`."""
    i = next(k for k, ln in enumerate(LINES) if ln.startswith(header))
    out = []
    for ln in LINES[i + 1 :]:
        if ln.strip() and len(ln) - len(ln.lstrip()) <= indent:
            break
        out.append(ln)
    return textwrap.dedent("\n".join(out))


INIT = block_after("init 999 python:", 0)
CLOTHES = block_after(
    "    python:", 4
)  # first python: block (inside the clothes label)


@pytest.fixture(scope="module")
def env() -> Env:
    """Namespace with the patch's tables and helper functions loaded."""
    e = Env()
    for node in ast.parse(INIT).body:
        if isinstance(node, (ast.Import, ast.FunctionDef, ast.Assign)):
            exec(compile(ast.Module([node], []), "<patch>", "exec"), e)
    return e


def targets(snapshot: Snapshot, kind: str) -> list[Target]:
    return [t for t in snapshot["targets"] if t["kind"] == kind]


def test_patch_parses() -> None:
    ast.parse(INIT)
    ast.parse(CLOTHES)
    for m in re.finditer(r"^\s+\$ (.*)$", TEXT, re.MULTILINE):
        ast.parse(m.group(1))


def test_snapshot_has_no_missing_targets(snapshot: Snapshot) -> None:
    bad = [
        t
        for t in snapshot["targets"]
        if t["original"] == "<missing>" or t.get("count", 1) is None
    ]
    assert not bad, (
        "targets missing from this game version (renamed/removed?): "
        + ", ".join(f"{t['kind']}:{t['object']}" for t in bad)
    )


def test_rewards(snapshot: Snapshot, env: Env) -> None:
    tgt = {t["object"]: t for t in targets(snapshot, "reward")}
    assert set(tgt) == set(env["MCLG_REWARD_ENEMIES"]), (
        "patch and snapshot disagree on which enemies change"
    )
    for name, t in tgt.items():
        original = eval(t["original"], env)
        got = env["mclg_scale_reward"](original, env["MCLG_SOUL_GEMS"].get(name))
        assert fmt(got) == t["expected"], name
    assert set(env["MCLG_SOUL_GEMS"]) <= set(tgt)


def test_new_items(snapshot: Snapshot, env: Env) -> None:
    items: dict[str, dict[str, Any]] = {}
    for t in targets(snapshot, "new_item"):
        items.setdefault(t["object"], {})[t["attribute"]] = t["expected"]
    got = run_item_block(CLOTHES, list(items))
    assert set(got) == set(items)
    for name, attrs in items.items():
        assert set(got[name]) == set(attrs), f"{name}: attributes differ"
        for attr, expected in attrs.items():
            assert fmt(got[name][attr]) == expected, f"{name}.{attr}"
    assert all(t["original"] == "<undefined>" for t in targets(snapshot, "new_item"))


def test_constants(snapshot: Snapshot, env: Env) -> None:
    want = {
        (t["object"], int(t["original"]), int(t["expected"]), t["count"])
        for t in targets(snapshot, "const")
    }
    assert {tuple(x) for x in env["MCLG_CONST_PATCHES"]} == want


def test_const_helper_works(env: Env) -> None:
    def f(a: int) -> list[int]:
        return [(10000 - a), 5]

    helper = env["mclg_patch_int_const"]
    env["renpy"] = type("R", (), {"write_log": staticmethod(lambda m: None)})
    assert helper(f, 10000, 4000, 1)
    assert f(1) == [3999, 5]
    assert not helper(f, 7, 8, 1)  # wrong count: left alone


def test_about(snapshot: Snapshot, env: Env) -> None:
    (t,) = targets(snapshot, "about")
    assert env["MCLG_ABOUT_ANCHOR"] == t["anchor"]
    assert t["expected"] in env["MCLG_ABOUT_INSERT"]


def test_reset_day(snapshot: Snapshot, env: Env) -> None:
    want: dict[str, list[tuple[Any, Any]]] = {}
    for t in snapshot["targets"]:
        if t["kind"] == "reset_day_guard":
            want[t["object"]] = []
        elif t["kind"] == "reset_day_op":
            want[t["attribute"]].append((t["expected"], t["object"]))
    got = {g: [tuple(o) for o in ops] for g, ops in env["MCLG_RESET_DAY"]}
    assert got == want


def test_label_overrides_cover_wrapped_labels() -> None:
    for label in (
        "initialize_variables_enemies",
        "initialize_variables_clothes",
        "reset_day",
    ):
        assert f'"{label}": "mclg_{label}"' in TEXT
        assert re.search(rf"^label mclg_{label}\b", TEXT, re.MULTILINE)


def test_patch_targets_exist_in_snapshot(snapshot: Snapshot, env: Env) -> None:
    known = {t["object"] for t in snapshot["targets"]} | {
        t["attribute"] for t in snapshot["targets"] if t["kind"] == "reset_day_op"
    }
    used = (
        set(env["MCLG_REWARD_ENEMIES"])
        | set(env["MCLG_SOUL_GEMS"])
        | {c[0] for c in env["MCLG_CONST_PATCHES"]}
        | {env["MCLG_GLACE"][0]}
    )
    for guard, ops in env["MCLG_RESET_DAY"]:
        used |= {guard} | {n for _, n in ops}
    assert not (used - known), (
        f"patch touches names that are not in the snapshot: {sorted(used - known)}"
    )


# --- the new targets: shared rewards, Glace, enemy lust -------------------------------


def test_shared_reward_variants_follow_their_source(
    snapshot: Snapshot, env: Env
) -> None:
    base = {t["object"]: t for t in targets(snapshot, "reward")}
    shared = targets(snapshot, "reward_shared")
    assert shared, (
        "colour variants (e_slime_B ...) reuse the reward list of the base enemy"
    )
    for t in shared:
        assert t["source"] in base, t
        assert t["expected"] == base[t["source"]]["expected"], t["object"]
        assert t["original"] == base[t["source"]]["original"], t["object"]


def test_glace(snapshot: Snapshot, env: Env) -> None:
    (t,) = targets(snapshot, "extra_value")
    enemy, key, value = env["MCLG_GLACE"]
    assert (t["object"], t["attribute"]) == (enemy, f"extra[{key}]")
    assert float(t["expected"]) == value
    assert float(t["original"]) == 1.5, (
        "the game changed Glace's HP: revisit the change"
    )


def test_lust_rule_matches_the_scanned_attacks(snapshot: Snapshot, env: Env) -> None:
    """The patch doubles every move with the field; the snapshot lists what a scan of
    the game finds. They must agree on the field and the factor."""
    assert env["MCLG_LUST_FIELD"] == lust.FIELD
    assert env["MCLG_LUST_MULT"] == lust.MULT
    found = targets(snapshot, "lust")
    assert found, "the scan found no attack with the lust field"
    for t in found:
        got = [float(v) for v in t["expected"].split(",")]
        want = [float(v) * env["MCLG_LUST_MULT"] for v in t["original"].split(",")]
        assert got == want, t["object"]
    assert len({(t["object"], t["attribute"]) for t in found}) == len(found)


def move_line(attack: str, extra: str) -> str:
    """A move tuple as the game's script writes it, on one line."""
    return f'  (100,0,"{attack}","",[],0,None,"Normal",[],0,100,0,0,0,None,{extra},""),'


def test_lust_scan_reads_both_ways_the_game_sets_moves() -> None:
    lust_10, lust_15, lust_7 = (
        '{"activearousalinc":' + n + "}" for n in ("10.0", "15", "7")
    )
    text = "\n".join(
        [
            "e_a.moves = [",
            move_line("_fuck", lust_10),
            move_line("_bash", '{"x":1}'),
            "]",
            "initialize_enemy_moves(e_b,[",
            move_line("_suck", lust_15),
            "])",
            'e_c.extra = {"activearousalinc":99}',  # not a move
            move_line("_not_mine", lust_7),  # after another assignment: no owner
            "extra_moves.append("
            + move_line("_copy", lust_7).strip().rstrip(",")
            + ")",
        ]
    )
    got = [(a.enemy, a.attack, a.value) for a in lust.scan_text(text)]
    assert got == [("e_a", "_fuck", "10.0"), ("e_b", "_suck", "15")]
    assert lust.scaled("10.0") == "20.0"
    assert lust.scaled("15") == "30"


# --- the logic, run against a fake game (no Ren'Py needed) -----------------------


class Enemy:
    reward: Any
    moves: Any
    extra: Any

    def __init__(
        self, reward: object = None, moves: object = None, extra: object = None
    ) -> None:
        self.reward, self.moves, self.extra = reward, moves, extra


def move(attack: str, extra: dict[str, Any]) -> tuple[Any, ...]:
    return (
        100,
        0,
        attack,
        "",
        [],
        0,
        None,
        "Normal",
        [],
        0,
        100,
        0,
        0,
        0,
        None,
        extra,
        "",
    )


def game_functions() -> tuple[Any, Any]:
    """Fresh stand-ins for the game's two functions with the 10000 (the patch rewrites
    their bytecode, so every fake game needs its own)."""

    def explore_vars(a: int) -> int:
        return 10000 - a

    def location_get_treasure_tuple(a: int) -> list[int]:
        return [10000 - a, 5]

    return explore_vars, location_get_treasure_tuple


class Fake:
    """A fake game with just enough for the patch: names the patch uses from `store`."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.screens: set[str] = set()
        coin, xp, sp, gem = (
            types.SimpleNamespace(n=n) for n in ("coin", "xp", "sp", "gem")
        )
        self.items = (coin, xp, sp, gem)
        explore, treasure = game_functions()
        self.store = types.SimpleNamespace(
            explore_vars=explore, location_get_treasure_tuple=treasure, mclg_state={}
        )
        self.persistent = types.SimpleNamespace(mclg_flags=None)
        self.renpy = types.SimpleNamespace(
            write_log=self.write_log,
            save_persistent=lambda: self.calls.append(("save_persistent", None)),
            restart_interaction=lambda: self.calls.append(("restart", None)),
            get_screen=self.get_screen,
            show_screen=self.screens.add,
        )
        self.config = types.SimpleNamespace(
            after_load_callbacks=[], interact_callbacks=[], label_overrides={}
        )
        self.ns: dict[str, Any] = {
            "store": self.store,
            "persistent": self.persistent,
            "renpy": self.renpy,
            "config": self.config,
            "gui": types.SimpleNamespace(about="x {b}French Translations by{/b} y"),
            "Enemy": Enemy,
            "i_coin": coin,
            "i_xp": xp,
            "i_sp": sp,
            "i_soul_gem": gem,
            "item_exists": lambda i: True,
            "inventory": "inv",
            "inventory_add": lambda inv, i: self.calls.append(("add", i)),
            "inventory_rem": lambda inv, i: self.calls.append(("rem", i)),
        }
        for k in [
            "i_bra",
            "i_hackbra",
            "i_topless",
            "i_bottomless",
            "i_nude",
            "i_barefoot",
            "i_braless",
            "i_commando",
            "i_speedster",
            "i_demonicbra",
            "i_demonicbraonly",
            "i_panties",
            "i_pantiesonly",
            "i_demonicpanties",
            "i_demonicpantiesonly",
        ]:
            setattr(self.store, k, k)
        for k in (
            "coin",
            "xp",
            "sp",
            "soul_gem",
        ):  # the patch reads these from the store
            setattr(self.store, f"i_{k}", self.ns[f"i_{k}"])
        self.ns["__builtins__"] = __builtins__
        exec(compile(INIT, "<patch>", "exec"), self.ns)  # the whole init block

    def write_log(self, message: str) -> None:
        self.calls.append(("log", message))

    def get_screen(self, name: str) -> object | None:
        return object() if name in self.screens else None

    def __getattr__(self, name: str) -> Any:  # noqa: ANN401 - fake.mclg_sync_all() etc.
        return self.ns[name]

    def reward(self, *nums: int, gems: int | None = None) -> list[tuple[Any, int]]:
        coin, xp, sp, gem = self.items
        out = [(coin, nums[0]), (xp, nums[1]), (sp, nums[2])]
        return out + ([(gem, gems)] if gems is not None else [])

    def enemy(self, name: str, **kw: object) -> Enemy:
        e = Enemy(**kw)
        setattr(self.store, name, e)
        return e


@pytest.fixture
def fake() -> Fake:
    return Fake()


def vals(reward: list[tuple[Any, Any]]) -> list[Any]:
    return [n for _item, n in reward]


def test_rewards_follow_the_switches_and_can_be_undone(fake: Fake) -> None:
    a = fake.enemy("e_undead_A", reward=fake.reward(10, 100, 30, gems=5))
    b = fake.enemy("e_slime_A", reward=fake.reward(8, 60, 30))
    shared = fake.enemy("e_undead_B", reward=a.reward)  # a colour variant: same list
    fake.mclg_sync_all()
    assert vals(a.reward) == [15.0, 150.0, 45.0, 8]
    assert vals(b.reward) == [12.0, 90.0, 45.0]
    assert shared.reward is a.reward and vals(shared.reward) == vals(a.reward)
    fake.mclg_sync_all()  # idempotent: twice is not x2.25
    assert vals(a.reward) == [15.0, 150.0, 45.0, 8]
    fake.mclg_set("soul_gems", False)
    fake.mclg_sync_all()
    assert vals(a.reward) == [15.0, 150.0, 45.0, 5]
    fake.mclg_set("rewards", False)
    fake.mclg_sync_all()
    assert vals(a.reward) == [10, 100, 30, 5] and vals(b.reward) == [8, 60, 30]
    assert vals(shared.reward) == [10, 100, 30, 5]
    fake.mclg_set("rewards", True)
    fake.mclg_set("soul_gems", True)
    fake.mclg_sync_all()
    assert vals(a.reward) == [15.0, 150.0, 45.0, 8]


def test_rewards_are_applied_once_after_the_game_reinitialises_an_enemy(
    fake: Fake,
) -> None:
    a = fake.enemy("e_slime_A", reward=fake.reward(8, 60, 30))
    fake.mclg_sync_all()
    assert vals(a.reward) == [12.0, 90.0, 45.0]
    a.reward = fake.reward(
        8, 60, 30
    )  # initialize_variables_enemies([a]) ran: vanilla again
    fake.mclg_forget([a])
    fake.mclg_sync_all()
    assert vals(a.reward) == [12.0, 90.0, 45.0]  # not 18.0
    fake.mclg_set("rewards", False)
    fake.mclg_sync_all()
    assert vals(a.reward) == [8, 60, 30]


def test_forget_with_an_empty_list_means_everything_was_reset(fake: Fake) -> None:
    a = fake.enemy("e_slime_A", reward=fake.reward(8, 60, 30))
    fake.mclg_sync_all()
    a.reward = fake.reward(8, 60, 30)
    fake.mclg_forget([])
    fake.mclg_sync_all()
    assert vals(a.reward) == [12.0, 90.0, 45.0]


def test_lust_doubles_only_moves_with_the_field_and_undoes(fake: Fake) -> None:
    e1 = {"activearousalinc": 10.0, "other": 1}
    e2 = {"targetarousalbottominc": 24.5}
    a = fake.enemy("e_spider_A", moves=[move("_pussy_fuck", e1), move("_rub", e2)])
    shared = fake.enemy("e_spider_B", moves=a.moves)  # variant: same moves, same dicts
    fake.mclg_sync_all()
    assert e1["activearousalinc"] == 20.0 and e1["other"] == 1
    assert e2 == {"targetarousalbottominc": 24.5}
    fake.mclg_sync_all()
    assert e1["activearousalinc"] == 20.0  # once, though two enemies hold the dict
    assert shared.moves[0][15] is e1
    fake.mclg_set("lust", False)
    fake.mclg_sync_all()
    assert e1["activearousalinc"] == 10.0
    fake.mclg_set("lust", True)
    fake.mclg_sync_all()
    assert e1["activearousalinc"] == 20.0


def test_lust_after_reinit_and_for_odd_moves(fake: Fake) -> None:
    fake.enemy("e_x", moves=["a string", (1, 2), None])  # nothing to do, nothing thrown
    fake.enemy("e_y", moves=None)
    e1 = {"activearousalinc": 10.0}
    a = fake.enemy("e_a", moves=[move("_fuck", e1)])
    fake.mclg_sync_all()
    fresh = {"activearousalinc": 10.0}
    a.moves = [move("_fuck", fresh)]  # re-initialised
    fake.mclg_forget([a])
    fake.mclg_sync_all()
    assert fresh["activearousalinc"] == 20.0


def test_glace_switch(fake: Fake) -> None:
    g = fake.enemy("e_icearmorglace", extra={"maxhp_multi": 1.5, "x": 1})
    fake.mclg_sync_all()
    assert g.extra == {"maxhp_multi": 1.1, "x": 1}
    fake.mclg_set("glace", False)
    fake.mclg_sync_all()
    assert g.extra == {"maxhp_multi": 1.5, "x": 1}
    fake.mclg_set("glace", True)
    fake.mclg_sync_all()
    assert g.extra["maxhp_multi"] == 1.1


def test_treasure_swaps_the_code_back_and_forth(fake: Fake) -> None:
    f = fake.store.explore_vars
    assert f(1) == 3999, "patched when the mod loads"
    fake.mclg_set("treasure", False)
    fake.mclg_sync_all()
    assert f(1) == 9999 and fake.store.location_get_treasure_tuple(1) == [9999, 5]
    fake.mclg_set("treasure", True)
    fake.mclg_sync_all()
    assert f(1) == 3999 and fake.store.location_get_treasure_tuple(1) == [3999, 5]


def test_outfits_are_only_given_while_the_switch_is_on(fake: Fake) -> None:
    fake.mclg_set("outfits", False)
    fake.mclg_reset_day_items()
    assert not [c for c in fake.calls if c[0] in ("add", "rem")]
    fake.mclg_set("outfits", True)
    fake.mclg_reset_day_items()
    assert ("add", "i_topless") in fake.calls and ("rem", "i_nude") in fake.calls


def test_switches_default_on_and_are_stored_in_persistent(fake: Fake) -> None:
    assert all(fake.mclg_on(k) for k, _t, _d in fake.MCLG_FEATURES)
    fake.mclg_toggle("glace")
    assert fake.persistent.mclg_flags == {"glace": False}
    assert not fake.mclg_on("glace") and fake.mclg_on("lust")
    assert ("save_persistent", None) in fake.calls and ("restart", None) in fake.calls
    fake.mclg_set_all(False)
    assert not any(fake.mclg_on(k) for k, _t, _d in fake.MCLG_FEATURES)
    fake.mclg_set_all(True)
    assert all(fake.mclg_on(k) for k, _t, _d in fake.MCLG_FEATURES)


def test_a_broken_sync_step_never_throws_into_the_game(fake: Fake) -> None:
    fake.enemy("e_slime_A", reward=object())  # not a list
    fake.enemy("e_icearmorglace", extra="not a dict")
    fake.mclg_sync_all()  # must not raise
    delattr(fake.store, "explore_vars")
    fake.mclg_sync_all()
    assert any(c[0] == "log" and "failed" in c[1] for c in fake.calls)


def test_the_menu_button_shows_with_any_game_menu_screen(fake: Fake) -> None:
    fake.mclg_interact()
    assert "mclg_menu_button" not in fake.screens, "not in the game itself"
    fake.screens.add("preferences")
    fake.mclg_interact()
    assert "mclg_menu_button" in fake.screens
    assert fake.mclg_interact in fake.config.interact_callbacks
    assert fake.mclg_sync_all in fake.config.after_load_callbacks


def test_every_menu_screen_the_button_listens_for_exists_in_the_game_list(
    env: Env,
) -> None:
    assert "mclg_menu" in env["MCLG_MENU_SCREENS"]
    assert {"preferences", "save", "load"} <= set(env["MCLG_MENU_SCREENS"])
    keys = [k for k, _t, _d in env["MCLG_FEATURES"]]
    assert keys == ["rewards", "soul_gems", "treasure", "outfits", "glace", "lust"]
    assert re.search(r"^screen mclg_menu\(\):", TEXT, re.MULTILINE)
    assert re.search(r"^screen mclg_menu_button\(\):", TEXT, re.MULTILINE)
    assert re.search(r"^default persistent\.mclg_flags", TEXT, re.MULTILINE)
    assert re.search(r"^default mclg_state", TEXT, re.MULTILINE)
