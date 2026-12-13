"""Template context of the downloads page and the PDF links."""

from townofmagic.release import common
lazy from townofmagic.walkthrough.models import Obj


def downloads_context(*, with_pdf: bool) -> Obj:
    """`pdf_name` is only set when the PDF is built: no link ever points at nothing."""
    rows = [
        {
            "id": cid,
            "title": comp["title"],
            "description": comp.get("description", ""),
            "version": common.version_string(cid),
            "tag": common.tag_name(cid),
            "url": common.release_url(cid),
            "pdf": common.pdf_name() if cid == "walkthrough" and with_pdf else None,
        }
        for cid, comp in common.project()["components"].items()
    ]
    base = common.project()["project"]["release_base_url"].rstrip("/")
    return {
        "pdf_name": common.pdf_name() if with_pdf else None,
        "downloads": rows,
        "releases_url": base.rsplit("/tag", 1)[0],
        "credits": common.CREDITS,
    }
