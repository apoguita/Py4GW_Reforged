"""Kurzick and Luxon reputation: the factions, their priests and blessings."""

from __future__ import annotations

from enum import Enum
from typing import Tuple

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.game.Player import Player
from py4gw.engine.systems.global_cache import GLOBAL_CACHE


class Faction(Enum):
    VANGUARD = "vanguard"
    ASURAN = "asuran"
    NORN = "norn"
    DELDRIMOR = "deldrimor"
    LUXON = "luxon"
    KURZICK = "kurzick"
    SUNSPEAR = "sunspear"
    LIGHTBRINGER = "lightbringer"


# Faction point getters
def kurzick_faction() -> int:
    try:
        return int(Player.GetKurzickData()[0] or 0)
    except Exception:
        return 0


def luxon_faction() -> int:
    try:
        return int(Player.GetLuxonData()[0] or 0)
    except Exception:
        return 0


# NPC approach helper. Bare BT.Move treats the destination NPC as a wall
# (ignore_destination_obstacles defaults False), so the approach orbits.
# Arming destination-ignore drives straight at the NPC for the dialog.
def move_to_npc(pos: Tuple[float, float]) -> BehaviorTree:
    return BT.Move(
        pos,
        tolerance=120.0,
        log=True,
        ignore_destination_obstacles=True,
        destination_obstacle_ignore_distance=2500.0,
        ignore_destination_npcs=True,
        ignore_destination_gadgets=True,
    )


def confirm_effect(
    candidate_ids: Tuple[int, ...],
    name: str,
    *,
    timeout_ms: int = 10000,
    throttle_interval_ms: int = 250,
) -> BehaviorTree:
    """Succeed once any of the route's blessing/bounty effects is on the leader."""

    def _condition(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        try:
            me = int(Player.GetAgentID() or 0)
            if me > 0:
                for effect_id in candidate_ids:
                    if GLOBAL_CACHE.Effects.EffectExists(me, effect_id):
                        return BehaviorTree.NodeState.SUCCESS
        except Exception:
            pass
        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.WaitUntilNode(
            name=name,
            condition_fn=_condition,
            throttle_interval_ms=max(1, int(throttle_interval_ms)),
            timeout_ms=max(1, int(timeout_ms)),
        )
    )
