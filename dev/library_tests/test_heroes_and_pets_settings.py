"""HeroesAndPets settings: Hero Helper's saved values move over once, and each setting is saved to its section."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PY = ROOT / "apps" / "py4gw" / "engine" / "systems" / "system_settings" / "heroes_and_pets" / "settings.py"


class FakeSettings:
    """In-memory stand-in for the native Settings document, one per (name, scope)."""

    documents: dict[tuple[str, str], "FakeSettings"] = {}

    def __new__(cls, name: str, scope: str = "account") -> "FakeSettings":
        key = (name, scope)
        if key not in cls.documents:
            doc = super().__new__(cls)
            doc.data = {}
            cls.documents[key] = doc
        return cls.documents[key]

    def __init__(self, name: str, scope: str = "account") -> None:
        self.data: dict[str, dict[str, str]]

    ready = True

    def is_ready(self) -> bool:
        return FakeSettings.ready

    def has(self, section: str, key: str) -> bool:
        return key.lower() in self.data.get(section, {})

    def keys(self, section: str) -> list[str]:
        return list(self.data.get(section, {}))

    def items(self, section: str) -> dict[str, str]:
        return dict(self.data.get(section, {}))

    def set(self, section: str, key: str, value: Any) -> None:
        self.data.setdefault(section, {})[key.lower()] = str(value)

    def get_str(self, section: str, key: str, default: str = "") -> str:
        return self.data.get(section, {}).get(key.lower(), default)

    def get_int(self, section: str, key: str, default: int = 0) -> int:
        value = self.data.get(section, {}).get(key.lower())
        return default if value is None else int(value)

    def get_bool(self, section: str, key: str, default: bool = False) -> bool:
        value = self.data.get(section, {}).get(key.lower())
        return default if value is None else value.strip().lower() == "true"


def _load_settings_module() -> Any:
    settings_mod = types.ModuleType("py4gw.engine.basics.storage.Settings")
    setattr(settings_mod, "Settings", FakeSettings)
    skill_mod = types.ModuleType("py4gw.engine.game.Skill")
    setattr(skill_mod, "Skill", types.SimpleNamespace(GetID=lambda name: len(name)))
    stubs = {
        "py4gw": types.ModuleType("py4gw"),
        "py4gw.engine.bot_building": types.ModuleType("py4gw.engine.bot_building"),
        "py4gw.engine.basics.storage.Settings": settings_mod,
        "py4gw.engine.game.Skill": skill_mod,
    }
    with mock.patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location("heroes_and_pets_settings_under_test", SETTINGS_PY)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


settings_module: Any = _load_settings_module()


class HeroesAndPetsSettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeSettings.documents.clear()
        FakeSettings.ready = True

    def _old(self) -> FakeSettings:
        return FakeSettings("Widgets/Config/HeroHelper.ini", "global")

    def _new(self) -> FakeSettings:
        return FakeSettings(settings_module.SETTINGS_FILE, "global")

    def test_hero_helper_values_are_imported_on_first_use(self) -> None:
        old = self._old()
        old.set("Hero Helper", "smart_follow_toggled", "true")
        old.set("Hero Helper", "follow_delay", "1200")
        old.set("Hero Helper", "hexes_user", "Spiteful Spirit")

        cfg = settings_module.HeroesAndPetsSettings()

        self.assertTrue(cfg.smart_follow_toggled)
        self.assertEqual(cfg.follow_delay, 1200)
        self.assertEqual(cfg.hexes_user, ["Spiteful_Spirit"])
        self.assertEqual(self._new().get_str("Heroes", "follow_delay"), "1200")

    def test_import_does_not_overwrite_values_already_in_the_library_document(self) -> None:
        self._old().set("Hero Helper", "follow_delay", "1200")
        self._new().set("Heroes", "follow_delay", "900")

        cfg = settings_module.HeroesAndPetsSettings()

        self.assertEqual(cfg.follow_delay, 900)

    def test_defaults_without_any_saved_values(self) -> None:
        cfg = settings_module.HeroesAndPetsSettings()

        self.assertFalse(cfg.smart_follow_toggled)
        self.assertEqual(cfg.follow_delay, 800)
        self.assertTrue(cfg.pet_target_sync_enabled)
        self.assertEqual(cfg.skills_to_rupt, settings_module.DEFAULT_SKILLS_TO_RUPT)
        self.assertEqual(set(cfg.conditions), set(settings_module.CONDITION_NAMES))

    def test_changes_are_saved_to_the_heroes_and_pets_sections(self) -> None:
        cfg = settings_module.HeroesAndPetsSettings()
        cfg.smart_honor_enabled = True
        cfg.pet_target_sync_enabled = False

        cfg.save_if_changed()

        new = self._new()
        self.assertEqual(new.get_str("Heroes", "smart_honor_enabled"), "true")
        self.assertEqual(new.get_str("Pets", "target_sync_enabled"), "false")
        self.assertNotIn("pet_target_sync_enabled", new.keys("Heroes"))


class EnabledSwitchTests(unittest.TestCase):
    """The per-account switches that replace the Hero Helper and Pet Helper widget on/off."""

    def setUp(self) -> None:
        FakeSettings.documents.clear()
        FakeSettings.ready = True

    def _widget_manager(self) -> FakeSettings:
        return FakeSettings("Widgets/WidgetManager/WidgetManager.ini", "account")

    def test_switch_is_seeded_from_the_old_widget_on_off(self) -> None:
        self._widget_manager().set("Widget:Automation\\Enhancements/Pet Helper.py", "enabled", "True")

        self.assertTrue(settings_module.is_enabled(settings_module.PETS))
        self.assertFalse(settings_module.is_enabled(settings_module.HEROES))

    def test_seeded_value_is_kept_after_the_old_widget_state_changes(self) -> None:
        manager = self._widget_manager()
        manager.set("Widget:Automation\\Enhancements/HeroHelper.py", "enabled", "True")
        self.assertTrue(settings_module.is_enabled(settings_module.HEROES))

        manager.set("Widget:Automation\\Enhancements/HeroHelper.py", "enabled", "False")

        self.assertTrue(settings_module.is_enabled(settings_module.HEROES))

    def test_set_enabled_is_stored_per_account(self) -> None:
        settings_module.set_enabled(settings_module.HEROES, True)

        self.assertTrue(settings_module.is_enabled(settings_module.HEROES))
        account = FakeSettings(settings_module.SETTINGS_FILE, "account")
        self.assertEqual(account.get_str("Enabled", "heroes"), "True")

    def test_nothing_runs_or_is_seeded_before_the_account_document_is_ready(self) -> None:
        FakeSettings.ready = False
        self._widget_manager().set("Widget:Automation\\Enhancements/HeroHelper.py", "enabled", "True")

        self.assertFalse(settings_module.is_enabled(settings_module.HEROES))
        self.assertFalse(FakeSettings(settings_module.SETTINGS_FILE, "account").has("Enabled", "heroes"))


if __name__ == "__main__":
    unittest.main()
