"""Runs Py4GWCoreLib.HeroesAndPets each frame from System Settings, in place of the
retired Hero Helper and Pet Helper widgets.

Heroes run in the Main context, where Hero Helper's main() ran; the pet work and its
on/off button run in the Draw context, where Pet Helper's draw() ran.
"""

from typing import Callable, Optional

_HEROES_CALLBACK = "Heroes And Pets: Heroes"
_PETS_CALLBACK = "Heroes And Pets: Pets"


def _log(message: str) -> None:
    try:
        import PySystem

        PySystem.Console.Log("Heroes And Pets", message, PySystem.Console.MessageType.Warning)
    except Exception:
        pass


def _profiled(name: str, scope: str, work: Callable[[], None]) -> None:
    try:
        from Py4GWCoreLib.py4gwcorelib_src.Profiling import ProfilingRegistry

        registry = ProfilingRegistry()
        if registry.enabled:
            registry.runcall_scope("widgets", "%s:%s" % (name, scope), work)
            return
    except Exception:
        pass
    work()


class HeroesAndPetsController:
    """Owns the two native callbacks; the logic and settings stay in Py4GWCoreLib.HeroesAndPets."""

    def __init__(self) -> None:
        self._registered = False

    def register(self) -> None:
        """Register both callbacks, idempotently across System Settings reloads."""
        try:
            import PyCallback

            from Py4GWCoreLib.py4gwcorelib_src.Profiling import ProfilingRegistry

            for name, callback, context in (
                (_HEROES_CALLBACK, self._heroes_callback, PyCallback.Context.Main),
                (_PETS_CALLBACK, self._pets_callback, PyCallback.Context.Draw),
            ):
                PyCallback.PyCallback.RemoveByName(name)
                PyCallback.PyCallback.Register(name, PyCallback.Phase.Update, callback, priority=99, context=context)
                ProfilingRegistry().register(name)
            self._registered = True
        except Exception as exc:
            _log("callback registration error: %s" % exc)

    def unregister(self) -> None:
        try:
            import PyCallback

            PyCallback.PyCallback.RemoveByName(_HEROES_CALLBACK)
            PyCallback.PyCallback.RemoveByName(_PETS_CALLBACK)
        except Exception:
            pass
        self._registered = False

    @staticmethod
    def _run_heroes() -> None:
        from Py4GWCoreLib.HeroesAndPets import HeroesAndPets

        if HeroesAndPets.heroes_enabled():
            HeroesAndPets.update_heroes()

    @staticmethod
    def _run_pets() -> None:
        from Py4GWCoreLib.HeroesAndPets import HeroesAndPets

        from .pet_button import draw_pet_button

        if HeroesAndPets.pets_enabled():
            HeroesAndPets.update_pets()
            draw_pet_button()

    def _heroes_callback(self) -> None:
        _profiled(_HEROES_CALLBACK, "main", self._run_heroes)

    def _pets_callback(self) -> None:
        _profiled(_PETS_CALLBACK, "draw", self._run_pets)


_controller: Optional[HeroesAndPetsController] = None


def get_controller() -> HeroesAndPetsController:
    """Return the process-wide controller."""
    global _controller
    if _controller is None:
        _controller = HeroesAndPetsController()
    return _controller
