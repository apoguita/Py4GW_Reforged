"""Loads widgets outside the game: every native binding becomes a stand-in that accepts anything.

Imported by `test_bots_start.py`, which runs this file in its own process because it replaces modules:

    python dev/tests/fake_game.py apps/py4gw/widgets/farming/weapons/exuros_will/widget.py ...

It prints one JSON object: widget file -> list of problems.
"""

from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import traceback
from importlib.abc import Loader
from importlib.abc import MetaPathFinder
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[2]
NATIVE = {path.stem for path in (ROOT / "apps/py4gw/engine/game/native/stubs").glob("*.pyi")} | {"PyPing", "PyDXOverlay"}

STEP_NAME = re.compile(r"\[H\].+_\d+")

_last_number = 0


def _number() -> FakeNumber:
    global _last_number
    _last_number = _last_number % 3000 + 1
    return FakeNumber(_last_number)


class FakeNumber(int):
    """A number, because the library counts and compares. It also answers any attribute, call or loop."""

    name = "fake"

    @property
    def value(self) -> int:
        return int(self)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return _number()

    def __call__(self, *_: Any, **__: Any) -> Any:
        return _number()

    def __iter__(self) -> Any:
        return iter(())

    def __getitem__(self, _: Any) -> Any:
        return _number()

    def __len__(self) -> int:
        return 0

    def __enter__(self) -> Any:
        return self

    def __exit__(self, *_: Any) -> bool:
        return False


class FakeType(type):
    """A native class or enum: `PyImGui.WindowFlags.NoTitleBar | ...` works on it."""

    @property
    def name(cls) -> str:
        return cls.__name__

    @property
    def value(cls) -> int:
        return int(cls)

    def __int__(cls) -> int:
        return id(cls) >> 4 & 0xFFFF

    __index__ = __int__

    def _combine(cls, _: Any) -> Any:
        return _number()

    __or__ = __ror__ = __and__ = __add__ = _combine

    def __getattr__(cls, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        value = _stand_in(name)
        setattr(cls, name, value)
        return value


def _stand_in(name: str) -> Any:
    """Native classes are named like `AgentStruct`; everything else is a function or a value."""
    if not name[0].isupper() or name.isupper():
        return _number()

    def new(cls: Any, *_: Any, **__: Any) -> Any:
        return int.__new__(cls, int(_number()))

    return FakeType(name, (FakeNumber,), {"__new__": new, "__init__": lambda self, *_, **__: None})


class FakeModule(ModuleType):
    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        value = _stand_in(name)
        setattr(self, name, value)
        return value


class NativeFinder(MetaPathFinder, Loader):
    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> ModuleSpec | None:
        is_native = fullname.partition(".")[0] in NATIVE
        return importlib.util.spec_from_loader(fullname, self, is_package=True) if is_native else None

    def create_module(self, spec: ModuleSpec) -> ModuleType:
        module = FakeModule(spec.name)
        module.__path__ = []
        return module

    def exec_module(self, module: ModuleType) -> None:
        pass


def install() -> None:
    """Fake the native bindings and stop the settings from reading or writing the user's files."""
    sys.meta_path.insert(0, NativeFinder())
    console = MagicMock()
    console.get_projects_path = lambda: str(ROOT)
    for name in ("PySystem", "Py4GW"):
        module: Any = importlib.import_module(name)
        module.Console = console
        module.get_projects_path = console.get_projects_path

    import py4gw  # noqa: F401
    from py4gw.engine.basics.storage.Settings import Settings
    from py4gw.engine.game.Agent import Agent
    from py4gw.engine.systems.accounts.shared_memory_manager import Py4GWSharedMemoryManager

    agent: Any = Agent
    agent.GetProfessionNames = staticmethod(lambda *_: ("Warrior", "Monk"))
    shared_memory: Any = Py4GWSharedMemoryManager
    shared_memory.GetAllAccounts = lambda self: MagicMock()
    settings: Any = Settings
    for name in ("set", "save", "write", "flush"):
        if hasattr(settings, name):
            setattr(settings, name, lambda self, *_, **__: None)
    for name, empty in (("get_bool", False), ("get_int", 0), ("get_float", 0.0), ("get_str", "")):
        setattr(settings, name, lambda self, section, key, default=empty, *_, **__: default)
    settings.items = lambda self, section: {}


def _problem(where: str) -> str:
    return f"{where}: {traceback.format_exc(limit=-3).strip()}"


class Recorder:
    """Notes every bot a widget creates, so that its steps can be built without pressing Start."""

    def __init__(self) -> None:
        from py4gw.engine.bot_building.botting.actions.EVENTS import _EVENTS
        from py4gw.engine.bot_building.botting.actions.STATES import _STATES
        from py4gw.engine.bot_building.botting.Botting import BottingClass
        from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree

        self.bots: list[Any] = []
        self.jumps: list[Any] = []
        self.tree_steps: list[Any] = []
        tree_class: Any = BottingTree
        original_init = BottingClass.__init__

        def init(bot: Any, *args: Any, **kwargs: Any) -> None:
            self.bots.append(bot)
            original_init(bot, *args, **kwargs)

        def create(name: str, *_: Any, main_routine: Any = None, **__: Any) -> Any:
            self.tree_steps += main_routine or []
            tree = MagicMock(name=name)
            tree.IsStarted.return_value = False
            return tree

        BottingClass.__init__ = init
        tree_class.Create = staticmethod(create)
        self._note_jumps(_EVENTS, "OnPartyWipeRestartAt")
        self._note_jumps(_STATES, "JumpToStepName")

    def _note_jumps(self, owner: Any, method: str) -> None:
        original = getattr(owner, method)

        def noted(actions: Any, step_name: Any, *args: Any, **kwargs: Any) -> Any:
            self.jumps.append(step_name)
            return original(actions, step_name, *args, **kwargs)

        setattr(owner, method, noted)

    def check(self, file: str) -> list[str]:
        self.bots.clear()
        self.jumps.clear()
        self.tree_steps.clear()
        folder = str((ROOT / file).parent)
        sys.path.insert(0, folder)
        try:
            spec = importlib.util.spec_from_file_location(f"widget_{abs(hash(file))}", ROOT / file)
            assert spec and spec.loader
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
        except BaseException:
            return [_problem("import")]
        finally:
            sys.path.remove(folder)
        if not any(callable(getattr(module, name, None)) for name in ("main", "draw", "update")):
            return ["has no main(), draw() or update(), so it does nothing"]
        return [problem for bot in list(self.bots) for problem in self._check_steps(bot, file)] + self._check_tree(module)

    def _check_steps(self, bot: Any, file: str) -> list[str]:
        self.jumps.clear()
        try:
            bot.Routine()
        except BaseException:
            return [_problem("building the steps")]
        names = {state.name for state in bot.config.FSM.states}
        targets = {jump if isinstance(jump, str) else jump() for jump in self.jumps}
        # Names typed in the file, for example for `jump_to_state_by_name`.
        source = ast.parse((ROOT / file).read_text(encoding="utf-8-sig"))
        targets |= {
            node.value
            for node in ast.walk(source)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and STEP_NAME.fullmatch(node.value)
        }
        # Without steps the widget first waits for the user to choose something.
        return [f"jumps to missing step {name!r}" for name in sorted(targets - names)] if names else []

    def _check_tree(self, module: ModuleType) -> list[str]:
        if "BottingTree" not in vars(module) or not hasattr(module, "main"):
            return []
        with contextlib.suppress(BaseException):  # The window needs the real ImGui; only the bot matters here.
            module.main()
        problems = []
        for name, build, *_ in self.tree_steps:
            try:
                build()
            except BaseException:
                problems.append(_problem(f"step {name!r}"))
        return problems


def main(files: list[str]) -> None:
    os.chdir(ROOT)
    sys.path[:0] = [str(ROOT / "apps"), str(ROOT)]
    sys.dont_write_bytecode = True
    with contextlib.redirect_stdout(io.StringIO()):
        install()
        recorder = Recorder()
        result = {file: recorder.check(file) for file in files}
    print(json.dumps(result))


if __name__ == "__main__":
    main(sys.argv[1:])
