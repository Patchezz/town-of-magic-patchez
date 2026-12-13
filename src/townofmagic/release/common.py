"""Shared helpers for the site build, the release tooling and the packager."""

import re
import tomllib
from typing import NotRequired, TypedDict
lazy from pathlib import Path

from townofmagic.paths import ROOT

SITE_URL = "https://patchezz.github.io/town-of-magic-patchez/"

CREDITS: list[str] = [
    "Game: **Town of Magic** by **Deimus**.",
    (
        "MCLG mod: *More Celica, Less Grinding* by **Fantasmic** "
        "([original thread](https://f95zone.to/threads/"
        "town-of-magic-more-celica-less-grinding-mod-0-77-002b-deimus.139846/)). "
        "Ported to 0.77.5 as a patch file by Patchez."
    ),
    (
        "Guide: original PDF guide by **shadow** (last edition 0.67, "
        "[PDF](https://attachments.f95zone.to/2023/12/"
        "3222779_Town_of_magic_guide_Ver_67_1_1.pdf)). "
        "Updated and rebuilt for 0.77.5 by Patchez."
    ),
]


class Component(TypedDict):
    """One releasable part, from `[components.<id>]` in project.toml."""

    title: str
    package_name: str
    version_file: str
    description: NotRequired[str]


class ProjectInfo(TypedDict):
    name: str
    game: str
    release_base_url: str


class ProjectConfig(TypedDict):
    project: ProjectInfo
    components: dict[str, Component]


class VersionFile(TypedDict):
    game_version: str
    revision: int


def project() -> ProjectConfig:
    data = tomllib.loads((ROOT / "project.toml").read_text(encoding="utf-8"))
    return ProjectConfig(project=data["project"], components=data["components"])


def component_ids() -> list[str]:
    return list(project()["components"])


def version_path(component: str) -> Path:
    return ROOT / project()["components"][component]["version_file"]


def read_version(component: str) -> VersionFile:
    data = tomllib.loads(version_path(component).read_text(encoding="utf-8"))
    return VersionFile(game_version=data["game_version"], revision=data["revision"])


def version_string(component: str) -> str:
    v = read_version(component)
    return f"{v['game_version']}-r{v['revision']}"


def tag_name(component: str) -> str:
    return f"{component}/v{version_string(component)}"


def release_url(component: str) -> str:
    base = project()["project"]["release_base_url"].rstrip("/")
    return f"{base}/{tag_name(component)}"


def zip_name(component: str) -> str:
    """File name of the component's release zip."""
    comp = project()["components"][component]
    return f"TownOfMagic-{comp['package_name']}-{version_string(component)}.zip"


def asset_url(component: str, filename: str) -> str:
    """Direct download URL of a file attached to the component's release."""
    base = project()["project"]["release_base_url"].rstrip("/").rsplit("/tag", 1)[0]
    return f"{base}/download/{tag_name(component)}/{filename}"


def pdf_name() -> str:
    return f"TownOfMagic-Walkthrough-{version_string('walkthrough')}.pdf"


def rewrite_version_file(text: str, game_version: str, revision: int) -> str:
    """`text` of a component's version file with the new game version and revision."""
    text = re.sub(r"(?m)^game_version\s*=.*$", f'game_version = "{game_version}"', text)
    return re.sub(r"(?m)^revision\s*=.*$", f"revision = {revision}", text)


def rewrite_pyproject_version(text: str, game_version: str) -> str:
    """`text` of pyproject.toml with `[project] version` set to the game version.

    PEP 440 cannot hold the per-component revisions, so only the game version goes here.
    """
    new, n = re.subn(
        r'(?m)^version\s*=\s*"[^"]*"', f'version = "{game_version}"', text, count=1
    )
    if n != 1:
        raise ValueError("no version in pyproject.toml")
    return new
