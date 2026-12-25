"""Talk to NPCs and escort them, for bots that are ticked every frame by an FSM."""

from __future__ import annotations

import time
from typing import Any

from py4gw.engine.basics.Timer import Timer
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Player import Player

RETRY_SECONDS = 5


def _npcs_within(distance: float) -> list[int]:
    return AgentArray.Filter.ByDistance(AgentArray.GetNPCMinipetArray(), Agent.GetXY(Player.GetAgentID()), distance)


def _interact(state: Any) -> None:
    Player.Interact(state.current_target_id, call_target=False)
    state.has_interacted = True
    state.last_interaction_time = time.time()


def interact_with_quest_giver(state: Any) -> None:
    """Talk to an NPC that shows a quest marker. `state` keeps the target between frames."""
    givers = [agent_id for agent_id in _npcs_within(5000) if Agent.HasQuest(agent_id)]
    if not givers:
        state.current_target_id = None
        state.has_interacted = False
        return
    if state.current_target_id is None or not Agent.HasQuest(state.current_target_id):
        state.current_target_id = givers[0]
        state.has_interacted = False
        state.last_interaction_time = 0
    if not state.has_interacted:
        _interact(state)
    if time.time() - state.last_interaction_time >= RETRY_SECONDS:
        state.has_interacted = False


def interact_with_npc(state: Any) -> None:
    """Talk to an NPC next to the player. `state` keeps the target between frames."""
    npcs = _npcs_within(800)
    if not npcs:
        state.current_target_id = None
        state.has_interacted = False
        state.last_interaction_time = 0
        return
    if state.current_target_id not in npcs:
        state.current_target_id = npcs[0]
        state.has_interacted = False
    if not state.has_interacted or time.time() - state.last_interaction_time >= RETRY_SECONDS:
        _interact(state)


def follow_path_slowly(path: Any, movement: Any, pause: Timer, delay_ms: int) -> None:
    """Walk a path with a pause at every point, so that an escorted NPC keeps up."""
    movement.update()
    if movement.is_following():
        return
    if pause.IsStopped():
        pause.Start()
    elif pause.HasElapsed(delay_ms):
        pause.Stop()
        point = path.advance()
        if point is not None:
            movement.move_to_waypoint(point[0], point[1])
