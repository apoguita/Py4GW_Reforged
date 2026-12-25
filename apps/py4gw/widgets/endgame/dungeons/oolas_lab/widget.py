from __future__ import annotations

import time
from collections.abc import Callable
from functools import partial

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import PathPoint
from py4gw.engine.bot_building.botting_tree.steps.route_points import clear_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import map_guarded_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import point_steps
from py4gw.engine.bot_building.team.accounts import return_all_accounts
from py4gw.engine.bot_building.team.accounts import travel_all_accounts
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.hero_ai.command_api import HeroAICommandAPI
from py4gw.widgets.endgame.dungeons._shared.multibox_run import MultiboxDungeonRun
from py4gw.widgets.endgame.dungeons._shared.run_statistics import TrackedDrop

# =============================================================================
# Metadata
# =============================================================================

MODULE_NAME = "Oola's Lab BT"

INI_PATH = "Widgets/Automation/Bots/Missions/Dungeons/Oolas Lab BT"
INI_FILENAME = "Oolas_Lab_BT.ini"


# =============================================================================
# Game identifiers
# =============================================================================

RATA_SUM = 640
MAGUS_STONES = 569
OOLA_LEVEL_1 = 578
OOLA_LEVEL_2 = 579
OOLA_LEVEL_3 = 580
EYE_OF_THE_NORTH = 642

LITTLE_WORKSHOP_OF_HORRORS = 827  # 0x33B

DUNGEON_KEY_MODEL_ID = 25410
FLUX_MATRIX_MODEL_ID = 22782
FLUX_GOLEM_MODEL_ID = 6885  # Malfunctioning Enduring Golem


# =============================================================================
# Runtime configuration and persistent state
# =============================================================================


# =============================================================================
# Coordinates / routes from 13 - Oolas Lab.au3
# =============================================================================

OOLA_QUEST_NPC = Vec2f(16024.0, 18468.0)

RATA_EXIT_PATH = [
    Vec2f(15282.0, 16762.0),
    Vec2f(16466.0, 14159.0),
    Vec2f(16350.0, 13500.0),
]

MAGUS_ROUTE = [
    Vec2f(9577.0, 9084.0),
    Vec2f(7546.0, 11131.0),
    Vec2f(5679.0, 14051.0),
    Vec2f(2169.0, 13586.0),
    Vec2f(725.0, 14403.0),
    Vec2f(-2036.0, 12282.0),
    Vec2f(-8071.0, 13775.0),
    Vec2f(-11306.0, 16298.0),
    Vec2f(-18157.0, 12585.0),
    Vec2f(-19310.0, 8216.0),
]
OOLA_ENTRANCE_APPROACH = Vec2f(-20086.0, 8111.0)
OOLA_ENTRANCE_TRIGGER = Vec2f(-20270.0, 8080.0)

L1_BLESSING = Vec2f(18593.0, -2488.0)
L1_ROUTE = [
    Vec2f(16334.0, -1733.0),
    Vec2f(14113.0, -1109.0),
    Vec2f(11413.0, -240.0),
    Vec2f(9894.0, -470.0),
    Vec2f(7283.0, -125.0),
    Vec2f(5417.0, 1050.0),
    Vec2f(3916.0, 3131.0),
    Vec2f(6804.0, 4698.0),
    Vec2f(4373.0, 5661.0),
    Vec2f(1043.0, 5824.0),
    Vec2f(-1053.0, 7664.0),
    Vec2f(-1946.0, 8359.0),
    Vec2f(-1809.0, 11710.0),
    Vec2f(-2475.0, 13801.0),
    Vec2f(-6297.0, 15760.0),
    Vec2f(-8931.0, 16239.0),
    Vec2f(-12272.0, 14565.0),
    Vec2f(-14100.0, 12931.0),
    Vec2f(-17567.0, 7660.0),
    Vec2f(-16947.0, 5722.0),
    Vec2f(-15680.0, 2638.0),
    Vec2f(-14968.0, 1540.0),
]
L1_DUNGEON_LOCK = Vec2f(-16724.0, -889.0)
L1_EXIT_TRIGGER = Vec2f(-17600.0, -570.0)

L2_BLESSING = Vec2f(19087.0, -19809.0)
L2_ROUTE = [
    Vec2f(17841.0, -17192.0),
    Vec2f(18331.0, -13591.0),
    Vec2f(16783.0, -12647.0),
    Vec2f(14750.0, -13529.0),
    Vec2f(13199.0, -12214.0),
    Vec2f(10829.0, -11288.0),
    Vec2f(8812.0, -10670.0),
    Vec2f(6285.0, -9975.0),
    Vec2f(3112.0, -9392.0),
    Vec2f(3511.0, -11050.0),
    Vec2f(2008.0, -11783.0),
    Vec2f(327.0, -12874.0),
    Vec2f(-4523.0, -11588.0),
    Vec2f(-7009.0, -10386.0),
    Vec2f(-10242.0, -10288.0),
]

# Pure movement step with combat disabled immediately before the Flux Golem mechanic.
L2_PRE_FLUX_PATH = [Vec2f(-10237.0, -7304.0)]

FLUX_APPROACH_PATH = [
    Vec2f(-10786.0, -8935.0),
    Vec2f(-9940.0, -10555.0),
]
L2_GOLEM_KEY_PICKUP = [
    Vec2f(-10890.95, -9301.77),
    Vec2f(-10464.18, -7148.66),
]
FLUX_LOADER = Vec2f(-7121.0, -9728.0)

L2_ROUTE_B = [
    Vec2f(-10786.0, -8935.0),
    Vec2f(-9940.0, -10555.0),
    Vec2f(-7428.0, -10507.0),
    Vec2f(-904.0, -14182.0),
    Vec2f(3759.0, -16951.0),
]
L2_BOSS_LOCK = Vec2f(4133.0, -17526.0)
L2_EXIT_ROUTE = [
    Vec2f(4449.0, -17209.0),
    Vec2f(6283.0, -19443.0),
    Vec2f(6785.0, -20737.0),
]
L2_EXIT_TRIGGER = Vec2f(6600.0, -21200.0)

L3_BLESSING = Vec2f(-14843.0, 8081.0)
L3_ROUTE = [
    Vec2f(-12231.0, 10347.0),
    Vec2f(-12898.0, 14540.0),
    Vec2f(-15512.0, 15773.0),
    Vec2f(-17266.0, 14435.0),
    Vec2f(-18527.0, 14353.0),
    Vec2f(-16969.0, 13183.0),
    Vec2f(-18092.0, 13489.0),
]
L3_FINAL_FIGHT_CENTER = Vec2f(-18092.0, 13489.0)
OOLA_FINAL_CHEST = Vec2f(-18550.0, 13076.0)

run = MultiboxDungeonRun(
    name=MODULE_NAME,
    settings=Settings(f"{INI_PATH}/{INI_FILENAME}", "global"),
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Oola.png",
    dungeon_maps=(OOLA_LEVEL_1, OOLA_LEVEL_2, OOLA_LEVEL_3),
    drops=(TrackedDrop("Storm Daggers", int(ModelID.Storm_Daggers.value)),),
    go_to_merchant=lambda key: BT.Sequence(
        name="Go To The Merchants In Eye Of The North",
        children=[
            return_all_accounts(
                RATA_SUM, "Rata Sum", (MAGUS_STONES, OOLA_LEVEL_1, OOLA_LEVEL_2, OOLA_LEVEL_3), key
            ),
            BT.LeaveParty(),
            travel_all_accounts(EYE_OF_THE_NORTH, "Eye Of The North", key),
            BT.Wait(10_000),
        ],
    ),
    come_back_from_merchant=lambda key: return_all_accounts(RATA_SUM, "Rata Sum", (), key),
)


# =============================================================================
# Small helpers
# =============================================================================


def _inside_oola() -> BehaviorTree:
    return BT.Selector(
        name="Inside Oola's Lab",
        children=[
            BT.IsCurrentMap(OOLA_LEVEL_1, log=False),
            BT.IsCurrentMap(OOLA_LEVEL_2, log=False),
            BT.IsCurrentMap(OOLA_LEVEL_3, log=False),
        ],
    )


_clear_point_steps = partial(point_steps, build=partial(clear_point, clear_area_radius=Range.Spellcast.value))


def _repeat_until_success(
    name: str,
    child: BehaviorTree,
    timeout_ms: int,
) -> BehaviorTree:
    """Expose the core RepeaterUntilSuccessNode without creating a new BT system."""
    return BehaviorTree(
        BehaviorTree.RepeaterUntilSuccessNode(
            child=BT.Node(child),
            timeout_ms=timeout_ms,
            name=name,
        )
    )


def _agent_player_number_or_model_id(agent_id: int) -> int:
    """Return the living agent PlayerNumber/ModelID used by Guild Wars NPCs."""

    getter = getattr(Agent, "GetPlayerNumber", None)
    if callable(getter):
        try:
            return int(getter(agent_id))
        except Exception:
            pass

    getter = getattr(Agent, "GetModelID", None)
    if callable(getter):
        try:
            return int(getter(agent_id))
        except Exception:
            pass

    get_agent = getattr(Agent, "GetAgentByID", None)
    if callable(get_agent):
        try:
            agent = get_agent(agent_id)
            candidates = (
                agent,
                getattr(agent, "living_agent", None),
                getattr(agent, "living", None),
            )
            for candidate in candidates:
                if candidate is None:
                    continue
                for attr_name in ("player_number", "model_id", "modelID"):
                    value = getattr(candidate, attr_name, None)
                    if value is not None:
                        return int(value)
        except Exception:
            pass

    return 0


def _scan_flux_golem(
    radius: float = Range.Compass.value,
) -> tuple[int, str, float | None]:
    """Find model 6885 inside Compass range around the player.

    Search the living-enemy array first, then dead enemies and finally the full
    agent array.  The extra arrays matter after a restart: a defeated golem can
    disappear from GetEnemyArray() before the planner resumes this named step.

    Returns:
        (agent_id, "alive" | "dead" | "unknown" | "missing", distance)
    """

    try:
        px, py = Player.GetXY()
        radius_sq = float(radius) * float(radius)

        candidate_ids: list[int] = []
        seen_ids: set[int] = set()

        for getter_name in ("GetEnemyArray", "GetDeadEnemyArray", "GetAgentArray"):
            getter = getattr(AgentArray, getter_name, None)
            if not callable(getter):
                continue

            try:
                array = getter() or []
            except Exception:
                continue

            for raw_agent_id in array:
                try:
                    agent_id = int(raw_agent_id)
                except Exception:
                    continue

                if agent_id <= 0 or agent_id in seen_ids:
                    continue

                seen_ids.add(agent_id)
                candidate_ids.append(agent_id)

        for agent_id in candidate_ids:
            try:
                if _agent_player_number_or_model_id(agent_id) != FLUX_GOLEM_MODEL_ID:
                    continue

                ax, ay = Agent.GetXY(agent_id)
                dx = float(ax) - float(px)
                dy = float(ay) - float(py)
                distance_sq = dx * dx + dy * dy

                if distance_sq > radius_sq:
                    continue

                distance = distance_sq ** 0.5

                if Agent.IsDead(agent_id):
                    return agent_id, "dead", distance

                if Agent.IsLiving(agent_id):
                    return agent_id, "alive", distance

                return agent_id, "unknown", distance

            except Exception:
                continue

    except Exception:
        pass

    return 0, "missing", None


def _new_flux_golem_state() -> dict[str, object]:
    return {
        "seen_alive": False,
        "missing_since": 0.0,
        "last_log_key": "",
    }


def _flux_log_once(
    state: dict[str, object],
    key: str,
    message: str,
    message_type=PySystem.Console.MessageType.Info,
) -> None:
    if str(state.get("last_log_key", "")) == key:
        return

    state["last_log_key"] = key
    PySystem.Console.Log(MODULE_NAME, f"[Flux] {message}", message_type)


def _flux_golem_is_alive(
    state: dict[str, object],
) -> BehaviorTree:
    """Require model 6885 to be positively identified alive before Flux starts."""

    def _check(_node: BehaviorTree.Node) -> bool:
        agent_id, status, distance = _scan_flux_golem(Range.Compass.value)

        if status == "alive":
            state["seen_alive"] = True
            state["missing_since"] = 0.0
            _flux_log_once(
                state,
                "alive",
                f"Golem {FLUX_GOLEM_MODEL_ID} found alive: agent={agent_id}, distance={distance:.0f}. Flux mechanic required.",
            )
            return True

        if status == "dead":
            state["missing_since"] = 0.0
            _flux_log_once(
                state,
                "dead",
                f"Golem {FLUX_GOLEM_MODEL_ID} found dead: agent={agent_id}, distance={distance:.0f}.",
            )
            return False

        state["missing_since"] = 0.0
        _flux_log_once(
            state,
            f"not_alive_{status}",
            (
                f"Golem {FLUX_GOLEM_MODEL_ID} not confirmed alive inside Compass range "
                f"(status={status}). Refusing to skip the Flux step."
            ),
            PySystem.Console.MessageType.Warning,
        )
        return False

    return BehaviorTree(
        BehaviorTree.ConditionNode(name=f"Flux Golem {FLUX_GOLEM_MODEL_ID} Is Alive", condition_fn=_check)
    )


def _flux_golem_is_finished(
    state: dict[str, object],
    missing_confirm_ms: int = 1_500,
) -> BehaviorTree:
    """Finish on an explicit dead golem or on a stable absence.

    The stable-absence branch is required for planner recovery.  If the script
    is restarted after the golem has already died, the newly-built BT has no
    in-memory ``seen_alive`` history and the corpse may already have vanished
    from every agent array.  In that case, remaining absent for the confirmation
    window is treated as "Flux already completed" instead of failing forever.
    """

    def _tick(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        now = time.monotonic()
        agent_id, status, distance = _scan_flux_golem(Range.Compass.value)

        if status == "alive":
            state["seen_alive"] = True
            state["missing_since"] = 0.0
            _flux_log_once(
                state,
                "alive",
                f"Golem {FLUX_GOLEM_MODEL_ID} found alive: agent={agent_id}, distance={distance:.0f}. Flux continues.",
            )
            return BehaviorTree.NodeState.FAILURE

        if status == "dead":
            state["missing_since"] = 0.0
            _flux_log_once(
                state,
                "dead",
                f"Golem {FLUX_GOLEM_MODEL_ID} confirmed dead: agent={agent_id}, distance={distance:.0f}. Flux complete.",
            )
            return BehaviorTree.NodeState.SUCCESS

        missing_since = float(state.get("missing_since", 0.0) or 0.0)
        if missing_since <= 0.0:
            state["missing_since"] = now

            if bool(state.get("seen_alive", False)):
                message = (
                    f"Golem {FLUX_GOLEM_MODEL_ID} disappeared after being seen alive "
                    f"(status={status}). Confirming absence for {missing_confirm_ms} ms."
                )
            else:
                message = (
                    f"Golem {FLUX_GOLEM_MODEL_ID} not found inside Compass range "
                    f"(status={status}). This may be a restart after the kill; "
                    f"confirming absence for {missing_confirm_ms} ms."
                )

            _flux_log_once(
                state,
                "missing_confirm",
                message,
                PySystem.Console.MessageType.Warning,
            )
            return BehaviorTree.NodeState.RUNNING

        elapsed_ms = (now - missing_since) * 1000.0
        if elapsed_ms < max(0, int(missing_confirm_ms)):
            return BehaviorTree.NodeState.RUNNING

        _flux_log_once(
            state,
            "missing_confirmed",
            (
                f"Golem {FLUX_GOLEM_MODEL_ID} absent for {int(elapsed_ms)} ms. "
                "Treating the Flux mechanic as already complete/recovered."
            ),
        )
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name=f"Flux Golem {FLUX_GOLEM_MODEL_ID} Is Finished",
            action_fn=_tick,
            aftercast_ms=100,
        )
    )


def _approach_flux_golem(
    state: dict[str, object],
    timeout_ms: int = 60_000,
    stop_distance: float = 150.0,
    missing_confirm_ms: int = 1_500,
) -> BehaviorTree:
    """Actively move to the Flux golem and stop next to it before DropBundle.

    ChangeTarget/Interact alone does not make Py4GW walk to a distant living
    agent.  This node therefore sends Player.Move() toward the golem's current
    coordinates while continuously refreshing the target position.
    """

    local_state = {
        "started": 0.0,
        "last_move": 0.0,
        "missing_since": 0.0,
        "cached_target_id": 0,
    }

    def _reset() -> None:
        local_state["started"] = 0.0
        local_state["last_move"] = 0.0
        local_state["missing_since"] = 0.0
        local_state["cached_target_id"] = 0

    def _cached_target_status() -> tuple[int, str, float | None]:
        """Keep using the already identified agent if GetEnemyArray jitters."""
        target_id = int(local_state.get("cached_target_id", 0) or 0)
        if target_id <= 0:
            return 0, "missing", None

        try:
            if _agent_player_number_or_model_id(target_id) != FLUX_GOLEM_MODEL_ID:
                return 0, "missing", None

            px, py = Player.GetXY()
            tx, ty = Agent.GetXY(target_id)
            dx = float(tx) - float(px)
            dy = float(ty) - float(py)
            distance = (dx * dx + dy * dy) ** 0.5

            if distance > Range.Compass.value:
                return 0, "missing", None
            if Agent.IsDead(target_id):
                return target_id, "dead", distance
            if Agent.IsLiving(target_id):
                return target_id, "alive", distance
        except Exception:
            pass

        return 0, "missing", None

    def _tick(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        now = time.monotonic()

        if local_state["started"] <= 0.0:
            local_state["started"] = now

        if (now - float(local_state["started"])) * 1000.0 >= timeout_ms:
            _flux_log_once(
                state,
                "approach_timeout",
                f"Timed out while approaching Golem {FLUX_GOLEM_MODEL_ID}.",
                PySystem.Console.MessageType.Warning,
            )
            _reset()
            return BehaviorTree.NodeState.FAILURE

        target_id, status, distance = _scan_flux_golem(Range.Compass.value)

        if status == "alive":
            local_state["cached_target_id"] = int(target_id)
        elif status != "dead":
            cached_id, cached_status, cached_distance = _cached_target_status()
            if cached_status != "missing":
                target_id, status, distance = cached_id, cached_status, cached_distance

        if status == "dead":
            _flux_log_once(
                state,
                "dead_during_approach",
                f"Golem {FLUX_GOLEM_MODEL_ID} died before bundle drop: agent={target_id}.",
            )
            _reset()
            return BehaviorTree.NodeState.SUCCESS

        if status != "alive":
            if not bool(state.get("seen_alive", False)):
                _flux_log_once(
                    state,
                    "approach_missing_before_seen",
                    (
                        f"Golem {FLUX_GOLEM_MODEL_ID} not found during approach (status={status}) "
                        f"and was never confirmed alive."
                    ),
                    PySystem.Console.MessageType.Warning,
                )
                _reset()
                return BehaviorTree.NodeState.FAILURE

            missing_since = float(local_state.get("missing_since", 0.0) or 0.0)
            if missing_since <= 0.0:
                local_state["missing_since"] = now
                _flux_log_once(
                    state,
                    "approach_missing_confirm",
                    (
                        f"Golem {FLUX_GOLEM_MODEL_ID} disappeared during approach. "
                        f"Waiting {missing_confirm_ms} ms to confirm."
                    ),
                    PySystem.Console.MessageType.Warning,
                )
                return BehaviorTree.NodeState.RUNNING

            if (now - missing_since) * 1000.0 < max(0, int(missing_confirm_ms)):
                return BehaviorTree.NodeState.RUNNING

            _flux_log_once(
                state,
                "approach_missing_confirmed",
                (
                    f"Golem {FLUX_GOLEM_MODEL_ID} remained absent during approach; "
                    "continuing to DropBundle cleanup."
                ),
            )
            _reset()
            return BehaviorTree.NodeState.SUCCESS

        state["seen_alive"] = True
        state["missing_since"] = 0.0
        local_state["missing_since"] = 0.0
        _flux_log_once(
            state,
            "approach_alive",
            f"Approaching Golem {FLUX_GOLEM_MODEL_ID}: agent={target_id}, distance={distance:.0f}.",
        )

        try:
            player_xy = Player.GetXY()
            tx, ty = Agent.GetXY(target_id)
        except Exception:
            return BehaviorTree.NodeState.RUNNING

        try:
            Player.ChangeTarget(target_id)
        except Exception:
            pass

        dx = float(tx) - float(player_xy[0])
        dy = float(ty) - float(player_xy[1])
        current_distance = (dx * dx + dy * dy) ** 0.5

        if current_distance <= float(stop_distance):
            _flux_log_once(
                state,
                "approach_reached",
                (
                    f"Reached Golem {FLUX_GOLEM_MODEL_ID} within {stop_distance:.0f} "
                    "units; dropping charged Flux Matrix."
                ),
            )
            _reset()
            return BehaviorTree.NodeState.SUCCESS

        # This is the important part: Interact() does not path to a distant
        # living target.  Refresh a real movement command toward the golem.
        if now - float(local_state["last_move"]) >= 0.25:
            try:
                Player.Move(float(tx), float(ty))
            except Exception:
                return BehaviorTree.NodeState.RUNNING
            local_state["last_move"] = now

        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name=f"Approach Flux Golem Model {FLUX_GOLEM_MODEL_ID}",
            action_fn=_tick,
            aftercast_ms=0,
        )
    )


# =============================================================================
# Bot initialization / preparation
# =============================================================================


def TravelToMagusStones() -> BehaviorTree:
    skip = BT.Sequence(
        name="Skip Rata Exit - Already Past It",
        children=[
            BT.Selector(
                name="Already In Magus Or Oola",
                children=[BT.IsCurrentMap(MAGUS_STONES, log=False), _inside_oola()],
            ),
            BT.Succeeder("RataExitAlreadyDone"),
        ],
    )

    normal = BT.Sequence(
        name="Leave Rata Sum",
        children=[
            BT.IsCurrentMap(RATA_SUM, log=True),
            run.supplies(False),
            BT.MoveAndExitMap(RATA_EXIT_PATH, target_map_id=MAGUS_STONES, timeout_ms=60_000, log=True),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
        ],
    )

    return BT.Selector(name="Travel To Magus Stones", children=[skip, normal])


def MagusStonesStart() -> BehaviorTree:
    return map_guarded_point(
        name="Magus Stones Start",
        map_id=MAGUS_STONES,
        child=BT.Sequence(
            name="Prepare Magus Stones Run",
            children=[BT.Succeeder("Consumables Stay Disabled Until Oola Level 1")],
        ),
        skip_if_in_maps=(OOLA_LEVEL_1, OOLA_LEVEL_2, OOLA_LEVEL_3),
    )


def EnterOolasLab(enable_consumables_on_entry: bool = True) -> BehaviorTree:
    name = "Enter Oola's Lab"
    entry = map_guarded_point(
        name=name,
        map_id=MAGUS_STONES,
        child=BT.Sequence(
            name=f"{name} From Magus Stones",
            children=[
                BT.MoveAndKill(
                    OOLA_ENTRANCE_APPROACH,
                    clear_area_radius=Range.Spirit.value,
                    move_tolerance=500.0,
                    log=False,
                ),
                BT.MoveAndExitMap(OOLA_ENTRANCE_TRIGGER, target_map_id=OOLA_LEVEL_1, timeout_ms=60_000, log=True),
                BT.WaitUntilOnExplorable(timeout_ms=30_000),
                BT.Wait(2_000),
            ],
        ),
        skip_if_in_maps=(OOLA_LEVEL_1, OOLA_LEVEL_2, OOLA_LEVEL_3),
    )
    if not enable_consumables_on_entry:
        return entry
    return BT.Sequence(
        name="Enter Oola's Lab And Resume Consumables",
        children=[entry, run.supplies(True)],
    )


# =============================================================================
# Level 1
# =============================================================================
def Level1_KeyLoot() -> BehaviorTree:
    return map_guarded_point(
        name="Oola Level 1 Key Loot",
        map_id=OOLA_LEVEL_1,
        child=BT.Sequence(
            name="Optional Dungeon Key Pickup And Open Level 1 Lock",
            children=[BT.Move(Vec2f(-14968.0, 1540.0)), BT.Wait(5_000)],
        ),
    )


def Level1_OpenLock() -> BehaviorTree:
    return map_guarded_point(
        name="Oola Level 1 Open Dungeon Lock",
        map_id=OOLA_LEVEL_1,
        child=BT.Sequence(
            name="Optional Dungeon Key Pickup And Open Level 1 Lock",
            children=[
                BT.MoveAndInteractWithGadget(
                    pos=L1_DUNGEON_LOCK,
                    search_distance=1_000.0,
                    interaction_distance=Range.Nearby.value,
                    interaction_count=2,
                    interaction_interval_ms=1_000,
                    account_settle_ms=2_000,
                    timeout_ms=30_000,
                    pause_on_combat=False,
                    multi_account=False,
                    include_self=True,
                    log=True,
                ),
            ],
        ),
        skip_if_in_maps=(OOLA_LEVEL_2, OOLA_LEVEL_3),
    )


# =============================================================================
# Level 2 / Flux Matrix mechanic
# =============================================================================


def _flux_cycle(state: dict[str, object]) -> BehaviorTree:
    """Pick up a Flux Matrix, carry it to the golem, then drop the bundle."""
    return BT.Sequence(
        name="Load Flux And Drop It On Golem",
        children=[
            BT.PickupGroundItemByModelID(
                FLUX_MATRIX_MODEL_ID,
                max_distance=10_000.0,
                timeout_ms=30_000,
                allow_unassigned=True,
                interaction_interval_ms=500,
                log=True,
            ),
            BT.Wait(2_000),

            # Move to the Flux charger.
            BT.Move(FLUX_APPROACH_PATH, pause_on_combat=False, tolerance=250.0, log=False),

            BT.MoveAndInteractWithGadget(
                pos=FLUX_LOADER,
                search_distance=1_500.0,
                interaction_distance=Range.Nearby.value,
                interaction_count=1,
                interaction_interval_ms=500,
                account_settle_ms=1_000,
                timeout_ms=30_000,
                pause_on_combat=False,
                log=True,
            ),

            BT.Move(Vec2f(-10421.80, -9864.97), pause_on_combat=False, tolerance=250.0, log=False),
            _approach_flux_golem(
                state,
                timeout_ms=60_000,
                stop_distance=150.0,
            ),

            BT.DropBundle(log=True),
            BT.Wait(3_000),
        ],
    )


def Level2_FluxGolem() -> BehaviorTree:
    flux_state = _new_flux_golem_state()

    flux_iteration = BT.Sequence(
        name="Flux Golem Damage Iteration",
        children=[
            _flux_cycle(flux_state),
            _flux_golem_is_finished(flux_state),
        ],
    )

    clear_or_kill = BT.Selector(
        name="Clear Or Kill Flux Golem",
        children=[
            # Recovery case: explicit death, or stable absence for 1.5 s.
            # Stable absence lets a restart resume after the golem was already killed.
            _flux_golem_is_finished(flux_state),

            # If the golem is positively alive, start/repeat the Flux mechanic.
            BT.Sequence(
                name="Confirm Flux Golem Before Starting Mechanic",
                children=[
                    _flux_golem_is_alive(flux_state),
                    _repeat_until_success(
                        name="Repeat Flux Cycles Until Golem Dead",
                        child=flux_iteration,
                        timeout_ms=300_000,
                    ),
                ],
            ),
        ],
    )

    return map_guarded_point(
        name="Oola Level 2 Flux Golem",
        map_id=OOLA_LEVEL_2,
        child=BT.Sequence(
            name="Flux Golem With HeroAI Combat Disabled",
            children=[
                # Re-assert this on every planner restart of the Flux step.
                BottingTree.DisableCombatTree(),

                clear_or_kill,

                # Once the golem is dead, move onto the Dungeon Key drop.
                BT.Move(L2_GOLEM_KEY_PICKUP, pause_on_combat=False, tolerance=150.0, log=False),

                BT.Wait(1_000),

                # Combat resumes only once the Flux mechanic is finished.
                BottingTree.EnableCombatTree(),
            ],
        ),
        skip_if_in_maps=(OOLA_LEVEL_3,),
    )

def Level2_OpenDungeonLock() -> BehaviorTree:
    return map_guarded_point(
        name="Oola Level 2 Open Dungeon Lock",
        map_id=OOLA_LEVEL_2,
        child=BT.MoveAndInteractWithGadget(
            pos=L2_BOSS_LOCK,
            search_distance=1_000.0,
            interaction_distance=Range.Nearby.value,
            interaction_count=2,
            interaction_interval_ms=1_000,
            account_settle_ms=2_000,
            timeout_ms=30_000,
            pause_on_combat=False,
            multi_account=False,
            include_self=True,
            log=True,
        ),
        skip_if_in_maps=(OOLA_LEVEL_3,),
    )

# =============================================================================
# Framework: settings / inventory / statistics / multibox
# =============================================================================


def PreparePartyAndSupplies() -> BehaviorTree:
    """Prepare a fresh run from Rata Sum.

    Resume cases inside Oola or in Magus Stones are left untouched.
    A fresh Rata start forms the multibox party, refreshes the quest state,
    party, abandon the dungeon quest on every account, then let the quest
    handler take it again cleanly.
    """

    already_inside = BT.Sequence(
        name="Skip Outpost Preparation - Already In Oola",
        children=[
            _inside_oola(),
            BT.Succeeder("OolaPreparationAlreadyDone"),
        ],
    )

    already_magus = BT.Sequence(
        name="Skip Outpost Preparation - Already In Magus Stones",
        children=[
            BT.IsCurrentMap(MAGUS_STONES, log=False),
            BT.IsQuestState(LITTLE_WORKSHOP_OF_HORRORS, state="active", log=True),
            BT.Succeeder("OolaPreparationAlreadyDoneInMagus"),
        ],
    )

    fresh_run = BT.Sequence(
        name="Prepare Party And Supplies From Rata Sum",
        map_id_or_name=RATA_SUM,
        random_travel=True,
        children=[
            run.check_bags_in(RATA_SUM),

            run.create_party(),

            # Refresh the quest state before starting the dungeon route.
            BT.AbandonQuest(
                quest_id=LITTLE_WORKSHOP_OF_HORRORS,
                multi_account=True,
                include_self=True,
                timeout_ms=10_000,
                log=True,
            ),

            run.set_difficulty(),
            run.restock(),

            BT.LogMessage(message="Party formed and Oola settings applied.", module_name=MODULE_NAME),
        ],
    )

    return BT.Selector(
        name="Prepare Oola Party And Supplies",
        children=[
            already_inside,
            already_magus,
            fresh_run,
        ],
    )


def HandleOolaQuest() -> BehaviorTree:
    already_inside = BT.Sequence(
        name="Skip Oola Quest Handler - Already Inside",
        children=[
            _inside_oola(),
            BT.Succeeder("OolaQuestAlreadyHandled"),
        ],
    )

    already_magus = BT.Sequence(
        name="Skip Oola Quest Handler - Already In Magus",
        children=[
            BT.IsCurrentMap(MAGUS_STONES, log=False),
            BT.IsQuestState(LITTLE_WORKSHOP_OF_HORRORS, state="active", log=True),
            BT.Succeeder("OolaQuestAlreadyActiveInMagus"),
        ],
    )

    active = BT.Sequence(
        name="Little Workshop Already Active",
        children=[
            BT.IsCurrentMap(RATA_SUM, log=False),
            BT.IsQuestState(LITTLE_WORKSHOP_OF_HORRORS, state="active", log=True),
            BT.Succeeder("ContinueWithActiveOolaQuest"),
        ],
    )

    completed = BT.Sequence(
        name="Collect And Retake Little Workshop",
        children=[
            BT.IsCurrentMap(RATA_SUM, log=True),
            BT.IsQuestState(LITTLE_WORKSHOP_OF_HORRORS, state="complete", log=True),

            BT.Move(
                OOLA_QUEST_NPC,
                tolerance=150.0,
                pause_on_combat=False,
                flag_heroes_to_waypoint=False,
                ignore_destination_npcs=True,
                avoid_obstacles=False,
                log=True,
            ),
            BehaviorTree(
                    BehaviorTree.ActionNode(
                        name="Pixel Stack Followers",
                        action_fn=lambda: (
                            HeroAICommandAPI().pixel_stack()
                            or BehaviorTree.NodeState.SUCCESS
                        ),
                        aftercast_ms=0,
                    )
                ),
            BT.Wait(15_000),

            BT.MoveAndAutoDialog(
                OOLA_QUEST_NPC,
                buttons=0,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForQuestCleared(LITTLE_WORKSHOP_OF_HORRORS, timeout_ms=15_000),

            BT.MoveAndAutoDialog(
                OOLA_QUEST_NPC,
                buttons=0,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(LITTLE_WORKSHOP_OF_HORRORS, timeout_ms=15_000),
        ],
    )

    missing = BT.Sequence(
        name="Take Little Workshop Of Horrors",
        children=[
            BT.IsCurrentMap(RATA_SUM, log=True),
            BT.IsQuestState(LITTLE_WORKSHOP_OF_HORRORS, state="missing", log=True),

            BT.Move(
                OOLA_QUEST_NPC,
                tolerance=150.0,
                pause_on_combat=False,
                flag_heroes_to_waypoint=False,
                ignore_destination_npcs=True,
                avoid_obstacles=False,
                log=True,
            ),
            BehaviorTree(
                    BehaviorTree.ActionNode(
                        name="Pixel Stack Followers",
                        action_fn=lambda: (
                            HeroAICommandAPI().pixel_stack()
                            or BehaviorTree.NodeState.SUCCESS
                        ),
                        aftercast_ms=0,
                    )
                ),
            BT.Wait(5_000),

            BT.MoveAndAutoDialog(
                OOLA_QUEST_NPC,
                buttons=0,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(LITTLE_WORKSHOP_OF_HORRORS, timeout_ms=15_000),
        ],
    )

    return BT.Selector(
        name="Handle Oola Quest",
        children=[
            already_inside,
            already_magus,
            active,
            completed,
            missing,
        ],
    )


def Level1_Start() -> BehaviorTree:
    return map_guarded_point(
        "Oola Level 1 Start",
        OOLA_LEVEL_1,
        BT.Sequence(
            name="Start Oola Level 1",
            children=[
                run.supplies(True),
                run.statistics.start_run(),
                run.statistics.count_before(),
                BT.AddModelToLootWhitelist(DUNGEON_KEY_MODEL_ID),
                BT.MoveAndAutoDialog(
                    L1_BLESSING,
                    buttons=0,
                    pause_on_combat=False,
                    multi_account=True,
                    log=True,
                ),
            ],
        ),
        skip_if_in_maps=(
            OOLA_LEVEL_2,
            OOLA_LEVEL_3,
        ),
    )


def Level1_EnterLevel2() -> BehaviorTree:
    name = "Oola Level 1 Enter Level 2"

    return BT.Sequence(
        name=name,
        children=[
            map_guarded_point(
                name,
                OOLA_LEVEL_1,
                BT.Sequence(
                    name=f"{name} And Wait For Load",
                    children=[
                        BT.Move(
                            L1_EXIT_TRIGGER,
                            pause_on_combat=False,
                            tolerance=200.0,
                            ignore_destination_obstacles=True,
                            log=False,
                        ),
                        BT.WaitForMapLoad(OOLA_LEVEL_2, timeout_ms=60_000),
                    ],
                ),
                skip_if_in_maps=(
                    OOLA_LEVEL_2,
                    OOLA_LEVEL_3,
                ),
            ),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            run.statistics.start_floor(2),
            BT.Wait(2_000),
        ],
    )


def Level2_Start() -> BehaviorTree:
    return map_guarded_point(
        "Oola Level 2 Start",
        OOLA_LEVEL_2,
        BT.Sequence(
            name="Start Oola Level 2",
            children=[
                BT.AddModelToLootWhitelist(DUNGEON_KEY_MODEL_ID),
                BT.MoveAndAutoDialog(
                    L2_BLESSING,
                    buttons=0,
                    pause_on_combat=False,
                    multi_account=True,
                    log=True,
                ),
            ],
        ),
        skip_if_in_maps=(OOLA_LEVEL_3,),
    )


def Level2_EnterLevel3() -> BehaviorTree:
    name = "Oola Level 2 Enter Level 3"

    return BT.Sequence(
        name=name,
        children=[
            map_guarded_point(
                name,
                OOLA_LEVEL_2,
                BT.Sequence(
                    name=f"{name} And Wait For Load",
                    children=[
                        BT.Move(
                            L2_EXIT_TRIGGER,
                            pause_on_combat=False,
                            tolerance=200.0,
                            ignore_destination_obstacles=True,
                            log=False,
                        ),
                        BT.WaitForMapLoad(OOLA_LEVEL_3, timeout_ms=60_000),
                    ],
                ),
                skip_if_in_maps=(OOLA_LEVEL_3,),
            ),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            run.statistics.start_floor(3),
            BT.Wait(2_000),
        ],
    )


def Level3_Start() -> BehaviorTree:
    return BT.Sequence(
        name="Start Oola Level 3",
        children=[
            BT.IsCurrentMap(OOLA_LEVEL_3, log=True),
            BT.MoveAndAutoDialog(
                L3_BLESSING,
                buttons=0,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
        ],
    )


def Level3_FinalClear() -> BehaviorTree:
    return BT.Sequence(
        name="Oola Level 3 Final Clear",
        children=[
            BT.IsCurrentMap(OOLA_LEVEL_3, log=True),
            BT.WaitForClearEnemiesInArea(
                L3_FINAL_FIGHT_CENTER.x,
                L3_FINAL_FIGHT_CENTER.y,
                radius=Range.Spirit.value,
                allowed_alive_enemies=0,
                interact_interval_ms=750,
                stable_clear_ms=5_000,
                keep_player_near_center=False,
                center_tolerance=750.0,
                log=True,
            ),
        ],
    )


def OpenFinalChest() -> BehaviorTree:
    return BT.Sequence(
        name="Open Oola's Chest",
        children=[
            BT.IsCurrentMap(OOLA_LEVEL_3, log=True),
            BT.Move(OOLA_FINAL_CHEST, pause_on_combat=False, tolerance=Range.Nearby.value, log=False),
            run.statistics.finish_run(),
            run.supplies(False),
            BT.MoveAndInteractWithGadget(
                pos=OOLA_FINAL_CHEST,
                search_distance=1_000.0,
                interaction_distance=Range.Nearby.value,
                interaction_count=2,
                interaction_interval_ms=1_000,
                account_settle_ms=3_000,
                timeout_ms=90_000,
                pause_on_combat=False,
                multi_account=True,
                include_self=True,
                log=True,
            ),
            run.statistics.count_after(),
        ],
    )


def CollectRewardAndReturnToRata() -> BehaviorTree:
    """Return to Rata, switch region with library travel, then regroup."""

    return BT.Sequence(
        name="Return To Rata Sum After Oola",
        children=[
            run.supplies(False),

            BT.Resign(
                wait_for_map_load=True,
                target_map_name="Rata Sum",
                multi_account=True,
            ),
            BT.Wait(2_000),

        ],
    )


def ResolveOolaQuestAfterRun() -> BehaviorTree:
    # -------------------------------------------------------------------------
    # Quest already active -> nothing to do.
    # -------------------------------------------------------------------------
    active = BT.Sequence(
        name="Keep Active Oola Quest",
        children=[
            BT.IsQuestState(LITTLE_WORKSHOP_OF_HORRORS, state="active", log=True),
            BT.Succeeder("OolaQuestReady"),
        ],
    )

    # -------------------------------------------------------------------------
    # COMPLETE -> collect reward only.
    # The quest becomes MISSING after the reward is collected.
    # -------------------------------------------------------------------------
    completed = BT.Sequence(
        name="Collect Oola Reward",
        children=[
            BT.IsQuestState(LITTLE_WORKSHOP_OF_HORRORS, state="complete", log=True),

            BT.Move(
                OOLA_QUEST_NPC,
                tolerance=150.0,
                pause_on_combat=False,
                flag_heroes_to_waypoint=False,
                ignore_destination_npcs=True,
                avoid_obstacles=False,
                log=True,
            ),

            BehaviorTree(
                BehaviorTree.ActionNode(
                    name="Pixel Stack Followers",
                    action_fn=lambda: (
                        HeroAICommandAPI().pixel_stack()
                        or BehaviorTree.NodeState.SUCCESS
                    ),
                    aftercast_ms=0,
                )
            ),

            BT.Wait(5_000),

            # Collect reward on every account.
            # After this interaction the quest becomes "missing".
            BT.MoveAndAutoDialog(
                OOLA_QUEST_NPC,
                buttons=0,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),

            # Give the quest state a moment to update.
            BT.Wait(1_000),
        ],
    )

    # -------------------------------------------------------------------------
    # MISSING -> change Rata Sum region, regroup and retake the quest.
    # -------------------------------------------------------------------------
    missing = BT.Sequence(
        name="Oola Quest Reward Cleared",
        children=[
            BT.IsQuestState(LITTLE_WORKSHOP_OF_HORRORS, state="missing", log=True),
            BT.Succeeder("OolaQuestReadyForNextCycle"),
        ],
    )
    resolve_not_active = BT.Sequence(
        name="Resolve Completed Or Missing Oola Quest",
        children=[
            BT.Selector(
                name="Collect Reward If Complete",
                children=[
                    completed,

                    # If already missing, there is no reward to collect.
                    BT.IsQuestState(LITTLE_WORKSHOP_OF_HORRORS, state="missing", log=False),
                ],
            ),

            missing,
        ],
    )

    return BT.Selector(
        name="Resolve Oola Quest After Run",
        children=[
            active,
            resolve_not_active,
        ],
    )

def _walk_without_fighting(point: PathPoint, name: str) -> BehaviorTree:
    return BT.Sequence(
        name=f"{name} - Combat Disabled",
        children=[
            BottingTree.DisableCombatTree(),
            BT.Move(point, pause_on_combat=False, tolerance=500.0, log=False),
        ],
    )


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    # The party-alive guard is active from the Rata Sum exit through the final
    # chest.  It is checked every tick, so a death in the middle of a movement,
    # clear, Flux cycle or floor transition freezes that exact child without
    # resetting it.  HeroAI/background recovery remains free to resurrect.
    dungeon_run_steps: list[tuple[str, Callable[[], BehaviorTree]]] = [
        ("Travel To Magus Stones", TravelToMagusStones),
        ("Magus Stones Start", MagusStonesStart),
        *_clear_point_steps(
            "Magus Route To Oola",
            MAGUS_STONES,
            MAGUS_ROUTE,
            skip_if_in_maps=(OOLA_LEVEL_1, OOLA_LEVEL_2, OOLA_LEVEL_3),
        ),
        ("Enter Oola's Lab", EnterOolasLab),

        # ---------------------------------------------------------------------
        # Level 1
        # ---------------------------------------------------------------------
        ("Level 1 Start", Level1_Start),
        *_clear_point_steps(
            "Level 1 Main Route",
            OOLA_LEVEL_1,
            L1_ROUTE,
            skip_if_in_maps=(OOLA_LEVEL_2, OOLA_LEVEL_3),
        ),
        ("Level 1 Secure Key Loot", Level1_KeyLoot),
        ("Level 1 Open Dungeon Lock", Level1_OpenLock),
        ("Level 1 Enter Level 2", Level1_EnterLevel2),

        # ---------------------------------------------------------------------
        # Level 2
        # ---------------------------------------------------------------------
        ("Level 2 Start", Level2_Start),
        *_clear_point_steps(
            "Level 2 Main Route",
            OOLA_LEVEL_2,
            L2_ROUTE,
            skip_if_in_maps=(OOLA_LEVEL_3,),
        ),
        *point_steps(
            "Level 2 Pre Flux",
            OOLA_LEVEL_2,
            L2_PRE_FLUX_PATH,
            _walk_without_fighting,
            skip_if_in_maps=(OOLA_LEVEL_3,),
            first_number=16,
        ),
        ("Level 2 Flux Golem", Level2_FluxGolem),
        *_clear_point_steps(
            "Level 2 Route B",
            OOLA_LEVEL_2,
            L2_ROUTE_B,
            skip_if_in_maps=(OOLA_LEVEL_3,),
        ),
        ("Level 2 Open Dungeon Lock", Level2_OpenDungeonLock),
        *_clear_point_steps(
            "Level 2 Exit Route",
            OOLA_LEVEL_2,
            L2_EXIT_ROUTE,
            skip_if_in_maps=(OOLA_LEVEL_3,),
        ),
        ("Level 2 Enter Level 3", Level2_EnterLevel3),

        # ---------------------------------------------------------------------
        # Level 3
        # ---------------------------------------------------------------------
        ("Level 3 Start", Level3_Start),
        *_clear_point_steps(
            "Level 3 Main Route",
            OOLA_LEVEL_3,
            L3_ROUTE,
        ),
        ("Level 3 Final Clear", Level3_FinalClear),
        ("Open Final Chest", OpenFinalChest),
    ]

    return [
        # ---------------------------------------------------------------------
        # Outpost / quest setup - intentionally outside the death gate.
        # ---------------------------------------------------------------------
        ("Initialize Bot", run.initialize),
        ("Prepare Party And Supplies", PreparePartyAndSupplies),
        ("Handle Oola Quest", HandleOolaQuest),

        *dungeon_run_steps,

        # ---------------------------------------------------------------------
        # End of run / next run - the guard ends after the chest.
        # ---------------------------------------------------------------------
        ("Return To Rata Sum", CollectRewardAndReturnToRata),
        ("Resolve Oola Quest", ResolveOolaQuestAfterRun),
        ("Inventory Check And Maintenance", run.check_bags),
    ]


def main() -> None:
    run.main(get_execution_steps)

