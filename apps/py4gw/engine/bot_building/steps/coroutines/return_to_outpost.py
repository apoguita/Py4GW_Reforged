"""Resign and return to the outpost, for the solo farmers."""

from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.systems.global_cache import GLOBAL_CACHE


def return_to_outpost():
    if Map.IsOutpost():
        return

    is_explorable = Map.IsExplorable()
    while is_explorable:
        is_map_ready = Map.IsMapReady()
        is_party_loaded = GLOBAL_CACHE.Party.IsPartyLoaded()
        is_party_defeated = GLOBAL_CACHE.Party.IsPartyDefeated() or Player.GetMorale() < 100

        if is_map_ready and is_party_loaded and is_explorable and is_party_defeated:
            yield from Routines.Yield.Player.Resign()
            yield from Routines.Yield.wait(2000)
            GLOBAL_CACHE.Party.ReturnToOutpost()
        else:
            is_explorable = Map.IsExplorable()
            yield from Routines.Yield.wait(4000)
