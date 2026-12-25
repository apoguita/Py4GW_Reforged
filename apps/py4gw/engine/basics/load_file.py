"""Runs a Python file that is chosen while the bot runs, such as a route, and returns it as a module."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType


def load_file(path: str | Path) -> ModuleType:
    """Runs the file each time, so a route that was edited is read again. Raises when it is missing or broken."""
    path = Path(path)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
