"""The reader changelog and the release text built from it."""

from townofmagic.release import notes


def test_changelog_matches_the_current_version() -> None:
    assert notes.check() == []


def test_notes_name_the_version_and_credit_everyone() -> None:
    entry = notes.load()[0]
    md = notes.markdown(entry)
    assert entry.version in md
    assert "## Credits" in md
    for name in ("shadow", "Fantasmic", "Deimus"):
        assert name in md


def test_bbcode_has_balanced_tags_and_links() -> None:
    post = notes.bbcode(notes.load()[0])
    for tag in ("LIST", "B", "SIZE", "CENTER"):
        assert post.count(f"[{tag}") == post.count(f"[/{tag}]"), tag
    assert "https://" in post
