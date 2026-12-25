"""Importing this lets a test load library code without the game.

Any `py4gw` module or native binding the test did not fake itself becomes a stand-in. A name asked of a
stand-in comes from the test's own fakes when one of them has it, then from the real file for enums, and is
otherwise a mock. So a test only fakes what it checks, and keeps working when library files move.
"""

from __future__ import annotations

import builtins
import importlib.util
import sys
from importlib.abc import Loader
from importlib.abc import MetaPathFinder
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[2]
APPS = ROOT / "apps"
CORE = "py4gw"
NATIVE = {path.stem for path in (APPS / "py4gw/engine/game/native/stubs").iterdir()}


class StandIn(ModuleType):
    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        if self.__name__.startswith(CORE):
            for module_name, module in list(sys.modules.items()):
                if not module_name.startswith(CORE) or isinstance(module, StandIn):
                    continue
                if name in vars(module) and not isinstance(vars(module)[name], StandIn):
                    return vars(module)[name]
            real = _real_enums(self.__name__)
            if real is not None and hasattr(real, name):
                return getattr(real, name)
        full_name = f"{self.__name__}.{name}"  # Kept elsewhere, so a fake added later still wins.
        return _mocks.setdefault(full_name, MagicMock(name=full_name))


_mocks: dict[str, MagicMock] = {}
_loaded: dict[str, ModuleType | None] = {}


def _real_enums(name: str) -> ModuleType | None:
    if not name.startswith(f"{CORE}.engine.game_data.") and not name.endswith((".io_enums", ".multiboxing_enums", ".whiteboard_enums")):
        return None
    if name not in _loaded:
        path = APPS / (name.replace(".", "/") + ".py")
        spec = importlib.util.spec_from_file_location(f"_real_{path.stem}", path)
        _loaded[name] = None
        if path.is_file() and spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _loaded[name] = module
    return _loaded[name]


class _Finder(MetaPathFinder, Loader):
    """Last in line, so real files and the test's own fakes win."""

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> ModuleSpec | None:
        if fullname.partition(".")[0] in NATIVE | {CORE}:
            return importlib.util.spec_from_loader(fullname, self, is_package=True)
        return None

    def create_module(self, spec: ModuleSpec) -> ModuleType:
        return StandIn(spec.name)

    def exec_module(self, module: ModuleType) -> None:
        module.__path__ = []


_import = builtins.__import__


def _import_through_fakes(name: str, *args: Any, **kwargs: Any) -> Any:
    """Let submodules be found under a parent the test faked with a plain object."""
    parent, _, child = name.rpartition(".")
    owner = sys.modules.get(parent)
    faked = vars(owner).get(child) if name.startswith(CORE) and owner is not None else None
    while parent.startswith(CORE):
        fake = sys.modules.get(parent)
        if fake is not None and not hasattr(fake, "__path__"):
            setattr(fake, "__path__", [])
            setattr(fake, "__spec__", None)
        parent = parent.rpartition(".")[0]
    result = _import(name, *args, **kwargs)
    if faked is not None and owner is not None and isinstance(vars(owner).get(child), StandIn):
        setattr(owner, child, faked)  # Importing `pkg.Name` replaced the test's own `pkg.Name`.
    return result



sys.meta_path.append(_Finder())
builtins.__import__ = _import_through_fakes
