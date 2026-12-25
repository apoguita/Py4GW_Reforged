"""HeroesAndPets Formation: heroes take HeroAI formation slots after the players, face the foes, and clear."""

from __future__ import annotations

import importlib.util
import math
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
FORMATION_PY = ROOT / "apps" / "py4gw" / "engine" / "systems" / "system_settings" / "heroes_and_pets" / "formation.py"


class World:
    """Game state the stubs read: party make-up, positions, foes, and the commands sent."""

    players = 1
    heroes: list[int] = []
    player_xy = (0.0, 0.0)
    foes: dict[int, tuple[float, float]] = {}
    now = 10_000
    flags: list[tuple[int, float, float]] = []
    unflagged: list[object] = []
    slots_asked: list[tuple[int, float]] = []


class FakePublisher:
    def formation_position(self, slot: int, x: float, y: float, facing: float, zplane: int):
        World.slots_asked.append((slot, facing))
        if slot >= 11:
            return None
        return (x + slot * 10.0, y)


def _load() -> Any:
    def mod(name: str, **attrs: Any) -> types.ModuleType:
        m = types.ModuleType(name)
        for key, value in attrs.items():
            setattr(m, key, value)
        return m

    party = types.SimpleNamespace(
        GetPlayerCount=lambda: World.players,
        GetHeroCount=lambda: len(World.heroes),
        Heroes=types.SimpleNamespace(GetHeroAgentIDByPartyPosition=lambda pos: World.heroes[pos - 1]),
    )
    cache = types.SimpleNamespace(
        ShMem=types.SimpleNamespace(follow_publisher=FakePublisher()),
        Party=types.SimpleNamespace(Heroes=types.SimpleNamespace(
            FlagHero=lambda agent_id, x, y: World.flags.append((agent_id, x, y)),
            UnflagHero=lambda pos: World.unflagged.append(pos),
            UnflagAllHeroes=lambda: World.unflagged.append("all"),
        )),
    )

    def enemies(x: float, y: float, rng: float, aggressive_only: bool = False) -> list[int]:
        return [a for a, (fx, fy) in World.foes.items() if math.hypot(fx - x, fy - y) <= rng]

    stubs = {
        "py4gw": mod("py4gw"),
        "py4gw.engine.game.Agent": mod("py4gw.engine.game.Agent", Agent=types.SimpleNamespace(
            GetZPlane=lambda agent_id: 0, GetXY=lambda agent_id: World.foes[agent_id])),
        "py4gw.engine.systems.global_cache": mod("py4gw.engine.systems.global_cache", GLOBAL_CACHE=cache),
        "py4gw.engine.game.Party": mod("py4gw.engine.game.Party", Party=party),
        "py4gw.engine.game.Player": mod("py4gw.engine.game.Player", Player=types.SimpleNamespace(
            GetXY=lambda: World.player_xy, GetAgentID=lambda: 1)),
        "py4gw.engine.systems.game_checks.Agents": mod("py4gw.engine.systems.game_checks.Agents", Agents=types.SimpleNamespace(
            GetFilteredEnemyArray=enemies)),
        "py4gw.engine.basics.Utils": mod("py4gw.engine.basics.Utils", Utils=types.SimpleNamespace(
            GetBaseTimestamp=lambda: World.now)),
    }
    with mock.patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location("heroes_and_pets_formation_under_test", FORMATION_PY)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


formation: Any = _load()
Formation = formation.Formation


class FormationTests(unittest.TestCase):
    def setUp(self) -> None:
        World.players = 1
        World.heroes = [101, 102, 103]
        World.player_xy = (0.0, 0.0)
        World.foes = {}
        World.now = 10_000
        World.flags = []
        World.unflagged = []
        World.slots_asked = []
        Formation.formed = Formation.held = Formation.on_us = False
        Formation.at = (0.0, 0.0)
        Formation.last_follow_ms = Formation.last_fight_ms = Formation.cleared_ms = 0

    def test_heroes_take_the_slots_after_the_players(self) -> None:
        World.players = 2  # leader + one account: the account has slot 0, heroes start at slot 1

        flagged = Formation.set(100.0, 0.0)

        self.assertEqual(flagged, 3)
        self.assertEqual([slot for slot, _ in World.slots_asked], [1, 2, 3])
        self.assertEqual([agent for agent, _, _ in World.flags], [101, 102, 103])
        self.assertTrue(Formation.formed)

    def test_facing_points_at_the_target(self) -> None:
        Formation.set(0.0, 100.0)

        self.assertAlmostEqual(World.slots_asked[0][1], math.pi / 2)

    def test_heroes_past_the_formation_are_not_flagged(self) -> None:
        World.players = 11
        World.heroes = [101, 102]  # slots 10 and 11; the formation has 11 slots (0-10)

        self.assertEqual(Formation.set(100.0, 0.0), 1)

    def test_face_foes_waits_for_a_foe_within_the_engage_range(self) -> None:
        World.foes = {7: (900.0, 0.0)}

        self.assertFalse(Formation.face_foes(1200.0))
        self.assertEqual(World.flags, [])

        World.foes = {7: (500.0, 0.0), 8: (900.0, 0.0)}
        self.assertTrue(Formation.face_foes(1200.0))
        self.assertTrue(Formation.on_us)

    def test_face_foes_is_not_redone_near_the_formation(self) -> None:
        World.foes = {7: (500.0, 0.0)}
        Formation.face_foes(1200.0)
        World.flags = []

        World.player_xy = (300.0, 0.0)
        self.assertFalse(Formation.face_foes(1200.0))

        World.player_xy = (700.0, 0.0)
        self.assertTrue(Formation.face_foes(1200.0))

    def test_clear_unflags_each_hero_by_party_position_then_all(self) -> None:
        Formation.set(100.0, 0.0)
        World.now = 20_000

        Formation.clear()

        self.assertEqual(World.unflagged, [1, 2, 3, "all"])
        self.assertFalse(Formation.formed)
        self.assertTrue(Formation.settling())
        World.now = 21_500
        self.assertFalse(Formation.settling())

    def test_follow_leaves_a_spot_formation_alone(self) -> None:
        Formation.set(100.0, 0.0, 500.0, 500.0)  # at a script's spot: on_us stays False
        World.foes = {7: (100.0, 0.0)}
        World.player_xy = (2000.0, 0.0)
        World.flags = []

        Formation.follow(1200.0)

        self.assertEqual(World.flags, [])


    def test_fight_formation_sets_on_a_fight_and_clears_after_the_release(self) -> None:
        World.foes = {7: (500.0, 0.0)}
        Formation.update_for_fight(True)
        self.assertTrue(Formation.formed and Formation.on_us)

        World.foes = {}
        World.now += 1_000
        Formation.update_for_fight(False)
        self.assertTrue(Formation.formed)  # still inside the release window

        World.now += 600
        Formation.update_for_fight(False)
        self.assertFalse(Formation.formed)
        self.assertEqual(World.unflagged[-1], "all")

    def test_fight_formation_leaves_a_held_spot_alone(self) -> None:
        Formation.set(100.0, 0.0, 500.0, 500.0)
        Formation.held = True
        World.now += 10_000

        Formation.update_for_fight(False)

        self.assertTrue(Formation.formed)
        self.assertEqual(World.unflagged, [])


if __name__ == "__main__":
    unittest.main()
