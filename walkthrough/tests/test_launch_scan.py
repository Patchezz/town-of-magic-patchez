"""The script scanner records where events are started and which counters are set."""

lazy from pathlib import Path

from townofmagic.walkthrough import scripts

SCRIPT = """\
label wake_up:
    if flag_list.get_value_prefixnum("event_ghost") == 9:
        $ wakeup_priority_event_list.append("duringnight_nel_teaches")
    $ scheduler_run_successful("events_other")
label events_other:
    $ faylenvar_set("times_use_dildo", 1)
    call events_next
init python:
    mylist = ["events_listed_only", "events_also_listed"]
"""


def _scan(tmp_path: Path) -> list[dict[str, object]]:
    path = tmp_path / "renpy_events_x.rpy"
    path.write_text(SCRIPT, encoding="utf8")
    return scripts.scan_script(path, path.name)[1]


def test_wakeup_list_entry_is_a_launch_with_its_condition(tmp_path: Path) -> None:
    launches = [e for e in _scan(tmp_path) if e["kind"] == "launch"]
    assert [e["args"] for e in launches] == [["events_nel_teaches"]]
    assert launches[0]["label"] == "wake_up"
    assert launches[0]["conds"] == ['flag_list.get_value_prefixnum("event_ghost") == 9']


def test_counters_and_bookkeeping(tmp_path: Path) -> None:
    effects = _scan(tmp_path)
    sets = [e["args"] for e in effects if e["kind"] == "var_set"]
    assert sets == [["faylenvar", "times_use_dildo"]]
    # scheduler_run_successful and bare name lists start nothing
    assert not any(
        e["args"] == ["events_other"] for e in effects if e["kind"] == "launch"
    )
