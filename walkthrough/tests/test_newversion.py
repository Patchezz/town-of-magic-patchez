"""tom-newversion helpers: the diff report and the "no guide page yet" check."""

from townofmagic.paths import VERSIONS
from townofmagic.walkthrough import changes, newversion


def test_diff_between_two_real_versions_is_listed() -> None:
    tables = newversion.load_tables()
    res = changes.compute(VERSIONS, tables, skip="0.77.5")["0.77.002"]
    lines = newversion.diff_lines(tables, res)
    assert any(line.startswith("### items") for line in lines)
    assert any("added `l_planetarium`" in line for line in lines)


def test_new_things_the_guide_already_names_are_not_gaps() -> None:
    tables = newversion.load_tables()
    res = changes.compute(VERSIONS, tables, skip="0.77.5")["0.77.002"]
    gaps = newversion.uncovered(tables, res)
    covered = [r for rows in gaps.values() for r in rows]
    assert not any(r.startswith("l_planetarium:") for r in covered)  # named in a quest


def test_a_new_row_without_any_mention_is_a_gap() -> None:
    tables = newversion.load_tables()
    tables["enemies"]["e_zzz_brand_new"] = {"name": "Zzzqx Unheard Of"}
    res = changes.VersionChanges("0.0", added={"enemies": ["e_zzz_brand_new"]})
    assert newversion.uncovered(tables, res) == {
        "enemies": ["e_zzz_brand_new: Zzzqx Unheard Of"]
    }
