"""Hero fight formation: the follower heroes flagged into HeroAI's selected formation, facing the foes.

Each hero takes the formation slot an account in its party position would (HeroAI's
``formation_position``), so heroes and accounts share one shape without overlapping. A fight
script calls ``face_foes`` when a fight starts, ``follow`` while it moves on, and ``clear`` after.
"""

from __future__ import annotations

import math

from py4gw.engine.basics.Utils import Utils
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Party import Party
from py4gw.engine.game.Player import Player
from py4gw.engine.systems.game_checks.Agents import Agents
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

Point = tuple[float, float]

MAX_HEROES = 7


def _now_ms() -> int:
    return int(Utils.GetBaseTimestamp())


def _distance(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


class Formation:
    """The heroes' fight formation: set, followed as the player moves, held, and cleared."""

    ENGAGE_RANGE = 600.0  # first flagged once a foe is this near (face_foes' default)
    REFORM_DISTANCE = 600.0  # moved this far from the formation: set again where we are
    FOLLOW_MS = 2000  # re-forming round us while a fight moves, at most this often
    SETTLE_MS = 1000  # after a clear, the queued unflags need this long to reach the game

    formed: bool = False
    held: bool = False
    on_us: bool = False  # set round the player by face_foes, not at a script's spot
    at: Point = (0.0, 0.0)
    last_follow_ms: int = 0
    last_fight_ms: int = 0
    cleared_ms: int = 0

    @staticmethod
    def _hero_slots() -> list[tuple[int, int]]:
        """(agent id, formation slot) per hero: slot = party position - 1, heroes after the players."""
        players = int(Party.GetPlayerCount() or 0)
        slots: list[tuple[int, int]] = []
        for hero in range(1, min(int(Party.GetHeroCount() or 0), MAX_HEROES) + 1):
            agent_id = int(Party.Heroes.GetHeroAgentIDByPartyPosition(hero) or 0)
            if agent_id > 0:
                slots.append((agent_id, players + hero - 2))
        return slots

    @staticmethod
    def set(face_x: float, face_y: float, at_x: float | None = None, at_y: float | None = None) -> int:
        """Flag each hero into its slot round the player (or the spot), facing (face_x, face_y).
        Returns how many heroes were flagged."""
        x, y = Player.GetXY() if at_x is None or at_y is None else (at_x, at_y)
        facing = math.atan2(face_y - y, face_x - x) if _distance((x, y), (face_x, face_y)) > 1 else 0.0
        zplane = int(Agent.GetZPlane(Player.GetAgentID()))
        publisher = GLOBAL_CACHE.ShMem.follow_publisher
        flagged = 0
        for agent_id, slot in Formation._hero_slots():
            spot = publisher.formation_position(slot, x, y, facing, zplane)
            if spot is None:
                continue
            GLOBAL_CACHE.Party.Heroes.FlagHero(agent_id, spot[0], spot[1])
            flagged += 1
        Formation.formed = flagged > 0
        Formation.on_us = False
        Formation.at = (float(x), float(y))
        return flagged

    @staticmethod
    def clear() -> None:
        """Every hero's own flag cancelled, then the party-wide one, so the heroes follow again.
        UnflagHero takes the hero's party position, unlike FlagHero's agent id."""
        for hero in range(1, min(int(Party.GetHeroCount() or 0), MAX_HEROES) + 1):
            GLOBAL_CACHE.Party.Heroes.UnflagHero(hero)
        GLOBAL_CACHE.Party.Heroes.UnflagAllHeroes()
        Formation.formed = False
        Formation.held = False
        Formation.on_us = False
        Formation.cleared_ms = _now_ms()

    @staticmethod
    def hold(hold: bool) -> None:
        """Keep the formation up between fights (waves at one spot); False clears it."""
        Formation.held = hold
        if not hold:
            Formation.clear()

    @staticmethod
    def settling() -> bool:
        """True just after a clear, while the queued unflags still reach the game: don't move yet."""
        return _now_ms() - Formation.cleared_ms < Formation.SETTLE_MS

    @staticmethod
    def face_foes(foe_range: float, engage_range: float = 0.0) -> bool:
        """Set the formation round the player facing the foes within ``foe_range``, unless already
        formed near here. Only once a foe is within ``engage_range`` (0: ENGAGE_RANGE). True if set."""
        if Formation.formed and (Formation.held or _distance(Player.GetXY(), Formation.at) <= Formation.REFORM_DISTANCE):
            return False
        px, py = Player.GetXY()
        first = engage_range if engage_range > 0 else Formation.ENGAGE_RANGE
        if not Formation.formed and not Agents.GetFilteredEnemyArray(px, py, min(first, foe_range)):
            return False
        foes = [Agent.GetXY(agent_id) for agent_id in Agents.GetFilteredEnemyArray(px, py, foe_range)]
        if not foes:
            return False
        Formation.set(sum(f[0] for f in foes) / len(foes), sum(f[1] for f in foes) / len(foes))
        Formation.on_us = Formation.formed
        return Formation.formed

    @staticmethod
    def update_for_fight(in_combat: bool, foe_range: float = 1200.0, release_ms: int = 1500) -> None:
        """One frame of the fight formation: set facing the foes when a fight starts, followed while it
        moves, cleared ``release_ms`` after it ends. A held formation or one at a script's spot is left
        to its script."""
        now = _now_ms()
        if in_combat:
            Formation.last_fight_ms = now
            if Formation.formed:
                Formation.follow(foe_range)
            else:
                Formation.face_foes(foe_range)
            return
        if (Formation.formed and Formation.on_us and not Formation.held
                and now - Formation.last_fight_ms >= release_ms):
            Formation.clear()

    @staticmethod
    def follow(foe_range: float) -> None:
        """While a fight moves on, set the formation round the player again so heroes aren't left
        behind. Not for a held formation or one at a script's spot; every FOLLOW_MS at most."""
        if Formation.held or (Formation.formed and not Formation.on_us):
            return
        now = _now_ms()
        if Formation.last_follow_ms and now - Formation.last_follow_ms < Formation.FOLLOW_MS:
            return
        Formation.last_follow_ms = now
        Formation.face_foes(foe_range)
