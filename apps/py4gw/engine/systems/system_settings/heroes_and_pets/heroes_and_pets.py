"""Follower heroes and follower pets: the game's own heroes and the player's pet.

Not HeroAI, which runs accounts. This package owns what Hero Helper and Pet Helper did:
hero follow, behaviour and smart skill casts, and keeping the pet on the player's target.
It runs from its own settings (``HeroesAndPets.settings()``); scripts read or change them,
or call the hero and pet commands directly.
"""

from __future__ import annotations

from . import heroes as heroes
from . import pets as pets
from .formation import Formation
from .heroes import Heroes
from .heroes import set_hero_behaviour
from .pets import Pets
from .settings import HEROES
from .settings import PETS
from .settings import HeroesAndPetsSettings
from .settings import get_settings
from .settings import is_enabled
from .settings import set_enabled


class HeroesAndPets:
    """Entry point for scripts: settings, the hero and pet commands, and the per-frame update.

    System Settings runs the update each frame for whichever part is enabled on the account.
    """

    Heroes = Heroes
    Pets = Pets
    Formation = Formation

    @staticmethod
    def settings() -> HeroesAndPetsSettings:
        return get_settings()

    @staticmethod
    def heroes_enabled() -> bool:
        return is_enabled(HEROES)

    @staticmethod
    def set_heroes_enabled(enabled: bool) -> None:
        set_enabled(HEROES, enabled)

    @staticmethod
    def pets_enabled() -> bool:
        return is_enabled(PETS)

    @staticmethod
    def set_pets_enabled(enabled: bool) -> None:
        set_enabled(PETS, enabled)

    @staticmethod
    def set_hero_behaviour(behaviour: int) -> None:
        """Queue every follower hero onto this behaviour: 0 Fight, 1 Guard, 2 Avoid Combat."""
        set_hero_behaviour(behaviour)

    @staticmethod
    def update_heroes() -> None:
        heroes.update()

    @staticmethod
    def update_pets() -> None:
        pets.update()

    @staticmethod
    def update() -> None:
        """One frame of follower hero and pet work."""
        heroes.update()
        pets.update()


__all__ = [
    "HeroesAndPets",
    "HeroesAndPetsSettings",
    "Formation",
    "Heroes",
    "Pets",
    "get_settings",
    "heroes",
    "pets",
    "set_hero_behaviour",
]
