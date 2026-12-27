"""Account-copy spec registry: widgets can register before the defaults and again after a reload.

Run: python test_account_copy_specs.py
"""

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

REPO = Path(__file__).resolve().parents[2]
SYSTEM_SETTINGS = REPO / "Py4GWCoreLib" / "py4gwcorelib_src" / "system_settings"
PACKAGE = "Py4GWCoreLib.py4gwcorelib_src.system_settings"


def _load(default_ids: list[str]) -> Any:
    package = types.ModuleType(PACKAGE)
    package.__path__ = [str(SYSTEM_SETTINGS)]
    catalog = types.ModuleType(PACKAGE + ".copy_catalog")
    stubs: dict[str, object] = {"PyImGui": MagicMock(), PACKAGE: package, PACKAGE + ".copy_catalog": catalog}
    name = PACKAGE + ".account_copy"
    with patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location(name, SYSTEM_SETTINGS / "account_copy.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    setattr(package, "copy_catalog", catalog)

    def register_default_specs() -> None:
        for setting_id in default_ids:
            module.register_spec(_spec(module, setting_id))

    setattr(catalog, "register_default_specs", register_default_specs)
    setattr(module, "_test_stubs", stubs)
    return module


def _spec(module: Any, setting_id: str) -> Any:
    return module.AccountCopySpec(
        setting_id=setting_id,
        label=setting_id,
        build_operations=lambda: (),
        apply_runtime=lambda: True,
    )


class AccountCopySpecRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mod: Any = _load(["listener.a"])
        self.modules = patch.dict(sys.modules, self.mod._test_stubs)
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def test_a_spec_registered_before_the_defaults_is_kept(self) -> None:
        widget_spec = _spec(self.mod, "widget.x")
        self.mod.register_spec(widget_spec)
        self.assertIs(self.mod.get_spec("widget.x"), widget_spec, "installing the defaults must not drop it")
        self.assertIsNotNone(self.mod.get_spec("listener.a"))

    def test_a_reloaded_owner_replaces_its_spec_only_when_asked(self) -> None:
        self.mod.ensure_default_specs()
        first = _spec(self.mod, "widget.x")
        second = _spec(self.mod, "widget.x")
        self.mod.register_spec(first)
        with self.assertRaises(ValueError):
            self.mod.register_spec(second)
        self.mod.register_spec(second, replace=True)
        self.assertIs(self.mod.get_spec("widget.x"), second)


if __name__ == "__main__":
    unittest.main()
