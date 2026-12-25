"""Blessings from the NPCs outside towns: which one is active, and the nearest NPC that gives one."""

import math
from enum import Enum

from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Effect import Effects
from py4gw.engine.game.Player import Player


class Blessings(Enum):
    # — Nightfall: Sunspear promotion bounties —
    Corsair_Bounty   = (1794, 1842, 1971, 1972)
    Giant_Hunt       = (1853, 1963, 1964)
    Heket_Hunt       = (1837, 1838, 1977, 1978)
    Kournan_Bounty   = (1839, 1843, 1979, 1980)
    Mandragor_Hunt   = (1791, 1840, 1841, 1852, 1961, 1962)
    Minotaur_Hunt    = (1832, 1969, 1970)
    Monster_Hunt     = (1822, 1823, 1824, 1825, 1850, 1959, 1960, 2043, 2044)
    Plant_Hunt       = (1795, 1833, 1834, 1973, 1974)
    Skale_Hunt       = (1790, 1835, 1836, 1975, 1976)
    Skree_Battle     = (1792, 1828, 1965, 1966)
    Undead_Hunt      = (1796, 1854, 1981, 1982)
    Insect_Hunt      = (1967)

    # — Nightfall: Lightbringer promotion bounties —
    Anguish_Hunt     = (1898, 2040)
    Demon_Hunt       = (1831,)
    Dhuum_Battle     = (1844, 2030, 2031)
    Elemental_Hunt   = (1826, 1827, 1846, 2032, 2033)
    Margonite_Battle = (1849, 2036, 2037)
    Menzies_Battle   = (1845, 2038, 2039)
    Monolith_Hunt    = (1847, 1848, 2034, 2035)
    Titan_Hunt       = (1851, 2041, 2042)

    # — Factions —
    Blessing_of_the_Kurzicks = (593, 912)
    Blessing_of_the_Luxons   = (1947, 1946)

    # — Eye of the North —
    Dwarven_Raider           = (2445, 2446, 2447, 2448, 2549, 2565, 2566, 2567, 2568)
    Vanguard_Patrol          = (2457, 2458, 2459, 2460, 2550, 2578)
    Asuran_Bodyguard         = (2434, 2435, 2436, 2481, 2548, 2552)
    Norn_Hunting_Party       = (2469, 2470, 2471, 2472, 2551, 2591, 2592, 2593, 2594)

    def __init__(self, *ids):
        self.ids = ids

    @classmethod
    def all_ids(cls) -> list[int]:
        """Flatten every member’s IDs into one list."""
        return [i for member in cls for i in member.ids]

    @classmethod
    def any_active(cls, me) -> bool:
        """Return True if any of these IDs has an active effect on `me`."""
        return any(Effects.EffectExists(me, i) for i in cls.all_ids())

    @classmethod
    def normalize_name(cls, name: str) -> str:
        """Normalize a member name like Corsair_Bounty" → "Corsair Bounty"""
        return name.replace('_', ' ').title()


class BlessingNpc(Enum):
    Sunspear_Scout      = (4778, 4776)
    Wandering_Priest    = (5384, 5383)
    Vabbian_Scout       = (5632,)
    Ghostly_Scout       = (5547, 5548)
    Ghostly_Priest      = (5615,)
    Whispers_Informants = (5218, 5683)
    Forgotten_Warden    = (5002,)
    Kurzick_Priest      = (593, 912, 3426)
    Luxon_Priest        = (1947, 3641)
    Beacons_of_Droknar  = (5865,)
    Ascalonian_Refugees = (1986, 1987, 6044, 6045, 6043)
    Asuran_Krewe        = (6755, 6756, 6775, 6779)
    Norn_Hunters        = (6374, 6380)

    def __init__(self, *mids: int):
        self.model_ids = mids


def has_any_blessing(agent_id: int) -> bool:
    return any(Effects.EffectExists(agent_id, skill_id) for skill_id in Blessings.all_ids())


def get_blessing_npc() -> tuple[BlessingNpc | None, int | None]:
    mx, my = Player.GetXY()
    best, best_d = (None, None), float('inf')
    for npc in BlessingNpc:
        for ag in AgentArray.GetAgentArray():
            if Agent.GetModelID(ag) in npc.model_ids:
                ax, ay = Agent.GetXY(ag)
                d = math.dist((mx, my), (ax, ay))
                if d < best_d:
                    best, best_d = (npc, ag), d
    if best[1]:
        Player.ChangeTarget(best[1])
    return best
