"""Template context of the downloads page and the PDF links."""

from townofmagic.release import common
lazy from townofmagic.walkthrough.models import Obj


def _files(cid: str, *, with_pdf: bool) -> list[Obj]:
    """What the release of a component offers: label and link (local for the PDF)."""
    zipname = common.zip_name(cid)
    if cid != "walkthrough":
        return [{"label": f"{zipname}", "url": common.asset_url(cid, zipname)}]
    files = [
        {
            "label": f"Offline copy ({zipname}): unzip, open index.html",
            "url": common.asset_url(cid, zipname),
        }
    ]
    if with_pdf:
        # the online site links its own PDF; the offline copy rewrites it (package.py)
        files.append(
            {"label": f"PDF edition ({common.pdf_name()})", "url": common.pdf_name()}
        )
    return files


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
            "files": _files(cid, with_pdf=with_pdf),
        }
        for cid, comp in common.project()["components"].items()
    ]
    base = common.project()["project"]["release_base_url"].rstrip("/")
    return {
        "pdf_name": common.pdf_name() if with_pdf else None,
        "offline_url": common.asset_url("walkthrough", common.zip_name("walkthrough")),
        "downloads": rows,
        "site_url": common.SITE_URL,
        "releases_url": base.rsplit("/tag", 1)[0],
        "credits": common.CREDITS,
    }
