"""Turn a recorded outpost route into bot steps, including portals, wurm rides and leaving the outpost on foot."""

from __future__ import annotations

import math
from typing import Any
from typing import Callable
from typing import cast

PORTAL_EXTENSION_DISTANCE = 450.0

# Time limits for route postconditions; a timeout stops the route instead of hanging it.
BLESSING_EFFECT_TIMEOUT_MS = 10_000
PARTY_REGROUP_TIMEOUT_MS = 60_000
FORM_CHANGE_TIMEOUT_MS = 30_000
MAP_TRANSFER_TIMEOUT_MS = 90_000


def _xy(data: dict[str, Any], key: str) -> tuple[float, float]:
    value = data[key]
    return float(value[0]), float(value[1])


def segment_steps(segment: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    """Return ordered movement steps, preserving legacy path-only routes."""

    declared = segment.get("steps")
    if isinstance(declared, (list, tuple)):
        declared_steps = cast(list[object] | tuple[object, ...], declared)
        steps: list[dict[str, Any]] = []
        for step in declared_steps:
            if not isinstance(step, dict):
                raise TypeError("OutpostRunner route steps must be dictionaries")
            steps.append(cast(dict[str, Any], step).copy())
        return tuple(steps)
    path = list(segment.get("path", []))
    return ({"type": "path", "path": path},) if path else ()


def extended_portal_path(
    points: list[tuple[float, float]],
    extension_distance: float = PORTAL_EXTENSION_DISTANCE,
    approach_origin: tuple[float, float] | None = None,
) -> list[tuple[float, float]]:
    """Add a forward point beyond a captured portal edge when heading is known."""

    route = [(float(x), float(y)) for x, y in points]
    if not route:
        return route
    if len(route) >= 2:
        previous, endpoint = route[-2], route[-1]
    elif approach_origin is not None:
        previous = (float(approach_origin[0]), float(approach_origin[1]))
        endpoint = route[-1]
    else:
        return route
    dx = endpoint[0] - previous[0]
    dy = endpoint[1] - previous[1]
    length = math.hypot(dx, dy)
    if length <= 1.0:
        return route
    scale = float(extension_distance) / length
    return [
        *route,
        (endpoint[0] + dx * scale, endpoint[1] + dy * scale),
    ]


def register_outpost_departure(
    bot: Any,
    points: list[tuple[float, float]],
    target_map_id: int,
    step_name: str,
) -> None:
    """Register an outpost exit through the public movement owner."""

    bot.Move.FollowPathAndExitMap(
        extended_portal_path(points),
        target_map_id=target_map_id,
        step_name=step_name,
    )


def requires_physical_outpost_departure(
    outpost_id: int,
    segments: list[dict[str, Any]],
) -> bool:
    """Return whether a route starts by crossing a physical outpost portal."""

    if not segments:
        return False
    return int(segments[0].get("map_id", 0)) != int(outpost_id)


def _hero_slot_skill(hero_position: int, slot: int) -> int | None:
    from py4gw.engine.systems.global_cache import GLOBAL_CACHE

    bar = list(GLOBAL_CACHE.SkillBar.GetHeroSkillbar(hero_position) or [])
    if len(bar) < slot:
        return None
    skill = bar[slot - 1]
    return int(getattr(getattr(skill, "id", None), "id", 0) or 0)


def _expected_hero_count() -> int:
    from py4gw.engine.game.Party import Party

    heroes = list(Party.GetHeroes() or [])
    return max(int(Party.GetHeroCount() or 0), len(heroes))


def _party_slot_one() -> tuple[int | None, tuple[int | None, ...]]:
    from py4gw.engine.game.Party import Party
    from py4gw.engine.systems.global_cache import GLOBAL_CACHE

    player_skill = int(GLOBAL_CACHE.SkillBar.GetSkillIDBySlot(1) or 0)
    heroes = list(Party.GetHeroes() or [])
    expected_count = _expected_hero_count()
    if len(heroes) != expected_count:
        return player_skill, tuple(None for _ in range(expected_count))
    return player_skill, tuple(_hero_slot_skill(position, 1) for position, _hero in enumerate(heroes, start=1))


def _junundu_strike_id() -> int:
    from py4gw.engine.systems.global_cache import GLOBAL_CACHE

    return int(GLOBAL_CACHE.Skill.GetID("Junundu_Strike") or 0)


def full_hero_party_in_junundu() -> bool:
    strike_id = _junundu_strike_id()
    player_skill, hero_skills = _party_slot_one()
    return bool(
        strike_id and player_skill == strike_id and all(skill == strike_id for skill in hero_skills)
    )


def full_hero_party_in_human_form() -> bool:
    strike_id = _junundu_strike_id()
    player_skill, hero_skills = _party_slot_one()
    observed = (player_skill,) + hero_skills
    return bool(
        strike_id and all(skill is not None for skill in observed) and all(skill != strike_id for skill in observed)
    )


def _required_heroes_close(center_xy: tuple[float, float], radius: float) -> bool:
    from py4gw.engine.game.Agent import Agent
    from py4gw.engine.game.Party import Party

    heroes = list(Party.GetHeroes() or [])
    if len(heroes) != _expected_hero_count():
        return False
    for hero in heroes:
        agent_id = int(getattr(hero, "agent_id", 0) or 0)
        if (
            agent_id <= 0
            or not Agent.IsValid(agent_id)
            or Agent.IsDead(agent_id)
            or math.dist(center_xy, Agent.GetXY(agent_id)) > radius
        ):
            return False
    return True


def _blessing_active(effect_ids: tuple[int, ...]) -> bool:
    from py4gw.engine.game.Effect import Effects
    from py4gw.engine.game.Player import Player

    player_id = int(Player.GetAgentID() or 0)
    return player_id > 0 and any(Effects.HasEffect(player_id, effect_id) for effect_id in effect_ids)


def _timed_condition(condition: Callable[[], bool], timeout_ms: int, label: str) -> Any:
    """Build a library WaitUntilNode that waits for a route postcondition.

    A read error is logged (not swallowed) and the wait keeps polling until its
    time limit; the timeout fails the step instead of hanging the route.
    """
    import PySystem

    from py4gw.engine.basics.BehaviorTree import BehaviorTree
    from py4gw.engine.basics.Console import ConsoleLog

    def _check() -> BehaviorTree.NodeState:
        try:
            met = condition()
        except Exception as exc:
            ConsoleLog("OutpostRunner", f"{label}: check failed: {exc}", PySystem.Console.MessageType.Error)
            return BehaviorTree.NodeState.RUNNING
        return BehaviorTree.NodeState.SUCCESS if met else BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.WaitUntilNode(
            condition_fn=_check,
            throttle_interval_ms=200,
            timeout_ms=timeout_ms,
            name=label,
        )
    )


def _register_tree(bot: Any, build_tree: Callable[[], Any], label: str) -> None:
    """Run a library behavior tree as one Botting step; a failure stops the route."""

    def _run_tree():
        import PySystem

        from py4gw.engine.basics.Console import ConsoleLog
        from py4gw.engine.bot_building.Routines import Routines

        succeeded = yield from Routines.Yield.RunBehaviorTree(build_tree())
        if not succeeded:
            ConsoleLog("OutpostRunner", f"{label}: step failed.", PySystem.Console.MessageType.Error)
            bot.helpers.Events.on_unmanaged_fail()

    bot.States.AddCustomState(_run_tree, label)


def _sequence(label: str, children: list[Any]) -> Any:
    from py4gw.engine.basics.BehaviorTree import BehaviorTree

    return BehaviorTree(BehaviorTree.SequenceNode(children=children, name=label))


def _register_blessing(bot: Any, data: dict[str, Any], label: str) -> None:
    approach_xy = _xy(data, "player_approach_xy")
    target_xy = _xy(data, "target_xy")
    effect_ids = tuple(int(value) for value in data["effect_ids"])
    button = max(0, int(data.get("visible_button", 1)) - 1)

    def _build() -> Any:
        from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT

        return _sequence(
            label,
            [
                BT.TakeBlessing(pos=[approach_xy, target_xy], buttons=button, log=True),
                _timed_condition(lambda: _blessing_active(effect_ids), BLESSING_EFFECT_TIMEOUT_MS, f"{label}: blessing active"),
            ],
        )

    _register_tree(bot, _build, label)


def _register_enter_junundu(bot: Any, data: dict[str, Any], label: str) -> None:
    target_xy = _xy(data, "target_xy")
    approach_xy = _xy(data, "player_approach_xy")
    regroup_xy = _xy(data, "party_regroup_xy") if "party_regroup_xy" in data else target_xy
    regroup_radius = float(data.get("party_regroup_radius", 300.0))
    bot.Move.FollowAutoPath([approach_xy], step_name=f"{label}: approach")
    bot.Party.FlagAllHeroes(*regroup_xy)
    _register_tree(
        bot,
        lambda: _timed_condition(
            lambda: _required_heroes_close(regroup_xy, regroup_radius),
            PARTY_REGROUP_TIMEOUT_MS,
            f"{label}: party regrouped",
        ),
        f"{label}: regroup",
    )
    bot.Interact.WithGadgetAtXY(*target_xy, step_name=f"{label}: interact")
    _register_tree(
        bot,
        lambda: _timed_condition(full_hero_party_in_junundu, FORM_CHANGE_TIMEOUT_MS, f"{label}: party in Junundu"),
        f"{label}: transform",
    )
    bot.Party.UnflagAllHeroes()


def _register_verify_human_form(bot: Any, label: str) -> None:
    _register_tree(
        bot,
        lambda: _timed_condition(full_hero_party_in_human_form, FORM_CHANGE_TIMEOUT_MS, f"{label}: party in human form"),
        label,
    )


def _register_npc_dialog_sequence(
    bot: Any,
    data: dict[str, Any],
    label: str,
) -> None:
    model_id_or_encoded_name: int | str = data["model_id_or_encoded_name"]
    button_numbers = [int(value) for value in data["button_numbers"]]
    target_map_id = int(data["target_map_id"])

    def _build() -> Any:
        from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT

        # Same composition the library uses for a multi-page dialogue by model.
        return _sequence(
            label,
            [
                BT.MoveToModelID(modelID_or_encStr=model_id_or_encoded_name, log=True),
                BT.TargetAgentByModelIDAndAutoDialog(
                    modelID_or_encStr=model_id_or_encoded_name,
                    buttons=button_numbers,
                    log=True,
                ),
                BT.WaitForMapLoad(map_id=target_map_id, timeout_ms=MAP_TRANSFER_TIMEOUT_MS),
            ],
        )

    _register_tree(bot, _build, label)


def register_botting_segment(
    bot: Any,
    route_name: str,
    segment_index: int,
    segment: dict[str, Any],
    target_map_id: int = 0,
    resume_key_prefix: str = "",
) -> bool:
    """Register one shared movement segment and report whether it owns map travel."""

    steps = segment_steps(segment)
    owns_map_travel = False
    for step_index, step in enumerate(steps, start=1):
        step_type = str(step.get("type", "")).strip().lower()
        label = str(step.get("name") or f"{route_name} segment {segment_index + 1} step {step_index}")
        resume_key = f"{resume_key_prefix}:segment:{segment_index}:step:{step_index}" if resume_key_prefix else None
        if step_type == "path":
            points = list(step.get("path", []))
            if not points:
                continue
            if target_map_id and step_index == len(steps):
                portal_path = (
                    [*points, _xy(segment, "portal_exit_xy")]
                    if "portal_exit_xy" in segment
                    else extended_portal_path(points)
                )
                exit_kwargs: dict[str, Any] = {
                    "target_map_id": target_map_id,
                    "step_name": label,
                }
                if resume_key is not None:
                    exit_kwargs["resume_key"] = resume_key
                bot.Move.FollowPathAndExitMap(portal_path, **exit_kwargs)
                owns_map_travel = True
            else:
                path_kwargs: dict[str, Any] = {"step_name": label}
                if resume_key is not None:
                    path_kwargs["resume_key"] = resume_key
                bot.Move.FollowAutoPath(points, **path_kwargs)
            continue
        if step_type == "direct_path":
            points = list(step.get("path", []))
            if points:
                bot.Move.FollowPath(points, step_name=label)
            continue
        if step_type == "blessing":
            _register_blessing(bot, step, label)
            continue
        if step_type == "enter_junundu":
            _register_enter_junundu(bot, step, label)
            continue
        if step_type == "verify_human_form":
            _register_verify_human_form(bot, label)
            continue
        if step_type == "npc_dialog_sequence":
            _register_npc_dialog_sequence(bot, step, label)
            owns_map_travel = True
            continue
        raise ValueError(
            f"Unsupported OutpostRunner route step type: {step_type!r}; "
            "route mechanics only compose registered public py4gw owners"
        )
    return owns_map_travel
