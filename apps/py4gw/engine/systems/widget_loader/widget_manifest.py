"""Reads `widget.json`, the file that turns a folder under `apps/py4gw/widgets/` into a widget.

    {
        "id": "ferndale",
        "name": "Ferndale (Vanquish)",
        "category": "Automation",
        "authors": ["Your name"],
        "description": "Vanquish Ferndale over and over with a multibox party.",
        "details": {"Requirements": ["House zu Heltzer outpost"]},
        "icon": "apps/py4gw/engine/basics/assets/textures/Module_Icons/Vanquish - Ferndale.png"
    }

`id` never changes: saved settings, favorites and launch bar tiles use it. Everything after `description`
is optional:

- `details`: more for the tooltip, as headings with bullet points.
- `icon`: a file in the widget's folder, or a path from the repository root.
- `tags` and `aliases`: more words to find the widget by.
- `optional`: false for a widget that must keep running when the user pauses the others.
- `replaces`: the old widget IDs (their path under `Widgets/`) that this widget takes over.

This ships with the code, so it is read directly; `JsonFactory` is for data saved by users.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

MANIFEST = "widget.json"
ENTRY_POINT = "widget.py"

# Other accounts are told to enable a widget by ID, in a shared memory field of 64 characters.
_ID = re.compile(r"[a-z][a-z0-9_]{0,59}")
_REQUIRED = {"id", "name", "category", "authors", "description"}
_OPTIONAL = {"details", "icon", "tags", "aliases", "optional", "replaces"}
# Widgets of these categories keep running when the user pauses the others.
_ALWAYS_ON = ("System", "Py4GW")
_REPOSITORY = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))


class WidgetError(ValueError):
    """A widget folder that cannot be loaded, with a message for its author."""


@dataclass(frozen=True)
class WidgetManifest:
    folder: str
    id: str
    name: str
    category: str
    authors: tuple[str, ...]
    description: str
    details: dict[str, tuple[str, ...]]
    icon: str
    tags: tuple[str, ...]
    aliases: tuple[str, ...]
    optional: bool
    replaces: tuple[str, ...]

    @property
    def entry_point(self) -> str:
        return os.path.join(self.folder, ENTRY_POINT)


def find_widgets(root: str) -> Iterator[str]:
    """Folders under `root` that hold a widget.json, also inside other widgets. Skips folders starting with `_`."""
    for folder, subfolders, files in os.walk(root):
        subfolders[:] = sorted(name for name in subfolders if not name.startswith(("_", ".")))
        if MANIFEST in files:
            yield folder


def _text(data: dict[str, Any], key: str) -> str:
    value = data[key]
    if not isinstance(value, str) or not value.strip():
        raise WidgetError(f"'{key}' must be text")
    return value.strip()


def _texts(data: dict[str, Any], key: str) -> tuple[str, ...]:
    values = data.get(key, [])
    if not isinstance(values, list) or not all(isinstance(value, str) and value.strip() for value in values):
        raise WidgetError(f"'{key}' must be a list of text")
    return tuple(value.strip() for value in values)


def _icon(folder: str, data: dict[str, Any]) -> str:
    if "icon" not in data:
        return ""
    icon = _text(data, "icon")
    for start in (folder, _REPOSITORY):
        path = os.path.join(start, icon)
        if os.path.isfile(path):
            return path
    raise WidgetError(f"icon not found: {icon}")


def load_manifest(folder: str) -> WidgetManifest:
    try:
        with open(os.path.join(folder, MANIFEST), encoding="utf-8-sig") as file:
            data: Any = json.load(file)
    except (OSError, ValueError) as error:
        raise WidgetError(f"cannot read {MANIFEST}: {error}") from error
    if not isinstance(data, dict):
        raise WidgetError(f"{MANIFEST} must hold an object")
    missing, unknown = _REQUIRED - data.keys(), data.keys() - _REQUIRED - _OPTIONAL
    if missing or unknown:
        problems = [f"missing {sorted(missing)}"] if missing else []
        problems += [f"unknown {sorted(unknown)}"] if unknown else []
        raise WidgetError(f"{MANIFEST} has {' and '.join(problems)}")

    widget_id = _text(data, "id")
    if not _ID.fullmatch(widget_id):
        raise WidgetError(f"id '{widget_id}' must be snake_case, start with a letter and be 60 characters at most")
    authors = _texts(data, "authors")
    if not authors:
        raise WidgetError("'authors' must name someone")
    details = data.get("details", {})
    if not isinstance(details, dict):
        raise WidgetError("'details' must map headings to lists of text")
    category = _text(data, "category")
    optional = data.get("optional", category not in _ALWAYS_ON)
    if not isinstance(optional, bool):
        raise WidgetError("'optional' must be true or false")
    manifest = WidgetManifest(
        folder=folder,
        id=widget_id,
        name=_text(data, "name"),
        category=category,
        authors=authors,
        description=_text(data, "description"),
        details={heading: _texts(details, heading) for heading in details},
        icon=_icon(folder, data),
        tags=_texts(data, "tags"),
        aliases=_texts(data, "aliases"),
        optional=optional,
        replaces=tuple(normalize_id(old) for old in _texts(data, "replaces")),
    )
    if not os.path.isfile(manifest.entry_point):
        raise WidgetError(f"{ENTRY_POINT} not found")
    return manifest


def normalize_id(widget_id: str) -> str:
    return widget_id.replace("\\", "/")


def saved_id(widget_id: str) -> str:
    """The form the widget loader saves: system separators between folders, `/` before the file."""
    folder, slash, file = normalize_id(widget_id).rpartition("/")
    return folder.replace("/", os.sep) + slash + file


def plain_name(widget_id: str) -> str:
    return os.path.splitext(normalize_id(widget_id).rpartition("/")[2])[0]
