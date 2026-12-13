"""tom-trace: which scenes can be missed, proven from the extracted event data."""

from townofmagic.walkthrough import trace
lazy from townofmagic.walkthrough.models import Obj


def _stage(op: str, n: int) -> str:
    return f"flag_list.get_value_prefixnum('event_a') {op} {n}"


def _scene(cond: str, sets: str | None = None, **extra: object) -> Obj:
    ev: Obj = {"triggers": [{"location": "l_x", "conditions": [cond], "source": "t"}]}
    if sets:
        when: list[str] = []
        ev["story_flags"] = [{"flag": "event_a", "value": sets, "when": when}]
    ev.update(extra)
    return ev


def test_windows_parse_all_operators() -> None:
    got = trace.parse_windows([_stage("==", 2), _stage("<=", 5), _stage(">=", 1)])
    assert got == {"event_a": (2, 2)}
    assert trace.parse_windows([_stage("<", 3)]) == {"event_a": (-trace.INF, 2)}


def test_a_chain_from_stage_zero_is_proven() -> None:
    events = {
        "first": _scene(_stage("==", 0), "1_a"),
        "second": _scene(_stage("==", 1), "2_b"),
    }
    t = trace.Trace(events)
    assert t.judge("first").status == "always"
    assert t.judge("second").status == "always"


def test_a_stage_nobody_sets_is_not_proven() -> None:
    t = trace.Trace({"lonely": _scene(_stage("==", 3), "4_x")})
    verdict = t.judge("lonely")
    assert verdict.status == "unverified"
    assert "is set only by" in verdict.why


def test_rival_that_skips_the_scene_is_found() -> None:
    events = {
        "s": _scene(_stage("==", 0), "1_done"),
        "rival": _scene(_stage("<=", 0), "5_skipped"),
    }
    verdict = trace.Trace(events).judge("s")
    assert verdict.status == "unverified"
    assert "rival" in verdict.why


def test_scene_needing_an_unproven_scene_is_not_proven() -> None:
    events = {
        "s": _scene("scheduler_has_run('ghost_scene')"),
        "ghost_scene": {"id": "ghost_scene"},  # nothing starts it
    }
    verdict = trace.Trace(events).judge("s")
    assert verdict.status == "unverified"
    assert "ghost_scene" in verdict.why


def test_conditions_it_cannot_read_keep_a_scene_unverified() -> None:
    for cond in ('menu choice "Yes"', "a() or b()", "affinity_get(e_x) == 8.9"):
        verdict = trace.Trace({"s": _scene(cond)}).judge("s")
        assert verdict.status == "unverified", cond


def test_launch_site_is_an_entry() -> None:
    events = {
        "base": _scene(_stage("==", 0), "1_a"),
        "late": {
            "launched_from": [
                {"from": None, "source": "x.rpy:1", "when": [_stage(">=", 1)]}
            ]
        },
    }
    assert trace.Trace(events).judge("late").status == "always"


def test_achievement_through_a_counter_or_flag_set_by_a_proven_scene() -> None:
    events = {
        "base": _scene(
            _stage("==", 0),
            "1_a",
            var_sets=[{"var": "xvar", "key": "n"}],
            cross_flags=[{"flag": "met"}],
            achievements=[{"name": "Gift"}],
        )
    }
    t = trace.Trace(events)
    judge = t.judge_achievement
    assert (
        judge("xvar_get('n') != None and xvar_get('n') > 0", set()).status == "always"
    )
    assert judge("is_crossrelationship('met')", set()).status == "always"
    assert judge("False", set(), "Gift").status == "always"
    assert judge("xvar_get('n') >= 2", set()).status == "unverified"
    assert judge("count_item(i_x) > 0", {"i_x"}).status == "always"


def test_patch_entry_keeps_the_rest_of_the_file() -> None:
    text = (
        "achievements:\r\n  a:\r\n    status: unverified\r\n    why: old\r\n"
        "      more\r\n  b:\r\n    status: unverified\r\n    why: keep\r\n"
        "scenes:\r\n- id: s\r\n  status: unverified\r\n  link: null\r\n  why: x\r\n"
        "- id: t\r\n  status: unverified\r\n  why: y\r\n"
    )
    out = trace.patch_entry(text, "a", "always", "new")
    out = trace.patch_entry(out, "s", "always", "fresh")
    assert '    status: always\r\n    why: "new"\r\n  b:' in out
    assert 'status: always\r\n  link: null\r\n  why: "fresh"\r\n- id: t' in out
    assert "why: keep" in out
    assert out.count("unverified") == 2
