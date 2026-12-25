"""What the Shadow Form builds share."""

from __future__ import annotations

import math
from collections.abc import Generator
from typing import Any

from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

VAETTIR_SPOTS = ((10980, -21532), (11461, -17282))  # Where the Vaettirs are killed in Jaga Moraine.


def vector_angle(a: tuple[float, float], b: tuple[float, float]) -> float:
    """The cosine of the angle between the two: 1 is the same direction, -1 the opposite."""
    lengths = math.hypot(*a) * math.hypot(*b)
    return (a[0] * b[0] + a[1] * b[1]) / lengths if lengths else 1


def target_enemy_behind() -> Generator[Any, Any, None]:
    """Target the enemy most opposite to the nearest Vaettir spot, so that Heart of Shadow jumps towards it."""
    here = Player.GetXY()
    goal = min(reversed(VAETTIR_SPOTS), key=lambda spot: Utils.Distance(here, spot))
    to_goal = (goal[0] - here[0], goal[1] - here[1])
    best_enemy = 0
    best_score = 1.0
    for enemy in Routines.Agents.GetFilteredEnemyArray(here[0], here[1], Range.Spellcast.value):
        if Agent.IsDead(enemy):
            continue
        position = Agent.GetXY(enemy)
        score = vector_angle(to_goal, (position[0] - here[0], position[1] - here[1]))
        if score < best_score:
            best_score = score
            best_enemy = enemy
    if best_enemy:
        yield from Routines.Yield.Agents.ChangeTarget(best_enemy)
    else:
        yield from Routines.Yield.Agents.TargetNearestEnemy(Range.Earshot.value)


def not_hexed_enemy() -> int:
    x, y = Player.GetXY()
    enemies = Routines.Agents.GetFilteredEnemyArray(x, y, Range.Spellcast.value)
    return next((enemy for enemy in enemies if not Agent.IsDead(enemy) and not Agent.IsHexed(enemy)), 0)


def keep_shroud_of_distress(build: Any) -> Generator[Any, Any, None]:
    """Cast Shroud of Distress when it is about to end, unless Shadow Form needs to be cast first."""
    player_id = Player.GetAgentID()

    def ends_within(skill_id: int, milliseconds: int) -> bool:
        has_effect = Routines.Checks.Effects.HasBuff(player_id, skill_id)
        return has_effect and GLOBAL_CACHE.Effects.GetEffectTimeRemaining(player_id, skill_id) <= milliseconds

    if ends_within(build.shadow_form, 4000) or not Routines.Checks.Skills.IsSkillIDReady(build.shroud_of_distress):
        return
    has_shroud = Routines.Checks.Effects.HasBuff(player_id, build.shroud_of_distress)
    if not has_shroud or ends_within(build.shroud_of_distress, 2000):
        yield from build.CastSkillID(build.shroud_of_distress, log=False, aftercast_delay=1350)


def wait_until_ready(build: Any) -> Generator[Any, Any, bool]:
    """False, after a short wait, while the build must not cast: loading, dead, looting or finished."""
    if not Routines.Checks.Map.MapValid() or Agent.IsDead(Player.GetAgentID()):
        yield from Routines.Yield.wait(1000)
        return False
    if not Routines.Checks.Skills.CanCast():
        yield from Routines.Yield.wait(100)
        return False
    if build.routine_finished or build.is_looting:
        yield from Routines.Yield.wait(1000)
        return False
    return True


def run_dervish(build: Any) -> Generator[Any, Any, None]:
    """The skill loop of the dervish runners."""
    while True:
        if not (yield from wait_until_ready(build)):
            continue
        yield from build._ShadowFormWatcher()
        yield from build._ShroudOfDistressWatcher()
        yield from build._StabilityWatcher()
        yield from build._StanceWatcher()
        yield from build._IAUWatcher()  # Against cripple and knock-down.
        yield from build._DefensiveWatcher()
        yield from build._BlockedEscapeWatcher()
        yield from Routines.Yield.wait(100)
