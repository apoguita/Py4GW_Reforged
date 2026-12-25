"""Follower heroes and follower pets, set up in System Settings. Scripts use `heroes_and_pets.HeroesAndPets`."""

from .controller import HeroesAndPetsController
from .controller import get_controller

__all__ = ["HeroesAndPetsController", "get_controller"]
