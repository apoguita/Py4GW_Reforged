"""Runs py4gw.engine.systems.system_settings.heroes_and_pets each frame from System Settings, in place of the
retired Hero Helper and Pet Helper widgets.

Heroes run in the Main context, where Hero Helper's main() ran; the pet work and its
on/off button run in the Draw context, where Pet Helper's draw() ran.
"""

from typing import Optional

from py4gw.engine.systems.system_settings.frame_controller import run_profiled

_HEROES_CALLBACK = "Heroes And Pets: Heroes"
_PETS_CALLBACK = "Heroes And Pets: Pets"


def _log(message: str) -> None:
    try:
        import PySystem

        PySystem.Console.Log("Heroes And Pets", message, PySystem.Console.MessageType.Warning)
    except Exception:
        pass


class HeroesAndPetsController:
    """Owns the two native callbacks; the logic and settings stay in py4gw.engine.systems.system_settings.heroes_and_pets."""

    def __init__(self) -> None:
        self._registered = False

    def register(self) -> None:
        """Register both callbacks, idempotently across System Settings reloads."""
        try:
            import PyCallback

            from py4gw.engine.basics.Profiling import ProfilingRegistry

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
        from py4gw.engine.systems.system_settings.heroes_and_pets.heroes_and_pets import HeroesAndPets

        if HeroesAndPets.heroes_enabled():
            HeroesAndPets.update_heroes()

    @staticmethod
    def _run_pets() -> None:
        from py4gw.engine.systems.system_settings.heroes_and_pets.heroes_and_pets import HeroesAndPets

        from .pet_button import draw_pet_button

        if HeroesAndPets.pets_enabled():
            HeroesAndPets.update_pets()
            draw_pet_button()

    def _heroes_callback(self) -> None:
        run_profiled(_HEROES_CALLBACK, "main", self._run_heroes)

    def _pets_callback(self) -> None:
        run_profiled(_PETS_CALLBACK, "draw", self._run_pets)


_controller: Optional[HeroesAndPetsController] = None


def get_controller() -> HeroesAndPetsController:
    """Return the process-wide controller."""
    global _controller
    if _controller is None:
        _controller = HeroesAndPetsController()
    return _controller
