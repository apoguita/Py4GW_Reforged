"""A setting that does its work every frame, in a native callback the profiler can see."""

from __future__ import annotations

from typing import Callable
from typing import ClassVar
from typing import Literal


def run_profiled(name: str, scope: str, work: Callable[[], None]) -> None:
    """Run ``work``, timed as ``name:scope`` while the profiler is on."""
    from py4gw.engine.basics.Profiling import ProfilingRegistry

    registry = ProfilingRegistry()
    if registry.enabled:
        registry.runcall_scope("widgets", f"{name}:{scope}", work)
    else:
        work()


class FrameController:
    """Subclasses set ``CALLBACK_NAME`` and write ``_apply``. The name is also what the profiler shows."""

    CALLBACK_NAME: ClassVar[str] = ""
    # Drawing on the screen only works in "draw"; "data" runs first, before the other work of the frame.
    WHEN: ClassVar[Literal["data", "main", "draw"]] = "main"

    @classmethod
    def log(cls, message: str) -> None:
        import PySystem

        PySystem.Console.Log(cls.CALLBACK_NAME, message, PySystem.Console.MessageType.Warning)

    def register(self) -> None:
        """Safe to call again after a reload."""
        try:
            import PyCallback

            from py4gw.engine.basics.Profiling import ProfilingRegistry

            phase, context = {
                "data": (PyCallback.Phase.Data, PyCallback.Context.Update),
                "main": (PyCallback.Phase.Update, PyCallback.Context.Main),
                "draw": (PyCallback.Phase.Update, PyCallback.Context.Draw),
            }[self.WHEN]
            PyCallback.PyCallback.RemoveByName(self.CALLBACK_NAME)
            PyCallback.PyCallback.Register(self.CALLBACK_NAME, phase, self._callback, priority=99, context=context)
            ProfilingRegistry().register(self.CALLBACK_NAME)
        except Exception as exc:
            self.log(f"callback registration error: {exc}")

    def unregister(self) -> None:
        try:
            import PyCallback

            PyCallback.PyCallback.RemoveByName(self.CALLBACK_NAME)
        except Exception as exc:
            self.log(f"callback removal error: {exc}")

    def _callback(self) -> None:
        run_profiled(self.CALLBACK_NAME, self.WHEN, self._apply)

    def _apply(self) -> None:
        raise NotImplementedError
