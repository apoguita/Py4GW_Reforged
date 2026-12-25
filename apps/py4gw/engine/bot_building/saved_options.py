"""Checkboxes and numbers that are drawn in a settings tab and saved to a settings file.

options = SavedOptions(settings, "Settings", [
    Option("use_conset", "Restock & use Conset", False),
    Option("conset_restock_target", "Conset restock target", 250, high=999, needs="use_conset"),
])
options.draw()
if options.on("use_conset"): ...
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import PyImGui

from py4gw.engine.basics.storage.Settings import Settings


@dataclass
class Option:
    """A checkbox when ``value`` is a bool, a number when it is an int. Never rename a ``key``: it is saved."""

    key: str
    label: str
    value: bool | int
    low: int = 0
    high: int = 10_000_000
    # Only shown while this other checkbox is on.
    needs: str = ""


class SavedOptions:
    def __init__(self, settings: Settings, section: str, options: Sequence[Option]) -> None:
        self._settings = settings
        self._section = section
        self._options = {option.key: option for option in options}
        self._loaded = False

    def on(self, key: str) -> bool:
        self._load_once()
        return bool(self._options[key].value)

    def number(self, key: str) -> int:
        self._load_once()
        return int(self._options[key].value)

    def set(self, key: str, value: bool | int) -> None:
        self._load_once()
        option = self._options[key]
        option.value = value if isinstance(option.value, bool) else max(option.low, min(option.high, int(value)))
        self._settings.set(self._section, key, option.value)

    def draw(self) -> bool:
        """Draw every option and save what changed. Returns True when something did."""
        self._load_once()
        changed = False
        for option in self._options.values():
            if option.needs and not self.on(option.needs):
                continue
            label = f"{option.label}##{self._section}_{option.key}"
            if isinstance(option.value, bool):
                value: bool | int = PyImGui.checkbox(label, option.value)
            else:
                value = PyImGui.input_int(label, option.value)
            if value != option.value:
                self.set(option.key, value)
                changed = True
        return changed

    def _load_once(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        for option in self._options.values():
            if isinstance(option.value, bool):
                option.value = self._settings.get_bool(self._section, option.key, option.value)
            else:
                saved = int(self._settings.get_int(self._section, option.key, option.value))
                option.value = max(option.low, min(option.high, saved))
