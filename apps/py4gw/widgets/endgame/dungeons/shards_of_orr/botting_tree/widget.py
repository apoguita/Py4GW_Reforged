# SHARDS OF ORR BT | SINGLE-FILE ARCHITECTURE
# =============================================================================
# SEARCH / FOLD MAP (use editor search on "# region")
#
#   01-04  Metadata, GW IDs, runtime state, dungeon coordinates
#   05-06  Configuration, consumables, restock settings/UI
#   07-08  Multibox inventory/MerchantRules, drop statistics
#   09-15  Runtime mechanics (restart markers, torch, traps, braziers)
#   16-18  Core setup, preparation, planner step builders
#   19-26  Dungeon levels 1/2/3 (one factory per Planner checkpoint)
#   27     Reward, Lost Souls state, restart
#   28     Planner composition by floor and widget entry point
#
# ARCHITECTURE BOUNDARIES
#   * CoreLib owns shared recovery and HeroAI. Never duplicate core services.
#   * This script owns Shards-specific traps, torches, braziers and Fendi.
#   * Each individual Planner step is a checkpoint for wipe/shrine recovery.
#   * Restart-safe run markers must survive a Core-managed planner reset.
#   * Dungeon key (25410): remote whitelist + explicit post-Brigant loot sweep.
#   * Routes, map IDs, BT names, delays and combat gates are deliberate.
#
# Editing guidelines: do not collapse waypoints, reorder BT children, or reset
# mechanic markers outside the existing fresh-run boundary.
# =============================================================================

from __future__ import annotations

import math
import time
from collections.abc import Callable
from collections.abc import Sequence
from functools import partial
from typing import Any

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import PathPoint
from py4gw.engine.bot_building.botting_tree.steps.route_points import Step
from py4gw.engine.bot_building.botting_tree.steps.route_points import clear_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import is_core_shrine_resume
from py4gw.engine.bot_building.botting_tree.steps.route_points import is_holding_bundle
from py4gw.engine.bot_building.botting_tree.steps.route_points import map_guarded_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import point_steps
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.steps.behaviour_trees.shared import BTShared
from py4gw.engine.bot_building.steps.behaviour_trees.shared import acquire_hero_ai_lease
from py4gw.engine.bot_building.steps.behaviour_trees.shared import release_hero_ai_lease
from py4gw.engine.bot_building.team.accounts import return_all_accounts
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Map import Map
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Party import Party
from py4gw.engine.game.Pathing import AutoPathing
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.endgame.dungeons._shared.bundle import CombatBundle
from py4gw.widgets.endgame.dungeons._shared.multibox_run import MultiboxDungeonRun
from py4gw.widgets.endgame.dungeons._shared.run_options import RunOptions
from py4gw.widgets.endgame.dungeons._shared.run_options import Toggle
from py4gw.widgets.endgame.dungeons._shared.run_statistics import TrackedDrop

# region 01 | Module metadata

MODULE_NAME = "Shards of Orr BT"

INI_PATH = "Widgets/Automation/Bots/Missions/Dungeons/Shards of Orr BT"
INI_FILENAME = "Shards_of_Orr_BT.ini"


# endregion


# region 02 | Guild Wars IDs, model IDs, and system constants

# Maps
VLOXS_FALL = 624
ARBOR_BAY = 485
SOO_LEVEL_1 = 581
SOO_LEVEL_2 = 582
SOO_LEVEL_3 = 583

# Shards-only environmental trap handling. These GadgetIDs were confirmed by
# a full three-level probe run. Keep this local to Shards: 0x8000 is an
# activation bit used by other gadgets too, so it must never be treated as a
# global CoreLib trap rule.
SHARDS_TRAP_ACTIVE_BIT = 0x8000
SHARDS_TRAP_GADGET_IDS_BY_MAP: dict[int, frozenset[int]] = {
    SOO_LEVEL_1: frozenset(range(8164, 8174)),
    SOO_LEVEL_2: frozenset(range(8164, 8167)),
    SOO_LEVEL_3: frozenset((8015, 8035, *range(8142, 8149))),
}
# Level 2 corridors do not offer a reliable lateral bypass: when an active
# trap intersects the planned route, wait for its OFF cycle instead of steering
# around it.  GID 8143 has the same restriction on level 3.
SHARDS_TRAP_FORCE_PAUSE_MAPS: frozenset[int] = frozenset((SOO_LEVEL_2,))
SHARDS_TRAP_FORCE_PAUSE_IDS: frozenset[int] = frozenset((8143,))
SHARDS_TRAP_LOOKAHEAD = 1100.0
SHARDS_TRAP_ROUTE_HALF_WIDTH = 430.0
SHARDS_TRAP_HAZARD_RADIUS = 430.0
SHARDS_TRAP_STEERING_DISTANCE = 500.0
SHARDS_TRAP_AVOIDANCE_UPDATE_MS = 150.0

# Quest / dialogs
LOST_SOULS_QUEST_ID = 0x324
DWARVEN_BLESSING_DIALOG = 0x84
SHANDRA_TAKE_DIALOG = 0x832401
SHANDRA_REWARD_DIALOG = 0x832407
ARBOR_BLESSING_DIALOG = 0x84
DUNGEON_KEY_MODEL_ID = 25410


# endregion


# region 03 | Persistent and run-local state


# Run-local one-shot mechanic state. These flags survive the BottingTree
# Reset()/Start() performed by a shrine restart, but are cleared on a genuinely
# fresh dungeon pass. They make already-completed chest/door/brazier actions
# restart-safe when the Core intentionally resumes from an earlier route anchor.
_restart_safe_completed_mechanics: set[str] = set()
_restart_safe_opened_torch_chests: set[str] = set()
_LEVEL3_BOSS_ROUTE_UNLOCKED_KEY = "level3_boss_route_unlocked"


# endregion


# region 04 | Dungeon navigation points and paths

# Coordinates
VLOXS_EXIT = Vec2f(15505.38, 12460.59)
ARBOR_BLESSING_NPC = Vec2f(16327.00, 11607.00)
SHANDRA_APPROACH = Vec2f(12056.00, -17882.00)

ARBOR_TO_SHANDRA_PATH = [
    Vec2f(13455.43, 10678.0),
    Vec2f(9850.0, 5025.0),
    Vec2f(11207.11, 1872.32),
    Vec2f(10452.02, 178.5),
    Vec2f(10782.86, -3321.0),
    Vec2f(8360.94, -6550.0),
    Vec2f(10382.85, -12342.0),
    Vec2f(10080.3, -13995.0),
    Vec2f(10667.0, -16116.0),
    Vec2f(10747.49, -17546.0),
    Vec2f(11156.0, -17802.0),
]

LEVEL1_EXIT_TO_ARBOR = Vec2f(-15650.0, 8900.0)

SOO_ENTRANCE_PATH = [
    Vec2f(11177.0, -17683.0),
    Vec2f(10218.0, -18864.0),
    Vec2f(9519.0, -19968.0),
    Vec2f(9240.07, -20260.95),
]

L1_PATH = [
    Vec2f(-10370.96, 9024.42),
    Vec2f(-5698.70, 9494.41),
    Vec2f(3720.16, 15370.78),
    Vec2f(6740.06, 11039.32),
    Vec2f(15757, 16952),
    Vec2f(16026.25, 16957.26),
    Vec2f(14255.37, 6189.6),
]

L1_PATH_AFTER_DOOR = [
    Vec2f(17442.4, 2577.83),
    Vec2f(20181.6, 1203.7),
    Vec2f(20400.5, 1300.0),
]

# Level 2 routes / torch mechanics
TORCH_MODEL_IDS = (22341, 22342)
TORCH_BUFF_ID = 2545
SHARDS_MOVEMENT_LOGS = False
# Martial leaders keep carrying the torch until enemies are genuinely close.
# This only controls the automatic torch DROP trigger; Vanquish clear radii
# remain unchanged.
TORCH_COMBAT_TRIGGER_RADIUS = Range.Spirit.value

L2_BLESSING_NPC = Vec2f(-14076.0, -19457.0)


L2_TORCH_CHEST = Vec2f(-14709.0, -16548.0)
L2_FIRST_TORCH_DROP_POINT_PATH = [Vec2f(-11002.0, -17001.0)]
L2_RETURN_TO_FIRST_TORCH_PATH = [
    Vec2f(-9259.0, -17322.0),
    Vec2f(-9550, -17258),
    Vec2f(-10243, -17780),
]
L2_BRAZIER_PART1 = [
    (-11303.0, -14596.0),
    (-11019.0, -11550.0),
    (-9028.0, -9021.0),
    (-6805.0, -11511.0),
    (-8984.0, -13842.0),
]
L2_TO_ROOM2_DROP = (Vec2f(-10514.69, -9542.61), Vec2f(-11061.1, -7578.5))
L2_RETURN_TO_ROOM2_TORCH_PATH = [Vec2f(-10958.2, -4529.5), Vec2f(-11690.64, -3802.55)]
L2_ROOM2_PATH = [Vec2f(-8066.1, -4222.4), Vec2f(-7058.8, -4191.0)]

L2_BRAZIER_PART2 = [
    (-3717.0, -4254.0),
    (-8251.0, -3240.0),
    (-8278.0, -1670.0),
]
L2_PATH_TO_LOCK = [
    Vec2f(-7063, -2017),
    Vec2f(-16335.1, -9004.5),
    (-18700.0, -9171.0),
]
L2_DUNGEON_LOCK = Vec2f(-18725.0, -9171.0)
L2_EXIT_PATH = [
    Vec2f(-18610.0, -8636.0),
    Vec2f(-19254, -8256),
]

# Level 3 routes
L3_ENTRY_BLESSING = Vec2f(17544.0, 18810.0)
L3_MAIN_PATH = [
    Vec2f(16325.98, 15981.14),
    Vec2f(14511, 19206),
    Vec2f(8539, 17072),
    Vec2f(3547, 8795),
    Vec2f(4813.8, 10340.7),
    Vec2f(2523, 8101),
    Vec2f(1923, 6151),
    Vec2f(198, 8176),
    Vec2f(-4228, 6901),
]


L3_BRIGANT_ROOM = [
    Vec2f(-4528, 6301),
    Vec2f(-8203, 2775),
    Vec2f(-11428, 3600),
    Vec2f(-7903, 6601),
]

L3_PATH_TO_TORCH = [
    Vec2f(-4723.0, 6703.0),
    Vec2f(-1280.0, 7880.0),
    Vec2f(3089.73, 8511.0),
    Vec2f(4963.0, 9974.0),
    Vec2f(9918.64, 19108.0),
    Vec2f(14709.0, 19526.0),
    Vec2f(16111.0, 17556.0),
]
L3_TORCH_CHEST = Vec2f(16111.0, 17556.0)
L3_BRAZIERS = [
    (15692.0, 17111.0),
    (12969.0, 19842.0),
    (8236.0, 16950.0),
    (5549.0, 9920.0),
    (-536.0, 6109.0),
    (-3814.0, 5599.0),
    (-4959.0, 7558.0),
    (-7532.0, 4536.0),
    (-10984.0, 486.0),
    (-12621.0, 2948.0),
]
L3_FENDI_PATH = [
    Vec2f(-8696, 6323),
    Vec2f(-9988, 7652),
    Vec2f(-12712.36, 13502.19),
    Vec2f(-13868,14402),
]
FENDI_CHEST_POSITION = (-15800.98, 16901.23)
FENDI_CHEST_GADGET_ID = 8934

# Stable position used to stage the leader before the final chest interaction.
FENDI_CHEST_SAFE_POSITION = Vec2f(-15766.63, 17397.07)

SETTINGS = Settings(f"{INI_PATH}/{INI_FILENAME}", "global")
OPTIONS = RunOptions(
    SETTINGS,
    extra_toggles=(
        Toggle(
            "RunLowcost",
            "Run Lowcost",
            help="Use consets and personal PCons on Level 3 only. Everything else is unchanged.",
            on=False,
        ),
    ),
)

run = MultiboxDungeonRun(
    name=MODULE_NAME,
    settings=SETTINGS,
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/BDS.png",
    dungeon_maps=(SOO_LEVEL_1, SOO_LEVEL_2, SOO_LEVEL_3),
    drops=(
        TrackedDrop("BDS", 1987, 2007, label="Bone Dragon Staff"),
        TrackedDrop("GB", 2474, label="Glacial Blades"),
    ),
    options=OPTIONS,
    go_to_merchant=lambda key: return_all_accounts(
        VLOXS_FALL, "Vlox's Falls", (ARBOR_BAY, SOO_LEVEL_1, SOO_LEVEL_2, SOO_LEVEL_3), key
    ),
    upkeep={
        "resurrection_scroll": False,
        "enable_party_member_recovery": True,
        "party_member_recovery_distance": 500.0,
    },
    conset_and_pcons_allowed=lambda: not OPTIONS.on("RunLowcost") or Map.GetMapID() == SOO_LEVEL_3,
)


# Shrine wipe recovery is provided by py4gw.


# endregion


# region 09 | Shrine recovery and restart-safe mechanics

torch = CombatBundle(
    MODULE_NAME,
    "Torch",
    TORCH_MODEL_IDS,
    combat_radius=TORCH_COMBAT_TRIGGER_RADIUS,
    return_to_drop=lambda point: ShardsTrapMove(point, tolerance=2000.0, pause_on_combat=False, log=False),
    shrine_skip_ms=30_000,
)


def _reset_restart_safe_run_state_node() -> BehaviorTree:
    """Clear one-shot mechanic state only for a genuinely fresh dungeon pass."""
    def _reset(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        if is_core_shrine_resume(node):
            return BehaviorTree.NodeState.SUCCESS

        _restart_safe_completed_mechanics.clear()
        _restart_safe_opened_torch_chests.clear()
        torch.restarted_at_shrine = False
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name="Reset Restart-Safe Run State",
            action_fn=_reset,
            aftercast_ms=0,
        )
    )


def _mark_restart_safe_mechanic_node(key: str) -> BehaviorTree:
    def _mark(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        _restart_safe_completed_mechanics.add(str(key))
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name=f"Mark Restart-Safe Mechanic Complete ({key})",
            action_fn=_mark,
            aftercast_ms=0,
        )
    )


def _skip_if_level3_boss_route_unlocked(
    step_name: str,
    factory: Callable[[], BehaviorTree],
) -> tuple[str, Callable[[], BehaviorTree]]:
    """Skip obsolete pre-boss Level 3 steps after a shrine restart.

    Level 3 passes the same shrine during the torch phase and again on the boss
    route. Once Brigant and its loot are complete, an old nearby shrine anchor
    may still be selected by the generic Core resolver. Those earlier steps are
    no longer valid for this run, so they complete immediately until the planner
    reaches the Brigant door / Fendi route again.
    """

    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        if (
            is_core_shrine_resume(node)
            and _LEVEL3_BOSS_ROUTE_UNLOCKED_KEY in _restart_safe_completed_mechanics
        ):
            return BT.Succeeder(f"{step_name} Skipped - Level 3 Boss Route Already Unlocked")
        return factory()

    def _factory() -> BehaviorTree:
        return BT.Subtree(
            name=f"Restart Safe Level 3 Phase ({step_name})",
            subtree_fn=_build,
        )

    return step_name, _factory


def _mark_torch_chest_opened_node(key: str) -> BehaviorTree:
    def _mark(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        _restart_safe_opened_torch_chests.add(str(key))
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name=f"Mark Torch Chest Opened ({key})",
            action_fn=_mark,
            aftercast_ms=0,
        )
    )


def RestartSafeGadgetInteraction(
    key: str,
    pos: Vec2f,
    *,
    pause_on_combat: bool = False,
    log: bool = True,
) -> BehaviorTree:
    """Replay a one-shot gadget interaction safely after shrine recovery."""
    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        if is_core_shrine_resume(node) and key in _restart_safe_completed_mechanics:
            return BT.Succeeder(f"{key} Already Completed Before Shrine Wipe")

        return BT.Sequence(
            name=f"Ensure {key}",
            children=[
                BT.MoveAndInteractWithGadget(
                    pos,
                    pause_on_combat=pause_on_combat,
                    log=log,
                ),
                _mark_restart_safe_mechanic_node(key),
            ],
        )

    return BT.Subtree(name=f"Restart Safe Gadget ({key})", subtree_fn=_build)


def RestartSafeBrazierSequence(
    key: str,
    name: str,
    points: list[tuple[float, float]],
) -> BehaviorTree:
    """Skip a brazier route already completed before the shrine wipe."""
    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        if is_core_shrine_resume(node) and key in _restart_safe_completed_mechanics:
            return BT.Succeeder(f"{name} Already Completed Before Shrine Wipe")

        return BT.Sequence(
            name=f"{name} - Restart Safe",
            children=[
                BrazierSequence(name, points),
                _mark_restart_safe_mechanic_node(key),
            ],
        )

    return BT.Subtree(name=f"Restart Safe {name}", subtree_fn=_build)


def EnsureTorchFromChest(
    key: str,
    chest_pos: Vec2f,
) -> BehaviorTree:
    """Open a torch chest once and make a replay safe after shrine recovery.

    If the chest was already consumed before the wipe and the torch is no longer
    nearby, the resumed route is allowed to continue toward the death location.
    The torch-aware route points keep trying to recover the dropped torch.
    """
    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        if is_holding_bundle():
            _restart_safe_opened_torch_chests.add(key)
            return BT.Succeeder(f"{key} Torch Already Held")

        ground_torch = torch.find_on_ground()
        if ground_torch and ground_torch > 0:
            _restart_safe_opened_torch_chests.add(key)
            return torch.pick_up()

        if (
            is_core_shrine_resume(node)
            and key in _restart_safe_opened_torch_chests
        ):
            torch.restarted_at_shrine = True
            return BT.Succeeder(f"{key} Already Opened - Retrace To Dropped Torch")

        return BT.Sequence(
            name=f"Open {key} And Recover Torch",
            children=[
                BT.MoveAndInteractWithGadget(
                    chest_pos,
                    pause_on_combat=False,
                    log=False,
                ),
                _mark_torch_chest_opened_node(key),
                torch.pick_up(),
            ],
        )

    return BT.Subtree(name=f"Ensure Torch Source ({key})", subtree_fn=_build)


# endregion

# region 11 | Shards-only trap detection and path geometry


def _shards_trap_destination_xy(destination) -> tuple[float, float] | None:
    """Resolve a single destination from a point or path accepted by BT.Move."""
    try:
        if hasattr(destination, "x") and hasattr(destination, "y"):
            return float(destination.x), float(destination.y)
        if isinstance(destination, Sequence) and not isinstance(destination, (str, bytes)):
            values = list(destination)
            if not values:
                return None
            if len(values) >= 2 and isinstance(values[0], (int, float)) and isinstance(values[1], (int, float)):
                return float(values[0]), float(values[1])
            return _shards_trap_destination_xy(values[-1])
    except Exception:
        return None
    return None


def _shards_known_traps(*, active_only: bool = False) -> list[dict]:
    """Return confirmed Shards traps on the current map."""
    try:
        if not Map.IsMapReady() or Map.IsMapLoading():
            return []
        map_id = int(Map.GetMapID() or 0)
        allowed_ids = SHARDS_TRAP_GADGET_IDS_BY_MAP.get(map_id)
        if not allowed_ids:
            return []

        result: list[dict] = []
        for raw_agent_id in AgentArray.GetGadgetArray() or []:
            agent_id = int(raw_agent_id or 0)
            if agent_id <= 0:
                continue
            try:
                gadget = Agent.GetGadgetAgentByID(agent_id)
                gadget_id = int(getattr(gadget, "gadget_id", 0) or 0) if gadget is not None else 0
                if gadget_id not in allowed_ids:
                    continue
                agent = Agent.GetAgentByID(agent_id)
                if agent is None:
                    continue
                properties = int(getattr(agent, "name_properties", 0) or 0)
                active = bool(properties & SHARDS_TRAP_ACTIVE_BIT)
                if active_only and not active:
                    continue
                tx, ty = Agent.GetXY(agent_id)
                result.append({
                    "map_id": map_id,
                    "agent_id": agent_id,
                    "gadget_id": gadget_id,
                    "active": active,
                    "properties": properties,
                    "x": float(tx),
                    "y": float(ty),
                })
            except Exception as exc:
                _shards_flame_warning("scan-agent", f"[TrapAvoid] Gadget scan failed: {exc}")
                continue
        return result
    except Exception as exc:
        _shards_flame_warning("scan", f"[TrapAvoid] Trap scan failed: {exc}")
        return []


def _shards_trap_requires_forced_pause(trap: dict | None) -> bool:
    """Return True when this Shards trap must be waited out instead of bypassed."""
    if not trap:
        return False
    try:
        map_id = int(trap.get("map_id", 0) or 0)
        gadget_id = int(trap.get("gadget_id", 0) or 0)
    except Exception:
        return False
    return (
        map_id in SHARDS_TRAP_FORCE_PAUSE_MAPS
        or gadget_id in SHARDS_TRAP_FORCE_PAUSE_IDS
    )


def _shards_route_blocker(
    destination_xy: tuple[float, float] | None,
    *,
    active_only: bool = True,
) -> dict | None:
    """Return the nearest confirmed Shards trap intersecting the forward route."""
    if destination_xy is None:
        return None
    try:
        player_id = int(Player.GetAgentID() or 0)
        if player_id <= 0 or Agent.IsDead(player_id):
            return None
        px, py = Agent.GetXY(player_id)
        px, py = float(px), float(py)
        dx = float(destination_xy[0]) - px
        dy = float(destination_xy[1]) - py
        segment_len_sq = dx * dx + dy * dy
        if segment_len_sq <= 1.0:
            return None
        segment_len = segment_len_sq ** 0.5

        best: dict | None = None
        for trap in _shards_known_traps(active_only=active_only):
            tx, ty = float(trap["x"]), float(trap["y"])
            rel_x = tx - px
            rel_y = ty - py
            projection = (rel_x * dx + rel_y * dy) / segment_len_sq
            if projection < 0.0 or projection > 1.0:
                continue
            along = projection * segment_len
            if along > SHARDS_TRAP_LOOKAHEAD:
                continue
            closest_x = px + projection * dx
            closest_y = py + projection * dy
            route_offset = ((tx - closest_x) ** 2 + (ty - closest_y) ** 2) ** 0.5
            if route_offset > SHARDS_TRAP_ROUTE_HALF_WIDTH:
                continue
            player_distance = ((tx - px) ** 2 + (ty - py) ** 2) ** 0.5
            candidate = dict(trap)
            candidate.update({
                "distance": player_distance,
                "along": along,
                "route_offset": route_offset,
            })
            if best is None or float(candidate["along"]) < float(best["along"]):
                best = candidate
        return best
    except Exception:
        return None


def _shards_trap_still_blocks(
    trap_xy: tuple[float, float],
    destination_xy: tuple[float, float] | None,
) -> bool:
    """Keep a bypass committed until the trap is no longer inside the forward corridor."""
    if destination_xy is None:
        return False
    try:
        px, py = Player.GetXY()
        px, py = float(px), float(py)
        dx = float(destination_xy[0]) - px
        dy = float(destination_xy[1]) - py
        length_sq = dx * dx + dy * dy
        if length_sq <= 1.0:
            return False
        rel_x = float(trap_xy[0]) - px
        rel_y = float(trap_xy[1]) - py
        projection = (rel_x * dx + rel_y * dy) / length_sq
        if projection <= 0.0:
            return False
        projection = min(1.0, projection)
        cx = px + projection * dx
        cy = py + projection * dy
        offset = ((float(trap_xy[0]) - cx) ** 2 + (float(trap_xy[1]) - cy) ** 2) ** 0.5
        return offset < SHARDS_TRAP_HAZARD_RADIUS
    except Exception:
        return False


def _shards_point_to_segment_distance(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> tuple[float, float, tuple[float, float]]:
    """Return (distance, projection 0..1, closest point) from *point* to segment."""
    px, py = float(point[0]), float(point[1])
    ax, ay = float(start[0]), float(start[1])
    bx, by = float(end[0]), float(end[1])
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    if length_sq <= 1e-6:
        return math.hypot(px - ax, py - ay), 0.0, (ax, ay)
    projection = ((px - ax) * dx + (py - ay) * dy) / length_sq
    projection = max(0.0, min(1.0, projection))
    cx = ax + projection * dx
    cy = ay + projection * dy
    return math.hypot(px - cx, py - cy), projection, (cx, cy)


def _shards_segment_clears_trap(
    start: tuple[float, float],
    end: tuple[float, float],
    trap_xy: tuple[float, float],
    *,
    radius: float = SHARDS_TRAP_HAZARD_RADIUS,
) -> bool:
    """True when the whole segment stays outside the trap hazard circle."""
    distance, _, _ = _shards_point_to_segment_distance(trap_xy, start, end)
    return distance >= float(radius)


def _shards_trap_centered_bypass_target(
    current_pos: tuple[float, float],
    route_target: tuple[float, float],
    trap: dict,
    *,
    preferred_side: int = 0,
) -> tuple[tuple[float, float], int, float] | None:
    """Choose a navmesh-safe waypoint on a 500u ring around the trap.

    The trap centre, not the player, is the reference.  Candidates are sampled
    on the left/right half of a 500u circle around the trap.  A candidate is
    accepted only if the segment from the player to that point does not cross
    the hazard circle.  Candidates whose onward segment to the real route target
    is already clear are strongly preferred.
    """
    cx, cy = float(current_pos[0]), float(current_pos[1])
    dx = float(route_target[0]) - cx
    dy = float(route_target[1]) - cy
    length = math.hypot(dx, dy)
    if length <= 1.0:
        return None
    ux, uy = dx / length, dy / length
    tx, ty = float(trap["x"]), float(trap["y"])
    ring = float(SHARDS_TRAP_STEERING_DISTANCE)
    hazard = float(SHARDS_TRAP_HAZARD_RADIUS)

    # If already inside the hazard circle, first move directly away from its
    # centre to the 500u safety ring.
    from_trap_x = cx - tx
    from_trap_y = cy - ty
    from_trap_len = math.hypot(from_trap_x, from_trap_y)
    if from_trap_len < hazard:
        if from_trap_len <= 1.0:
            from_trap_x, from_trap_y = -uy, ux
            from_trap_len = 1.0
        candidate = (
            tx + (from_trap_x / from_trap_len) * ring,
            ty + (from_trap_y / from_trap_len) * ring,
        )
        if _shards_trap_segment_walkable(current_pos, candidate):
            side_cross = ux * (candidate[1] - ty) - uy * (candidate[0] - tx)
            side = 1 if side_cross >= 0.0 else -1
            return candidate, side, ring
        return None

    # Sample points on a ring centred on the trap.  90 degrees is the natural
    # lateral bypass.  Larger angles provide a safe tangent-like entry when the
    # player is already fairly close to the trap.
    angle_degrees = (90.0, 110.0, 130.0, 150.0, 70.0, 50.0)
    side_order = [preferred_side] if preferred_side in (-1, 1) else [1, -1]
    if preferred_side in (-1, 1):
        side_order.append(-preferred_side)

    best: tuple[tuple[float, float], int, float, float] | None = None
    for side in side_order:
        for angle_deg in angle_degrees:
            angle = math.radians(angle_deg * side)
            cos_a = math.cos(angle)
            sin_a = math.sin(angle)
            rx = ux * cos_a - uy * sin_a
            ry = ux * sin_a + uy * cos_a
            candidate = (tx + rx * ring, ty + ry * ring)

            if not _shards_trap_segment_walkable(current_pos, candidate):
                continue
            approach_clearance, _, _ = _shards_point_to_segment_distance(
                (tx, ty), current_pos, candidate
            )
            if approach_clearance < hazard:
                continue

            onward_clear = _shards_segment_clears_trap(
                candidate, route_target, (tx, ty), radius=hazard
            )
            # Progress along the original route.  Prefer a one-step bypass that
            # also gives a clear segment back to the original waypoint.
            progress = (candidate[0] - cx) * ux + (candidate[1] - cy) * uy
            travel = math.hypot(candidate[0] - cx, candidate[1] - cy)
            score = (100000.0 if onward_clear else 0.0) + progress * 10.0 - travel
            if preferred_side in (-1, 1) and side == preferred_side:
                score += 250.0
            if best is None or score > best[3]:
                best = (candidate, side, approach_clearance, score)

    if best is None:
        return None
    return best[0], best[1], best[2]


def _shards_trap_segment_walkable(start: tuple[float, float], end: tuple[float, float]) -> bool:
    """Use the existing Core navmesh to reject detours through static geometry."""
    try:
        navmesh = AutoPathing().get_navmesh()
        if navmesh is None:
            return True
        return bool(
            navmesh.contains(float(end[0]), float(end[1]), margin=40.0)
            and navmesh.has_line_of_sight(
                (float(start[0]), float(start[1])),
                (float(end[0]), float(end[1])),
                margin=40.0,
                step_dist=50.0,
            )
        )
    except Exception:
        return False


# endregion

# region 12 | Trap-aware movement and combat BT decorators


class _ShardsTrapAvoidNode(BehaviorTree.Node):
    """Locally bypass confirmed active Shards traps without pausing the BottingTree."""

    def __init__(self, child: BehaviorTree | BehaviorTree.Node, destination, *, name: str) -> None:
        super().__init__(name=name, node_type="ShardsTrapAvoid", node_category="decorator")
        self.child = self._coerce_node(child)
        self.destination_xy = _shards_trap_destination_xy(destination)
        self._committed: dict | None = None
        self._side = 0
        self._last_target: tuple[float, float] | None = None
        self._last_eval_ms = 0.0
        self._last_command_ms = 0.0
        self._waiting_without_detour = False
        self._inactive_since_ms = 0.0

    def get_children(self) -> list[BehaviorTree.Node]:
        return [self.child]

    def reset(self) -> None:
        super().reset()
        self.child.reset()
        self._committed = None
        self._side = 0
        self._last_target = None
        self._last_eval_ms = 0.0
        self._last_command_ms = 0.0
        self._waiting_without_detour = False
        self._inactive_since_ms = 0.0

    @staticmethod
    def _stop_local_player() -> None:
        try:
            px, py = Player.GetXY()
            Player.Move(float(px), float(py))
        except Exception as exc:
            _shards_flame_warning("local-stop", f"[TrapAvoid] Could not stop local movement: {exc}")

    def _route_target(self) -> tuple[float, float] | None:
        """Prefer the wrapped Move's live waypoint when it is available."""
        try:
            blackboard = self.blackboard if isinstance(self.blackboard, dict) else {}
            waypoint = blackboard.get("move_current_waypoint")
            if isinstance(waypoint, Sequence) and len(waypoint) >= 2:
                return float(waypoint[0]), float(waypoint[1])
        except Exception:
            pass
        return self.destination_xy

    def _clear_committed(self) -> None:
        self._committed = None
        self._side = 0
        self._last_target = None
        self._last_eval_ms = 0.0
        self._last_command_ms = 0.0
        self._waiting_without_detour = False
        self._inactive_since_ms = 0.0

    def _tick_impl(self) -> BehaviorTree.NodeState:
        # Combat movement owns itself. Do not inject trap steering while the
        # party is fighting, otherwise this decorator can fight HeroAI/Vanquish.
        try:
            if Routines.Checks.Agents.InDanger():
                # A forced-wait trap must win over the combat short-circuit.
                # Preserve the latch while ON, even if a combat target moves.
                if self._committed is not None and _shards_trap_requires_forced_pause(self._committed):
                    aid = int(self._committed["agent_id"])
                    agent = Agent.GetAgentByID(aid)
                    if agent is not None and (int(getattr(agent, "name_properties", 0) or 0) & SHARDS_TRAP_ACTIVE_BIT):
                        self._stop_local_player()
                        return BehaviorTree.NodeState.RUNNING
                forced_blocker = _shards_route_blocker(self._route_target(), active_only=True)
                if forced_blocker is None or not _shards_trap_requires_forced_pause(forced_blocker):
                    if self._committed is not None:
                        self._clear_committed()
                        self.child.reset()
                    self.child.blackboard = self.blackboard
                    return self.child.tick()
        except Exception:
            pass

        route_target = self._route_target()
        if route_target is None:
            self.child.blackboard = self.blackboard
            return self.child.tick()

        # Start a bypass only when a CONFIRMED Shards trap is currently active.
        if self._committed is None:
            blocker = _shards_route_blocker(route_target, active_only=True)
            if blocker is None:
                self.child.blackboard = self.blackboard
                return self.child.tick()

            self._committed = blocker
            self._side = 0
            self._last_target = None
            self._last_eval_ms = 0.0
            self._last_command_ms = 0.0
            self._waiting_without_detour = False
            self._inactive_since_ms = 0.0

            # Stop the wrapped movement once. From here until the trap is passed,
            # only this decorator issues local movement commands.
            self.child.reset()
            if _shards_trap_requires_forced_pause(blocker):
                action_text = "Forced-pause trap; waiting for OFF."
            else:
                action_text = "Starting trap-centred bypass."
            PySystem.Console.Log(
                MODULE_NAME,
                f"[TrapAvoid] Active trap GID={blocker['gadget_id']} AID={blocker['agent_id']} "
                f"intersects the planned path ({blocker['distance']:.0f}u away, offset={blocker['route_offset']:.0f}u). {action_text}",
                PySystem.Console.MessageType.Warning,
            )

        committed = self._committed
        if committed is None:
            self.child.blackboard = self.blackboard
            return self.child.tick()

        # If the hazardous cycle switches OFF, release immediately.  The whole
        # point of the bypass is to avoid losing time waiting when a safe route
        # is available, not to force completion of a detour that is no longer
        # needed.
        active_now = False
        try:
            agent = Agent.GetAgentByID(int(committed["agent_id"]))
            properties = int(getattr(agent, "name_properties", 0) or 0) if agent is not None else 0
            active_now = bool(properties & SHARDS_TRAP_ACTIVE_BIT)
        except Exception:
            active_now = False

        if not active_now:
            gid = int(committed["gadget_id"])
            PySystem.Console.Log(
                MODULE_NAME,
                f"[TrapAvoid] Trap GID={gid} is OFF; resuming the original route immediately.",
                PySystem.Console.MessageType.Info,
            )
            self._clear_committed()
            self.child.blackboard = self.blackboard
            return self.child.tick()

        # Forced-wait hazards never use the geometric bypass-complete exit.
        # A moving enemy or target can change the trajectory without turning OFF.
        if _shards_trap_requires_forced_pause(committed):
            gid = int(committed.get("gadget_id", 0) or 0)
            if not self._waiting_without_detour:
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[TrapAvoid] GID={gid} is configured for forced pause on this map; waiting for OFF.",
                    PySystem.Console.MessageType.Warning,
                )
            self._waiting_without_detour = True
            self._inactive_since_ms = 0.0
            self._stop_local_player()
            return BehaviorTree.NodeState.RUNNING

        if not _shards_trap_still_blocks(
            (float(committed["x"]), float(committed["y"])),
            route_target,
        ):
            gid = int(committed["gadget_id"])
            PySystem.Console.Log(
                MODULE_NAME,
                f"[TrapAvoid] 500u bypass complete for GID={gid}; resuming the original route.",
                PySystem.Console.MessageType.Success,
            )
            self._clear_committed()
            self.child.blackboard = self.blackboard
            return self.child.tick()

        now_ms = time.monotonic() * 1000.0
        if now_ms - self._last_eval_ms < SHARDS_TRAP_AVOIDANCE_UPDATE_MS:
            return BehaviorTree.NodeState.RUNNING
        self._last_eval_ms = now_ms

        try:
            current = Player.GetXY()
            current_pos = (float(current[0]), float(current[1]))
        except Exception:
            return BehaviorTree.NodeState.RUNNING

        gid = int(committed.get("gadget_id", 0) or 0)
        bypass = _shards_trap_centered_bypass_target(
            current_pos,
            route_target,
            committed,
            preferred_side=self._side,
        )

        if bypass is not None:
            target, side, clearance = bypass
            changed = self._last_target is None or (
                (target[0] - self._last_target[0]) ** 2
                + (target[1] - self._last_target[1]) ** 2
            ) >= 40.0 ** 2
            command_due = now_ms - self._last_command_ms >= SHARDS_TRAP_AVOIDANCE_UPDATE_MS
            if changed or command_due:
                Player.Move(target[0], target[1])
                self._last_target = target
                self._last_command_ms = now_ms

            if self._waiting_without_detour:
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[TrapAvoid] Walkable trap-centred detour recovered for GID={committed['gadget_id']}.",
                    PySystem.Console.MessageType.Info,
                )
            if self._side != int(side) or self._waiting_without_detour:
                side_name = "left" if int(side) > 0 else "right"
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[TrapAvoid] Path intersects GID={committed['gadget_id']} "
                    f"(offset={float(committed.get('route_offset', 0.0)):.0f}u); "
                    f"bypassing {side_name} at 500u around trap centre via "
                    f"({target[0]:.0f}, {target[1]:.0f}), approach clearance={clearance:.0f}u.",
                    PySystem.Console.MessageType.Info,
                )
            self._side = int(side)
            self._waiting_without_detour = False
            self._inactive_since_ms = 0.0
            return BehaviorTree.NodeState.RUNNING

        # Narrow corridor / no navmesh-safe lateral point. Only here do we wait.
        if not self._waiting_without_detour:
            PySystem.Console.Log(
                MODULE_NAME,
                f"[TrapAvoid] No safe 500u bypass around GID={committed['gadget_id']}; waiting for OFF.",
                PySystem.Console.MessageType.Warning,
            )
        self._waiting_without_detour = True
        self._inactive_since_ms = 0.0
        self._stop_local_player()
        return BehaviorTree.NodeState.RUNNING


def ShardsTrapGuard(destination, child: BehaviorTree | BehaviorTree.Node, *, name: str = "Shards Trap Guard") -> BehaviorTree:
    return BehaviorTree(_ShardsTrapAvoidNode(child, destination, name=name))


def ShardsTrapMove(pos, **kwargs) -> BehaviorTree:
    """Shards-local BT.Move wrapper with dynamic trap bypass."""
    kwargs.setdefault("log", SHARDS_MOVEMENT_LOGS)
    return ShardsTrapGuard(
        pos,
        BT.Move(pos, **kwargs),
        name="Shards Trap Avoid - Move",
    )


class _ShardsCombatTrapAvoidNode(BehaviorTree.Node):
    """Prefer a 500u local bypass around active traps during Shards combat.

    If no navmesh-safe lateral steering point exists, hold position only while
    the trap is active.  As soon as it switches OFF, hand control back to the
    wrapped combat node immediately.
    """

    def __init__(self, child: BehaviorTree | BehaviorTree.Node, *, name: str) -> None:
        super().__init__(name=name, node_type="ShardsCombatTrapAvoid", node_category="decorator")
        self.child = self._coerce_node(child)
        self._committed: dict | None = None
        self._side = 0
        self._last_target: tuple[float, float] | None = None
        self._last_command_ms = 0.0
        self._waiting_without_detour = False

    def get_children(self) -> list[BehaviorTree.Node]:
        return [self.child]

    def reset(self) -> None:
        super().reset()
        self.child.reset()
        self._clear_committed()

    @staticmethod
    def _stop_local_player() -> None:
        try:
            px, py = Player.GetXY()
            Player.Move(float(px), float(py))
        except Exception as exc:
            _shards_flame_warning("local-stop", f"[TrapAvoid] Could not stop local movement: {exc}")

    @staticmethod
    def _current_target_xy() -> tuple[float, float] | None:
        try:
            target_id = int(Player.GetTargetID() or 0)
        except Exception:
            target_id = 0
        if target_id <= 0:
            return None
        try:
            if not Agent.IsAlive(target_id):
                return None
        except Exception:
            pass
        try:
            x, y = Agent.GetXY(target_id)
            return float(x), float(y)
        except Exception:
            return None

    @staticmethod
    def _trap_is_active(trap: dict | None) -> bool:
        if trap is None:
            return False
        try:
            agent = Agent.GetAgentByID(int(trap.get("agent_id", 0) or 0))
            if agent is None:
                return False
            properties = int(getattr(agent, "name_properties", 0) or 0)
            return bool(properties & SHARDS_TRAP_ACTIVE_BIT)
        except Exception:
            return False

    def _active_blocker(self, target_xy: tuple[float, float] | None) -> dict | None:
        if target_xy is None:
            return None
        return _shards_route_blocker(target_xy, active_only=True)

    def _clear_committed(self) -> None:
        self._committed = None
        self._side = 0
        self._last_target = None
        self._last_command_ms = 0.0
        self._waiting_without_detour = False

    def _resume_child(self) -> BehaviorTree.NodeState:
        self.child.blackboard = self.blackboard
        return self.child.tick()

    def _tick_impl(self) -> BehaviorTree.NodeState:
        target_xy = self._current_target_xy()

        # A vanished/changed target must not release a forced wait while ON.
        if target_xy is None:
            if self._committed is not None and _shards_trap_requires_forced_pause(self._committed):
                if self._trap_is_active(self._committed):
                    self._waiting_without_detour = True
                    self._stop_local_player()
                    return BehaviorTree.NodeState.RUNNING
            self._clear_committed()
            result = self._resume_child()
            target_xy = self._current_target_xy()
            if target_xy is None:
                return result

        if self._committed is None:
            blocker = self._active_blocker(target_xy)
            if blocker is None:
                # Tick combat normally, then re-check because the child may have
                # selected a new target and issued an approach command this frame.
                result = self._resume_child()
                target_xy = self._current_target_xy()
                blocker = self._active_blocker(target_xy)
                if blocker is None:
                    return result

            self._committed = blocker
            self._side = 0
            self._last_target = None
            self._last_command_ms = 0.0
            self._waiting_without_detour = False
            if _shards_trap_requires_forced_pause(blocker):
                action_text = "forced pause until OFF"
            else:
                action_text = "trying a trap-centred 500u bypass first"
            PySystem.Console.Log(
                MODULE_NAME,
                f"[TrapCombat] Active trap GID={blocker['gadget_id']} AID={blocker['agent_id']} "
                f"intersects the combat path; {action_text}.",
                PySystem.Console.MessageType.Warning,
            )

        committed = self._committed
        if committed is None:
            return self._resume_child()

        # OFF means immediate release.  We do not keep waiting for a completed
        # bypass because the hazardous cycle no longer exists.
        if not self._trap_is_active(committed):
            gid = int(committed.get("gadget_id", 0) or 0)
            if self._waiting_without_detour:
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[TrapCombat] Trap GID={gid} is OFF; resuming combat immediately.",
                    PySystem.Console.MessageType.Info,
                )
            self._clear_committed()
            return self._resume_child()

        # Strict safety gate: GID 8143 (and other explicitly configured
        # forced-wait traps) stay locked until the active bit turns OFF.
        # NEVER consult geometric "bypass complete" for a forced wait.
        if _shards_trap_requires_forced_pause(committed):
            gid = int(committed.get("gadget_id", 0) or 0)
            if not self._waiting_without_detour:
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[TrapCombat] GID={gid} is configured for forced pause on this map; waiting for OFF.",
                    PySystem.Console.MessageType.Warning,
                )
            self._waiting_without_detour = True
            self._stop_local_player()
            return BehaviorTree.NodeState.RUNNING

        # If the active trap is no longer in front of the current target route,
        # the local bypass has done its job.
        if target_xy is None or not _shards_trap_still_blocks(
            (float(committed["x"]), float(committed["y"])),
            target_xy,
        ):
            gid = int(committed.get("gadget_id", 0) or 0)
            PySystem.Console.Log(
                MODULE_NAME,
                f"[TrapCombat] 500u bypass complete for GID={gid}; resuming combat.",
                PySystem.Console.MessageType.Info,
            )
            self._clear_committed()
            return self._resume_child()

        try:
            px, py = Player.GetXY()
            current_pos = (float(px), float(py))
        except Exception:
            self._stop_local_player()
            return BehaviorTree.NodeState.RUNNING

        gid = int(committed.get("gadget_id", 0) or 0)
        bypass = _shards_trap_centered_bypass_target(
            current_pos,
            target_xy,
            committed,
            preferred_side=self._side,
        )

        if bypass is not None:
            now_ms = time.monotonic() * 1000.0
            target, side, clearance = bypass
            changed = self._last_target is None or (
                (target[0] - self._last_target[0]) ** 2
                + (target[1] - self._last_target[1]) ** 2
            ) >= 40.0 ** 2
            command_due = now_ms - self._last_command_ms >= SHARDS_TRAP_AVOIDANCE_UPDATE_MS
            if changed or command_due:
                Player.Move(target[0], target[1])
                self._last_target = target
                self._last_command_ms = now_ms

            if side != self._side or self._waiting_without_detour:
                side_name = "left" if side > 0 else "right"
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[TrapCombat] Combat path intersects GID={committed['gadget_id']} "
                    f"(offset={float(committed.get('route_offset', 0.0)):.0f}u); "
                    f"bypassing {side_name} at 500u around trap centre via "
                    f"({target[0]:.0f}, {target[1]:.0f}), approach clearance={clearance:.0f}u.",
                    PySystem.Console.MessageType.Info,
                )
            self._side = int(side)
            self._waiting_without_detour = False
            return BehaviorTree.NodeState.RUNNING

        # No navmesh-safe bypass exists.  Pause only as the fallback, and only
        # for as long as the trap remains ON.
        if not self._waiting_without_detour:
            PySystem.Console.Log(
                MODULE_NAME,
                f"[TrapCombat] No safe 500u bypass around GID={committed['gadget_id']}; waiting for OFF.",
                PySystem.Console.MessageType.Warning,
            )
        self._waiting_without_detour = True
        self._stop_local_player()
        return BehaviorTree.NodeState.RUNNING


def ShardsCombatTrapAvoid(child: BehaviorTree | BehaviorTree.Node, *, name: str = "Shards Combat Trap Avoid") -> BehaviorTree:
    return BehaviorTree(_ShardsCombatTrapAvoidNode(child, name=name))

# endregion

# region 13 | Torch-aware Vanquish and combat hand-off


def TorchAwareVanquish(
    points: Sequence[PathPoint],
    name: str,
    *,
    clear_area_radius: float = Range.Spirit.value,
    pause_on_combat: bool | None = None,
    flag_heroes_to_waypoint: bool = False,
    move_tolerance: float = 500.0,
) -> BehaviorTree:
    """Vanquish a path while martial builds automatically drop the torch for combat."""

    def _create() -> BehaviorTree:
        child = BT.VanquishNode(
            list(points),
            name=name,
            clear_area_radius=clear_area_radius,
            pause_on_combat=pause_on_combat,
            flag_heroes_to_waypoint=flag_heroes_to_waypoint,
            move_tolerance=move_tolerance,
            log=False,
        )
        destination = list(points)[-1] if points else None
        return ShardsTrapGuard(destination, child, name=f"Shards Trap Guard - {name}")

    return torch.fight(name, _create)


def TorchAwareMoveAndKill(
    pos: PathPoint,
    name: str,
    *,
    clear_area_radius: float = Range.Spirit.value,
) -> BehaviorTree:
    """Preserve MoveAndKill semantics while applying the automatic torch combat policy."""

    def _create() -> BehaviorTree:
        return ShardsTrapGuard(
            pos,
            BT.MoveAndKill(pos, clear_area_radius=clear_area_radius, log=False),
            name=f"Shards Trap Guard - {name}",
        )

    return torch.fight(name, _create)


# endregion

# region 15 | Brazier sequences and flame recovery


def BrazierSequence(name: str, points: list[tuple[float, float]]) -> BehaviorTree:
    """
    Activate a sequence of SoO braziers.

    The first brazier is activated normally because the torch flame effect is
    not available before that interaction. Every following movement continuously
    monitors the flame and returns to the previous brazier if it disappears.
    """
    if not points:
        return BT.Succeeder(f'{name}Empty')

    children: list[BehaviorTree | BehaviorTree.Node] = []

    first_x, first_y = points[0]

    children.append(
        BT.MoveAndInteractWithGadget(
            pos=Vec2f(float(first_x), float(first_y)),
            gadget_id=None,
            search_distance=300.0,
            interaction_distance=220.0,
            interaction_count=2,
            interaction_interval_ms=250,
            timeout_ms=15000,
            pause_on_combat=False,
            multi_account=False,
            include_self=True,
            log=False,
        )
    )

    for index in range(
        1,
        len(points),
    ):
        previous_brazier = points[
            index - 1
        ]
        next_brazier = points[
            index
        ]

        children.append(
            MoveBetweenBraziersWithFlameRecovery(
            name=f"{name} {index}/{len(points) - 1}",
            previous_brazier=previous_brazier,
            next_brazier=next_brazier,
            effect_id=TORCH_BUFF_ID,
            interaction_distance=220.0,
            interaction_count=2,
            interaction_interval_ms=250,
            effect_apply_timeout_ms=3000,
            timeout_ms=90000,
            max_recoveries=5,
            log=False,)
        )

    return BT.Sequence(name=name, children=children)

def MoveBetweenBraziersWithFlameRecovery(
    name: str,
    previous_brazier: tuple[float, float],
    next_brazier: tuple[float, float],
    effect_id: int = TORCH_BUFF_ID,
    interaction_distance: float = 220.0,
    interaction_count: int = 2,
    interaction_interval_ms: int = 250,
    effect_apply_timeout_ms: int = 3_000,
    timeout_ms: int = 90_000,
    max_recoveries: int = 5,
    log: bool = True,
) -> BehaviorTree:
    """
    Move between two braziers while continuously monitoring the torch flame.

    If the flame disappears, movement fails, or interaction with the next
    brazier fails, the node returns to the previous brazier, relights the
    torch, and retries the movement to the next brazier.

    FAILURE is returned only when local recovery is exhausted, the return
    movement fails, the global timeout is reached, or a user interruption
    occurs.
    """
    import time

    from py4gw.engine.game.Player import Player
    from py4gw.engine.systems.global_cache import GLOBAL_CACHE

    previous_pos = Vec2f(float(previous_brazier[0]), float(previous_brazier[1]))

    next_pos = Vec2f(float(next_brazier[0]), float(next_brazier[1]))

    move_to_next = ShardsTrapMove(next_pos, tolerance=float(interaction_distance), pause_on_combat=False, ignore_destination_obstacles=True, log=False)

    move_to_previous = ShardsTrapMove(previous_pos, tolerance=float(interaction_distance), pause_on_combat=False, ignore_destination_obstacles=True, log=False)

    relight_previous = BT.MoveAndInteractWithGadget(
        pos=previous_pos,
        gadget_id=None,
        search_distance=300.0,
        interaction_distance=float(interaction_distance),
        interaction_count=max(1, int(interaction_count)),
        interaction_interval_ms=max(0, int(interaction_interval_ms)),
        timeout_ms=15000,
        pause_on_combat=False,
        multi_account=False,
        include_self=True,
        log=log,
    )

    interact_next = BT.MoveAndInteractWithGadget(
        pos=next_pos,
        gadget_id=None,
        search_distance=300.0,
        interaction_distance=float(interaction_distance),
        interaction_count=max(1, int(interaction_count)),
        interaction_interval_ms=max(0, int(interaction_interval_ms)),
        timeout_ms=15000,
        pause_on_combat=False,
        multi_account=False,
        include_self=True,
        log=log,
    )

    state = {'phase': 'move_to_next', 'started_at': 0.0, 'phase_started_at': 0.0, 'recovery_count': 0}

    def _trace(message: str, message_type=PySystem.Console.MessageType.Info) -> None:
        # Routine brazier progress is intentionally quiet, but real recovery
        # warnings/errors must remain visible.
        if not log and message_type not in (
            PySystem.Console.MessageType.Warning,
            PySystem.Console.MessageType.Error,
        ):
            return

        PySystem.Console.Log(MODULE_NAME, f'[{name}] {message}', message_type)

    def _has_active_flame() -> bool:
        try:
            player_agent_id = Player.GetAgentID()

            if not player_agent_id:
                return False

            return bool(GLOBAL_CACHE.Effects.HasEffect(player_agent_id, int(effect_id)))
        except Exception:
            return False

    def _cancel_current_movement() -> None:
        try:
            player_x, player_y = Player.GetXY()

            Player.Move(float(player_x), float(player_y))
        except Exception:
            pass

    def _reset_tree(tree: BehaviorTree) -> None:
        try:
            tree.reset()
        except Exception:
            try:
                tree.root.reset()
            except Exception:
                pass

    def _tick_tree(tree: BehaviorTree, node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        tree.root.blackboard = node.blackboard

        result = tree.root.tick()

        if isinstance(
            result,
            BehaviorTree.NodeState,
        ):
            return result

        if result is True:
            return BehaviorTree.NodeState.SUCCESS

        if result is False:
            return BehaviorTree.NodeState.FAILURE

        return BehaviorTree.NodeState.RUNNING

    def _reset_all() -> None:
        _reset_tree(move_to_next)
        _reset_tree(move_to_previous)
        _reset_tree(relight_previous)
        _reset_tree(interact_next)

        state["phase"] = "move_to_next"
        state["started_at"] = 0.0
        state["phase_started_at"] = 0.0
        state["recovery_count"] = 0

    def _begin_recovery(now: float, reason: str) -> BehaviorTree.NodeState:
        state["recovery_count"] += 1

        recovery_limit = max(1, int(max_recoveries))

        if state["recovery_count"] > recovery_limit:
            _trace(f'{reason} Local recovery failed after {recovery_limit} attempt(s).', PySystem.Console.MessageType.Warning)

            _cancel_current_movement()
            _reset_all()

            return BehaviorTree.NodeState.FAILURE

        _trace(f"{reason} Returning to the previous brazier (recovery {state['recovery_count']}/{recovery_limit}).", PySystem.Console.MessageType.Warning)

        # Reset every phase subtree before starting local recovery.
        _reset_tree(move_to_next)
        _reset_tree(move_to_previous)
        _reset_tree(relight_previous)
        _reset_tree(interact_next)

        _cancel_current_movement()

        state["phase"] = "move_to_previous"
        state["phase_started_at"] = now

        return BehaviorTree.NodeState.RUNNING

    def _move_with_recovery(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        now = time.monotonic()

        if state["started_at"] <= 0.0:
            state["started_at"] = now
            state["phase_started_at"] = now

            _trace(f'Starting monitored BT movement from {previous_brazier} to {next_brazier}.')

        elapsed_ms = (now - float(state['started_at'])) * 1000.0

        if elapsed_ms >= max(
            1,
            int(timeout_ms),
        ):
            _trace('Timed out while moving between braziers.', PySystem.Console.MessageType.Warning)

            _cancel_current_movement()
            _reset_all()

            return BehaviorTree.NodeState.FAILURE

        if bool(
            node.blackboard.get(
                "USER_INTERRUPT_ACTIVE",
                False,
            )
        ):
            _cancel_current_movement()
            _reset_all()

            return BehaviorTree.NodeState.FAILURE

        phase = str(state['phase'])

        if phase == "move_to_next":
            if not _has_active_flame():
                return _begin_recovery(now, 'Torch flame extinguished during movement.')

            result = _tick_tree(move_to_next, node)

            if result == BehaviorTree.NodeState.RUNNING:
                return BehaviorTree.NodeState.RUNNING

            if result == BehaviorTree.NodeState.FAILURE:
                return _begin_recovery(now, 'Movement to the next brazier failed.')

            _reset_tree(move_to_next)

            state["phase"] = "interact_next"
            state["phase_started_at"] = now

            _trace('Reached the next brazier with the torch still active.')

            return BehaviorTree.NodeState.RUNNING

        # --------------------------------------------------------------
        # --------------------------------------------------------------
        if phase == "interact_next":
            if not _has_active_flame():
                return _begin_recovery(now, 'Torch flame extinguished before the next brazier interaction.')

            result = _tick_tree(interact_next, node)

            if result == BehaviorTree.NodeState.RUNNING:
                return BehaviorTree.NodeState.RUNNING

            if result == BehaviorTree.NodeState.FAILURE:
                # Ne pas laisser FAILURE remonter au planner.
                # Recover locally from the previous brazier.
                return _begin_recovery(now, 'Interaction with the next brazier failed.')

            _trace('Next brazier interaction completed.', PySystem.Console.MessageType.Success)

            _reset_all()

            return BehaviorTree.NodeState.SUCCESS

        if phase == "move_to_previous":
            result = _tick_tree(move_to_previous, node)

            if result == BehaviorTree.NodeState.RUNNING:
                return BehaviorTree.NodeState.RUNNING

            if result == BehaviorTree.NodeState.FAILURE:
                _trace('Movement back to the previous brazier failed.', PySystem.Console.MessageType.Warning)

                _cancel_current_movement()
                _reset_all()

                return BehaviorTree.NodeState.FAILURE

            _reset_tree(move_to_previous)

            state["phase"] = "relight_previous"
            state["phase_started_at"] = now

            _trace('Reached the previous brazier. Relighting the torch.')

            return BehaviorTree.NodeState.RUNNING

        if phase == "relight_previous":
            result = _tick_tree(relight_previous, node)

            if result == BehaviorTree.NodeState.RUNNING:
                return BehaviorTree.NodeState.RUNNING

            if result == BehaviorTree.NodeState.FAILURE:
                _trace('Interaction with the previous brazier failed. Retrying local recovery.', PySystem.Console.MessageType.Warning)

                _reset_tree(relight_previous)

                state["phase"] = "move_to_previous"
                state["phase_started_at"] = now

                return BehaviorTree.NodeState.RUNNING

            _reset_tree(relight_previous)

            state["phase"] = "wait_for_relight"
            state["phase_started_at"] = now

            return BehaviorTree.NodeState.RUNNING

        if phase == "wait_for_relight":
            if _has_active_flame():
                _trace('Torch relit successfully. Resuming movement to the next brazier.', PySystem.Console.MessageType.Success)

                _reset_tree(move_to_next)
                _reset_tree(interact_next)

                state["phase"] = "move_to_next"
                state["phase_started_at"] = now

                return BehaviorTree.NodeState.RUNNING

            elapsed_phase_ms = (now - float(state['phase_started_at'])) * 1000.0

            if elapsed_phase_ms < max(
                1,
                int(effect_apply_timeout_ms),
            ):
                return BehaviorTree.NodeState.RUNNING

            _trace('The torch effect did not return after the previous brazier interaction. Retrying.', PySystem.Console.MessageType.Warning)

            _reset_tree(relight_previous)

            state["phase"] = "relight_previous"
            state["phase_started_at"] = now

            return BehaviorTree.NodeState.RUNNING

        _trace(f"Unknown brazier recovery phase '{phase}'.", PySystem.Console.MessageType.Warning)

        _cancel_current_movement()
        _reset_all()

        return BehaviorTree.NodeState.FAILURE

    return BehaviorTree(BehaviorTree.ActionNode(name=name, action_fn=_move_with_recovery, aftercast_ms=0))
# endregion


# region 17 | Party preparation, Shandra, and dungeon entry


def PreparePartyAndSupplies() -> BehaviorTree:
    already_ready_in_level_1 = BT.Sequence(
        name="Skip Outpost Preparation - Already In Level 1",
        children=[
            BT.IsCurrentMap(map_id=SOO_LEVEL_1, log=True),
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state='active', log=True),
            BT.Succeeder("OutpostPreparationAlreadyDone"),
        ],
    )
    normal_preparation = BT.Sequence(
        name="Prepare Party And Supplies From Vlox",
        map_id_or_name=VLOXS_FALL,
        random_travel=True,
        hard_mode=None,
        children=[
            # Keep inventory maintenance and party formation in the same ordered
            # subtree so the planner cannot form the party before maintenance.
            run.check_bags_in(VLOXS_FALL),
            run.create_party(),
            BT.AbandonQuest(quest_id=LOST_SOULS_QUEST_ID, multi_account=True, include_self=True, timeout_ms=10000, log=True),
            run.set_difficulty(),
            run.restock(),
            BT.LogMessage(message="Party formed and selected settings applied", module_name=MODULE_NAME),
        ],
    )
    return BT.Selector(children=[already_ready_in_level_1, normal_preparation], name="Prepare Party And Supplies")


def TravelToShandra() -> BehaviorTree:
    skip_if_already_in_level_1 = BT.Sequence(
        name="Skip Travel To Shandra - Already In Level 1",
        children=[
            BT.IsCurrentMap(map_id=SOO_LEVEL_1, log=True),
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state="active", log=True),
            BT.Succeeder("TravelToShandraAlreadyDone"),
        ],
    )
    normal_travel = BT.Sequence(
        name="Travel To Shandra From Vlox",
        children=[
            BT.MoveAndExitMap(VLOXS_EXIT, target_map_id=ARBOR_BAY, log=SHARDS_MOVEMENT_LOGS),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
            BT.MoveAndDialog(ARBOR_BLESSING_NPC, dialog_id=ARBOR_BLESSING_DIALOG, multi_account=True, log=SHARDS_MOVEMENT_LOGS),
            ShardsTrapMove(ARBOR_TO_SHANDRA_PATH, pause_on_combat=True, log=False),
            BT.WaitUntilOutOfCombat(timeout_ms=60_000),
            ShardsTrapMove(SHANDRA_APPROACH,avoid_obstacles=False,  pause_on_combat=False, log=False),
        ],
    )
    return BT.Selector(children=[skip_if_already_in_level_1, normal_travel], name="Travel To Shandra")


def TravelToShandraStart() -> BehaviorTree:
    """Planner step: leave Vlox, enter Arbor Bay and take the blessing."""
    skip_if_already_in_level_1 = BT.Sequence(
        name="Skip Travel To Shandra Start - Already In Level 1",
        children=[
            BT.IsCurrentMap(map_id=SOO_LEVEL_1, log=True),
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state="active", log=True),
            BT.Succeeder("TravelToShandraStartAlreadyDone"),
        ],
    )
    normal_start = BT.Sequence(
        name="Travel To Shandra - Start From Vlox",
        children=[
            BT.MoveAndExitMap(VLOXS_EXIT, target_map_id=ARBOR_BAY, log=SHARDS_MOVEMENT_LOGS),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
            BT.MoveAndDialog(ARBOR_BLESSING_NPC, dialog_id=ARBOR_BLESSING_DIALOG, multi_account=True, log=SHARDS_MOVEMENT_LOGS),
        ],
    )
    return BT.Selector(
        children=[skip_if_already_in_level_1, normal_start],
        name="Travel To Shandra - Start",
    )


def TravelToShandraFinalPoint() -> BehaviorTree:
    """Planner step: wait for combat to finish, then make the final Shandra approach."""
    skip_if_already_in_level_1 = BT.Sequence(
        name="Skip Travel To Shandra Final Point - Already In Level 1",
        children=[
            BT.IsCurrentMap(map_id=SOO_LEVEL_1, log=True),
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state="active", log=True),
            BT.Succeeder("TravelToShandraFinalPointAlreadyDone"),
        ],
    )
    final_approach = BT.Sequence(
        name="Travel To Shandra - Final Point",
        children=[
            BT.IsCurrentMap(map_id=ARBOR_BAY, log=False),
            BT.WaitUntilOutOfCombat(timeout_ms=60_000),
            ShardsTrapMove(SHANDRA_APPROACH, avoid_obstacles=False, pause_on_combat=False, log=False),
        ],
    )
    return BT.Selector(
        children=[skip_if_already_in_level_1, final_approach],
        name="Travel To Shandra - Final Point",
    )


def HandleShandraQuest() -> BehaviorTree:
    already_inside = BT.Sequence(
        name="Skip Shandra Handler - Already In Level 1",
        children=[
            BT.IsCurrentMap(map_id=SOO_LEVEL_1, log=True),
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state="active", log=True),
            BT.Succeeder("ShandraHandlerAlreadyDone"),
        ],
    )
    active = BT.Sequence(name='Lost Souls Already Active', children=[BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state='active', log=True), BT.Succeeder('ContinueWithActiveQuest')])
    completed = BT.Sequence(
        name="Collect And Retake Lost Souls",
        children=[
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state="complete", log=True),
            BT.MoveAndDialog(SHANDRA_APPROACH, SHANDRA_REWARD_DIALOG, pause_on_combat=False, multi_account=True, log=SHARDS_MOVEMENT_LOGS),
            BT.WaitForQuestCleared(LOST_SOULS_QUEST_ID, timeout_ms=15_000),
            BT.MoveAndDialog(SHANDRA_APPROACH, SHANDRA_TAKE_DIALOG, pause_on_combat=False, multi_account=True, log=SHARDS_MOVEMENT_LOGS),
            BT.WaitForActiveQuest(LOST_SOULS_QUEST_ID, timeout_ms=15_000),
        ],
    )
    missing = BT.Sequence(
        name="Take Lost Souls",
        children=[
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state="missing", log=True),
            BT.MoveAndDialog(SHANDRA_APPROACH, SHANDRA_TAKE_DIALOG, pause_on_combat=False, multi_account=True, log=SHARDS_MOVEMENT_LOGS),
            BT.WaitForActiveQuest(LOST_SOULS_QUEST_ID, timeout_ms=15_000),
        ],
    )
    return BT.Selector(children=[already_inside, active, completed, missing], name="Handle Shandra Quest")


def EnterShardsOfOrr(enable_consumables_on_entry: bool=False) -> BehaviorTree:
    already_inside = BT.Sequence(
        name="Skip Dungeon Entry - Already In Level 1",
        children=[
            BT.IsCurrentMap(map_id=SOO_LEVEL_1, log=True),
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state="active", log=True),
            BT.Succeeder("DungeonEntryAlreadyDone"),
        ],
    )
    normal_entry = BT.Sequence(
        name="Enter Shards of Orr From Arbor Bay",
        children=[
            ShardsTrapMove(SOO_ENTRANCE_PATH, pause_on_combat=False, ignore_destination_obstacles=True, log=False),
            BT.WaitForMapLoad(map_id=SOO_LEVEL_1, timeout_ms=60_000),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
        ],
    )
    entry = BT.Selector(children=[already_inside, normal_entry], name='Enter Shards of Orr')

    if not enable_consumables_on_entry:
        return entry

    return BT.Sequence(name='Enter Shards of Orr And Resume Consumables', children=[entry, run.supplies(True)])


# endregion


# region 18 | Planner point builders and map/recovery guards


# Core / script ownership boundary:
#   PartyMemberRecoveryService handles partial wipes and party regrouping.
#   Shards handles ONLY its level-specific mechanics (traps, torch, braziers).
# Never fold several waypoint factories into one planner step: resume-after-wipe
# depends on the existing step granularity.

def _walk_point_steps(
    prefix: str, map_id: int, points: Sequence[PathPoint], skip_if_in_maps: Sequence[int] = (), **options: Any
) -> list[Step]:
    def _walk(point: PathPoint, _name: str) -> BehaviorTree:
        return ShardsTrapMove(point, tolerance=200.0, log=False, **options)

    return point_steps(prefix, map_id, points, _walk, skip_if_in_maps=skip_if_in_maps)


def _clear(point: PathPoint, name: str, **options: Any) -> BehaviorTree:
    return ShardsTrapGuard(point, clear_point(point, name, **options), name=f"Shards Trap Guard - {name}")


def _clear_point_steps(
    prefix: str, map_id: int, points: Sequence[PathPoint], skip_if_in_maps: Sequence[int] = (), **options: Any
) -> list[Step]:
    return point_steps(prefix, map_id, points, partial(_clear, **options), skip_if_in_maps=skip_if_in_maps)


def _clear_with_torch(point: PathPoint, name: str, **options: Any) -> BehaviorTree:
    # Picking the torch up again is part of the same step, so a wipe can never skip it.
    return BT.Sequence(
        name=f"{name} - Torch Managed",
        children=[TorchAwareVanquish([point], name, **options), torch.pick_up()],
    )


def _torch_point_steps(
    prefix: str, map_id: int, points: Sequence[PathPoint], skip_if_in_maps: Sequence[int] = (), **options: Any
) -> list[Step]:
    return point_steps(prefix, map_id, points, partial(_clear_with_torch, **options), skip_if_in_maps=skip_if_in_maps)


# endregion


# region 19 | Level 1: blessing, door, and exit


def WhitelistDungeonKeyAllAccounts() -> BehaviorTree:
    """Allow the Shards dungeon key on the leader and every active follower.

    BT.AddModelToLootWhitelist only changes this client's live filter. The
    existing SharedCommandType handler applies the same model ID to followers
    without modifying anyone's saved Loot Filter configuration.

    Re-run this step at each floor and before the Brigant loot sweep so resumed
    runs and map transitions refresh the live whitelist as well.
    """
    return BT.Sequence(
        name="Whitelist Shards Dungeon Key - All Accounts",
        children=[
            BT.AddModelToLootWhitelist(DUNGEON_KEY_MODEL_ID),
            BTShared.SendAndWait(
                command=SharedCommandType.AddModelToLootWhitelist,
                params=(float(DUNGEON_KEY_MODEL_ID), 0.0, 0.0, 0.0),
                extra_data=("Shards Dungeon Key", "", "", ""),
                include_self=False,
                refs_blackboard_key="shards_dungeon_key_whitelist_refs",
                timeout_ms=10_000,
                poll_interval_ms=100,
                log=False,
                aftercast_ms=100,
            ),
        ],
    )


def Level1_Start() -> BehaviorTree:
    return BT.Sequence(
        name="Start Shards of Orr Level 1",
        children=[
            run.supplies(True),
            _reset_restart_safe_run_state_node(),
            run.statistics.start_run(),
            run.statistics.count_before(),
            WhitelistDungeonKeyAllAccounts(),
            BT.MoveAndDialog(
                Vec2f(-11686.0, 10427.0),
                dialog_id=DWARVEN_BLESSING_DIALOG,
                multi_account=True,
                log=SHARDS_MOVEMENT_LOGS,
            ),
        ],
    )


def Level1_OpenDoor() -> BehaviorTree:
    return BT.Sequence(
        name='Open Level 1 Door',
        children=[
            BT.IsCurrentMap(map_id=SOO_LEVEL_1, log=True),
            RestartSafeGadgetInteraction(
                'level1_main_door',
                Vec2f(15100.0, 5443.0),
                pause_on_combat=True,
                log=SHARDS_MOVEMENT_LOGS,
            ),
        ],
    )


def Level1_EnterLevel2() -> BehaviorTree:
    name = f"Level 1 Route To Level 2 - Point {len(L1_PATH_AFTER_DOOR):02d}"
    return BT.Sequence(
        name=name,
        children=[
            map_guarded_point(name=name, map_id=SOO_LEVEL_1, child=BT.Sequence(name=f'{name} And Load Level 2',
            children=[
            BT.MoveAndExitMap(Vec2f(20500.5, 1300.0), target_map_id=SOO_LEVEL_2, log=False),
            BT.WaitForMapLoad(map_id=SOO_LEVEL_2, timeout_ms=60000)]),),
            run.statistics.start_floor(2),
            BT.Wait(2_000),
        ],
    )


# endregion


# region 20 | Level 2: torch, opening fight, and first braziers


def Level2_Start() -> BehaviorTree:
    return BT.Sequence(
        name="Start Shards of Orr Level 2",
        children=[
            torch.prepare(),
            WhitelistDungeonKeyAllAccounts(),
            BT.MoveAndDialog(
                L2_BLESSING_NPC,
                dialog_id=DWARVEN_BLESSING_DIALOG,
                multi_account=True,
                log=SHARDS_MOVEMENT_LOGS,
            ),

        ],
    )

def Level2_FirstTorchApproach() -> BehaviorTree:
    return BT.Sequence(
        name='Level 2 First Torch Approach',
        children=[
            BT.ClearEnemiesInArea(Vec2f(-15243.0, -17230.0), radius=Range.Compass.value, log=True),
            EnsureTorchFromChest('level2_torch_chest', L2_TORCH_CHEST),
        ],
    )


def Level2_FirstTorchFight() -> BehaviorTree:
    return BT.Sequence(
        name='Level 2 First Torch Fight',
        children=[
            TorchAwareVanquish(
                L2_RETURN_TO_FIRST_TORCH_PATH,
                'Level 2 First Torch Fight',
                clear_area_radius=Range.SafeCompass.value,
                pause_on_combat=True,
            ),
            torch.pick_up(),
        ],
    )


def Level2_BrazierRoute1() -> BehaviorTree:
    return BT.Sequence(
        name='Level 2 Brazier Route 1',
        children=[
            RestartSafeBrazierSequence(
                'level2_brazier_route_1',
                'Level 2 Brazier Route 1',
                L2_BRAZIER_PART1,
            )
        ],
    )


# endregion


# region 21 | Level 2: second torch and final-room preparation


def Level2_PrepareRoom2() -> BehaviorTree:
    return BT.Sequence(
        name="Prepare Level 2 Room 2",
        children=[
            BT.Wait(2000),
            TorchAwareMoveAndKill(
                Vec2f(-9011.27, -11536.79),
                'Level 2 Prepare Room 2 Combat',
                clear_area_radius=Range.SafeCompass.value,
            ),
            BT.WaitForClearEnemiesInArea(-9011.27, -11536.79, radius=Range.SafeCompass.value, log=True),
            torch.pick_up(),
            BT.Wait(2000),
        ],
    )


def Level2_BrazierRoute2() -> BehaviorTree:
    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        if (
            is_core_shrine_resume(node)
            and 'level2_brazier_route_2' in _restart_safe_completed_mechanics
        ):
            return torch.discard()

        return BT.Sequence(
            name='Level 2 Brazier Route 2 - Restart Safe',
            children=[
                # This mechanic cannot start without the physical torch. Unlike
                # normal shrine-retrace points, do not allow the 5s skip here.
                torch.pick_up(allow_shrine_skip=False),
                BrazierSequence('Level 2 Brazier Route 2', L2_BRAZIER_PART2),
                _mark_restart_safe_mechanic_node('level2_brazier_route_2'),
                torch.discard(),
            ],
        )

    return BT.Subtree(name='Level 2 Brazier Route 2', subtree_fn=_build)


# endregion

# region 22 | Level 2: final clear, dungeon lock, and exit


def Level2_ClearRoom2() -> BehaviorTree:
    return BT.Sequence(
        name='Level 2 Clear Room 2',
        children=[
            BT.ClearEnemiesInArea(Vec2f(-6798.8, -2436.4), radius=Range.Spirit.value, log=True),
            # Dedicated sweep after the room clear; auto-loot may have missed drops.
            BT.LootItems(distance=Range.Spirit.value),
        ],
    )

# Final lock and next-level transition. All actions remain separate Planner steps.


def Level2_OpenDungeonLock() -> BehaviorTree:
    return BT.Sequence(
        name='Open Level 2 Dungeon Lock',
        children=[
            BT.IsCurrentMap(map_id=SOO_LEVEL_2, log=True),
            RestartSafeGadgetInteraction(
                'level2_dungeon_lock',
                L2_DUNGEON_LOCK,
                pause_on_combat=False,
                log=SHARDS_MOVEMENT_LOGS,
            ),
        ],
    )


def Level2_EnterLevel3() -> BehaviorTree:
    name = f"Level 2 Exit Route - Point {len(L2_EXIT_PATH):02d}"
    return BT.Sequence(
        name=name,
        children=[
            map_guarded_point(
                name=name,
                map_id=SOO_LEVEL_2,
                child=BT.Sequence(
                    name=f'{name} And Load Level 3',
                    children=[
                        ShardsTrapMove(
                            L2_EXIT_PATH[-1], pause_on_combat=False,
                            tolerance=200.0, log=False,
                        ),
                        BT.WaitForMapLoad(map_id=SOO_LEVEL_3, timeout_ms=60000),
                    ],
                ),
                skip_if_in_maps=(SOO_LEVEL_3,),
            ),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            run.statistics.start_floor(3),
            BT.Wait(2_000),
        ],
    )


# endregion

# region 23 | Level 3: blessing, torch, and braziers


def Level3_Start() -> BehaviorTree:
    return BT.Sequence(
        name='Start Shards of Orr Level 3',
        children=[
            BT.MoveAndDialog(
                L3_ENTRY_BLESSING,
                dialog_id=DWARVEN_BLESSING_DIALOG,
                multi_account=True,
                log=SHARDS_MOVEMENT_LOGS,
            ),
        ],
    )


def Level3_TorchAndBraziers() -> BehaviorTree:
    def _build(node: BehaviorTree.Node) -> BehaviorTree:
        if (
            is_core_shrine_resume(node)
            and 'level3_brazier_route' in _restart_safe_completed_mechanics
        ):
            return torch.discard()

        return BT.Sequence(
            name="Open Level 3 Torch Chest And Light Braziers",
            children=[
                # Resolve the combat policy before pickup because a held bundle can
                # hide the equipped weapon type reported by the game.
                torch.prepare(),
                EnsureTorchFromChest('level3_torch_chest', L3_TORCH_CHEST),
                BrazierSequence("Level 3 Brazier Route", L3_BRAZIERS),
                _mark_restart_safe_mechanic_node('level3_brazier_route'),
                torch.discard(),
            ],
        )

    return BT.Subtree(name='Level 3 Torch And Braziers', subtree_fn=_build)


# endregion


# region 24 | Level 3: Brigant, dungeon key, and door
def Level3_Brigant() -> BehaviorTree:
    return BT.Sequence(
        name="Run Shards of Orr Level 3",
        children=[
            ShardsTrapGuard(
                Vec2f(-11147, 2644),
                BT.MoveAndKill(
                    Vec2f(-11147, 2644),
                    clear_area_radius=Range.Spirit.value,
                    log=False,
                ),
                name="Shards Trap Guard - Level 3 Brigant Fight",
            ),
            WhitelistDungeonKeyAllAccounts(),
            ShardsTrapMove(Vec2f(-9888.47, 2892.00)),
            # Important: auto-loot has a shorter detection radius. Sweep a wider
            # area for the dungeon key (Model ID 25410) before marking Brigant
            # complete. This uses the existing Loot Filter, not a forced pickup.
            BT.LootItems(distance=Range.SafeCompass.value),
            _mark_restart_safe_mechanic_node(_LEVEL3_BOSS_ROUTE_UNLOCKED_KEY),
        ],
    )


def Level3_BrigantDoor() -> BehaviorTree:
    return RestartSafeGadgetInteraction(
        'level3_brigant_door',
        Vec2f(-9252.32, 6396.4),
        pause_on_combat=False,
        log=SHARDS_MOVEMENT_LOGS,
    )


# endregion

# region 25 | Level 3: Fendi targeting and boss combat


def _set_planner_pause_on_combat(enabled: bool, *, name: str) -> BehaviorTree:
    """Request the shared BottingTree combat gate state on the next HeroAI tick.

    Shards normally keeps the planner paused during combat so route movement cannot
    fight HeroAI.  Fendi is the one deliberate exception: its combat node must keep
    ticking to maintain boss priority and trap avoidance while the fight is active.
    """
    def _apply(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        node.blackboard["pause_on_combat_request"] = bool(enabled)
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(BehaviorTree.ActionNode(name=name, action_fn=_apply, aftercast_ms=0))


FENDI_FIGHT_CENTER = (-15606.06, 15287.51)
FENDI_FIGHT_RADIUS = float(Range.Compass.value)
FENDI_TARGET_INTERVAL_MS = 750
FENDI_STABLE_CLEAR_MS = 15_000


def _fendi_distance_sq(agent_id: int, origin: tuple[float, float]) -> float:
    try:
        x, y = Agent.GetXY(agent_id)
    except Exception:
        return float("inf")
    dx = float(x) - float(origin[0])
    dy = float(y) - float(origin[1])
    return (dx * dx) + (dy * dy)


def _fendi_enemy_name(agent_id: int) -> str:
    try:
        return str(Agent.GetNameByID(agent_id) or "").strip()
    except Exception:
        return ""


def _fendi_final_chest_present() -> bool:
    """Return True once Fendi's final chest gadget has spawned."""
    origin = FENDI_CHEST_POSITION
    max_distance_sq = 1_200.0 * 1_200.0

    for agent_id in AgentArray.GetGadgetArray() or []:
        agent_id = int(agent_id)
        try:
            if int(Agent.GetGadgetID(agent_id) or 0) != int(FENDI_CHEST_GADGET_ID):
                continue
        except Exception:
            continue

        if _fendi_distance_sq(agent_id, origin) <= max_distance_sq:
            return True

    return False


def ClearFendiArenaWithBossPriority() -> BehaviorTree:
    """Clear Fendi's arena while forcing boss targets ahead of normal enemies.

    Priority:
      1. Any alive enemy with Agent.HasBossGlow().
      2. Any alive enemy whose decoded name contains "Fendi" (safety fallback).
      3. Wait for Fendi or his Soul if neither priority target is available.

    The selected enemy is also called as the party target so HeroAI can follow
    the same focus. The node deliberately survives every Fendi <-> Soul
    transition and only hands off once Fendi's final chest appears. The stock
    final-clear sequence then performs the 15-second respawn verification.
    """
    state = {'last_target_id': 0, 'last_interact_ms': 0}

    center = FENDI_FIGHT_CENTER
    radius_sq = FENDI_FIGHT_RADIUS * FENDI_FIGHT_RADIUS

    def _alive_enemies_in_arena() -> list[int]:
        result: list[int] = []
        for agent_id in AgentArray.GetEnemyArray() or []:
            agent_id = int(agent_id)
            try:
                if not Agent.IsAlive(agent_id):
                    continue
            except Exception:
                continue
            if _fendi_distance_sq(agent_id, center) <= radius_sq:
                result.append(agent_id)
        return result

    def _priority_boss_targets(enemies: list[int]) -> list[int]:
        """Return Fendi / Soul candidates before ordinary enemies."""
        boss_glow: list[int] = []
        named_fendi: list[int] = []

        for agent_id in enemies:
            try:
                if Agent.HasBossGlow(agent_id):
                    boss_glow.append(agent_id)
                    continue
            except Exception:
                pass

            if "fendi" in _fendi_enemy_name(agent_id).casefold():
                named_fendi.append(agent_id)

        return boss_glow if boss_glow else named_fendi

    def _choose_target(enemies: list[int]) -> tuple[int, str]:
        player_xy = Player.GetXY()
        priority_targets = _priority_boss_targets(enemies)

        if priority_targets:
            target_id = min(priority_targets, key=lambda aid: _fendi_distance_sq(aid, player_xy))
            try:
                if Agent.HasBossGlow(target_id):
                    return target_id, "BossGlow"
            except Exception:
                pass
            return target_id, "FendiName"

        return 0, "WaitingForFendi"

    def _fight(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        now_ms = int(time.monotonic() * 1000.0)

        # Do not steal the target while the shared loot service is busy.
        try:
            account_email = Player.GetAccountEmail()
            index, message = GLOBAL_CACHE.ShMem.PreviewNextMessage(account_email)
            if (
                index != -1
                and message
                and message.Command == SharedCommandType.PickUpLoot
                and bool(getattr(message, "Running", False))
            ):
                return BehaviorTree.NodeState.RUNNING
        except Exception:
            pass

        if bool(node.blackboard.get("PAUSE_MOVEMENT", False)):
            return BehaviorTree.NodeState.RUNNING

        try:
            if Agent.IsDead(Player.GetAgentID()):
                return BehaviorTree.NodeState.RUNNING
        except Exception:
            pass

        enemies = _alive_enemies_in_arena()
        node.blackboard["fendi_arena_enemy_count"] = len(enemies)


        chest_present = _fendi_final_chest_present()

        if not enemies:
            state["last_target_id"] = 0
            state["last_interact_ms"] = 0

            if chest_present:
                PySystem.Console.Log(MODULE_NAME, 'Fendi final chest detected. Boss/Soul cycle is complete; switching to final stock area-clear verification.', PySystem.Console.MessageType.Success)
                return BehaviorTree.NodeState.SUCCESS

            return BehaviorTree.NodeState.RUNNING

        if chest_present and not _priority_boss_targets(enemies):
            PySystem.Console.Log(MODULE_NAME, 'Fendi final chest detected with only normal enemies remaining. Handing final cleanup to ClearEnemiesInArea.', PySystem.Console.MessageType.Info)
            state["last_target_id"] = 0
            state["last_interact_ms"] = 0
            return BehaviorTree.NodeState.SUCCESS

        target_id, priority_label = _choose_target(enemies)
        if not target_id:
            state["last_target_id"] = 0
            return BehaviorTree.NodeState.RUNNING
        target_changed = int(state["last_target_id"]) != int(target_id)
        interaction_due = now_ms - int(state["last_interact_ms"]) >= FENDI_TARGET_INTERVAL_MS

        if target_changed or interaction_due:
            Player.ChangeTarget(target_id)
            try:
                Player.Interact(target_id, False)
            except Exception:
                pass
            state["last_interact_ms"] = now_ms

        if target_changed:
            target_name = _fendi_enemy_name(target_id) or f"agent {target_id}"
            try:
                boss_glow = bool(Agent.HasBossGlow(target_id))
            except Exception:
                boss_glow = False

            PySystem.Console.Log(
                MODULE_NAME,
                f'Fendi priority target -> {target_name} '
                f'(id={target_id}, priority={priority_label}, '
                f'boss_glow={boss_glow}, enemies={len(enemies)}).',
                PySystem.Console.MessageType.Info,
            )
            state["last_target_id"] = target_id

        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name='Clear Fendi Arena With Boss Priority',
            action_fn=_fight,
            aftercast_ms=0,
        )
    )


def Level3_FendiFight() -> BehaviorTree:
    return BT.Sequence(
        name="Run Fendi Boss Fight",
        children=[
            # Defense in depth for restarts: route movement keeps the normal
            # planner combat gate until the dedicated Fendi arena node begins.
            _set_planner_pause_on_combat(True, name="Fendi - Keep Planner Paused During Approach"),
            ShardsTrapMove(Vec2f(-13868,14402), log=SHARDS_MOVEMENT_LOGS),
            # Fendi is intentionally different from route movement.  Its combat
            # logic must keep ticking so boss priority and trap avoidance remain
            # active while HeroAI is fighting.
            _set_planner_pause_on_combat(False, name="Fendi - Allow Planner Combat Tick"),
            ShardsCombatTrapAvoid(
                ClearFendiArenaWithBossPriority(),
                name="Fendi Priority Combat - Trap Avoid",
            ),
            # Record the run at boss completion, before final cleanup and chest travel.
            run.statistics.finish_run(),
            ShardsCombatTrapAvoid(
                BT.ClearEnemiesInArea(Vec2f(*FENDI_FIGHT_CENTER), radius=FENDI_FIGHT_RADIUS, log=True),
                name="Fendi Final Clear - Trap Avoid",
            ),
            ShardsCombatTrapAvoid(
                BT.WaitForClearEnemiesInArea(
                    *FENDI_FIGHT_CENTER,
                    radius=FENDI_FIGHT_RADIUS,
                    allowed_alive_enemies=0,
                    interact_interval_ms=750,
                    stable_clear_ms=FENDI_STABLE_CLEAR_MS,
                    keep_player_near_center=False,
                    center_tolerance=750.0,
                    log=True,
                ),
                name="Fendi Stable Clear - Trap Avoid",
            ),
            _set_planner_pause_on_combat(True, name="Fendi - Restore Planner Combat Pause"),
        ],
    )
# endregion

# region 26 | Level 3: final chest

def Level3_Chest() -> BehaviorTree:
    """Stage the party at the chest, suspend consumables,
    then open the final chest in multibox while normal auto-loot remains active.
    """

    return BT.Sequence(
        name="Open Fendi Chest",
        children=[
            ShardsTrapMove(Vec2f(-15198.0, 16839.0), pause_on_combat=False, log=False),
            ShardsTrapMove(FENDI_CHEST_SAFE_POSITION, pause_on_combat=False, log=False),
            # From this point until the next Level 1 start, consets, direct PCons
            # and summoning-stone usage/recovery are all suspended. Auto-loot stays on.
            run.supplies(False),
            BT.MoveAndInteractWithGadget(
                gadget_id=FENDI_CHEST_GADGET_ID,
                pos=Vec2f(*FENDI_CHEST_POSITION),
                search_distance=700.0,
                interaction_distance=Range.Nearby.value,
                interaction_count=2,
                interaction_interval_ms=1000,
                account_settle_ms=3000,
                timeout_ms=90000,
                multi_account=True,
                include_self=True,
                log=SHARDS_MOVEMENT_LOGS,
            ),
            run.statistics.count_after(),
        ],
    )

# endregion


# region 27 | Reward, Shandra quest, and next run

def WaitForShandraInside(timeout_ms: int=30000) -> BehaviorTree:
    """Wait until Shandra is resolvable by name inside the dungeon."""

    def _check(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        agent_id = Agent.GetAgentIDByName("Shandra")

        if agent_id != 0:
            node.blackboard["shandra_agent_id"] = agent_id
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(BehaviorTree.WaitUntilNode(name='Wait For Shandra Inside Dungeon', condition_fn=_check, throttle_interval_ms=500, timeout_ms=timeout_ms))


def CollectInsideReward() -> BehaviorTree:
    """
    Collect the Lost Souls reward from Shandra inside the dungeon.

    Wait until Shandra is actually resolvable by name before targeting her.
    The lookup is retried every 500 ms for up to 30 seconds, without logging
    each internal attempt.
    """
    return BT.Sequence(
        name="Collect Inside Reward",
        children=[
            WaitForShandraInside(
                timeout_ms=30_000,
            ),
            BT.TargetAgentByName(agent_name='Shandra', log=True),
            BT.LogMessage(message='Shandra was found near the final chest. Attempting to collect the Lost Souls reward.', module_name=MODULE_NAME),
            BT.InteractTargetAndSendDialog(dialog_id=SHANDRA_REWARD_DIALOG, multi_account=True, log=True),
            BT.SendDialog(dialog_id=SHANDRA_REWARD_DIALOG, multi_account=True, log=True),
            BT.WaitForQuestCleared(LOST_SOULS_QUEST_ID, timeout_ms=15000),
            ShardsTrapMove(FENDI_CHEST_SAFE_POSITION, pause_on_combat=False, log=False),
        ],
    )


def ResolveShandraQuestAfterRun() -> BehaviorTree:
    """Leave Arbor Bay with Lost Souls active, without starting the next run."""
    direct_retake = BT.Sequence(
        name="Retake Lost Souls Directly",
        children=[
            BT.MoveAndDialog(SHANDRA_APPROACH, SHANDRA_TAKE_DIALOG, pause_on_combat=False, multi_account=True, log=SHARDS_MOVEMENT_LOGS),
            BT.WaitForActiveQuest(LOST_SOULS_QUEST_ID, timeout_ms=15000),
        ],
    )

    retake_after_reset_entry = BT.Sequence(
        name="Reset Shandra By Entering Level 1",
        children=[
            BT.LogMessage(message='Shandra did not offer Lost Souls directly. Entering and leaving Level 1 once before retrying.', module_name=MODULE_NAME),
            EnterShardsOfOrr(enable_consumables_on_entry=False),
            BT.MoveAndExitMap(LEVEL1_EXIT_TO_ARBOR, target_map_id=ARBOR_BAY, log=False),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
            ShardsTrapMove([Vec2f(10218.0, -18864.0), SHANDRA_APPROACH], pause_on_combat=False, log=False),
            BT.MoveAndDialog(SHANDRA_APPROACH, SHANDRA_TAKE_DIALOG, pause_on_combat=False, multi_account=True, log=SHARDS_MOVEMENT_LOGS),
            BT.WaitForActiveQuest(LOST_SOULS_QUEST_ID, timeout_ms=15000),
        ],
    )

    quest_already_active = BT.Sequence(
        name="Keep Active Lost Souls Quest",
        children=[
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state='active', log=True),
            BT.LogMessage(message='Lost Souls is already active for the next run.', module_name=MODULE_NAME),
        ],
    )

    reward_collected_inside = BT.Sequence(
        name="Retake Lost Souls After Inside Reward",
        children=[
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state='missing', log=True),
            BT.Selector(
                name="Retake Lost Souls With Reset Fallback",
                children=[
                    direct_retake,
                    BT.Sequence(name='Retake Completed Despite Wait Failure', children=[BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state='active', log=True), BT.Succeeder('LostSoulsRetakeAlreadyCompleted')]),
                    retake_after_reset_entry,
                ],
            ),
        ],
    )

    reward_not_collected_inside = BT.Sequence(
        name="Collect Outside Reward And Retake Lost Souls",
        children=[
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state='complete', log=True),
            BT.LogMessage(message='The reward is still pending. Collecting it from Shandra in Arbor Bay.', module_name=MODULE_NAME),
            BT.MoveAndDialog(SHANDRA_APPROACH, SHANDRA_REWARD_DIALOG, pause_on_combat=False, multi_account=True, log=SHARDS_MOVEMENT_LOGS),
            BT.WaitForQuestCleared(LOST_SOULS_QUEST_ID, timeout_ms=15000),
            BT.LogMessage(message='The Lost Souls reward was collected successfully in Arbor Bay.', module_name=MODULE_NAME),

            # Guild Wars requires one entry into Level 1 after an outside
            # reward before Shandra offers Lost Souls again.
            EnterShardsOfOrr(enable_consumables_on_entry=False),
            BT.MoveAndExitMap(LEVEL1_EXIT_TO_ARBOR, target_map_id=ARBOR_BAY, log=False),
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            BT.Wait(2_000),
            ShardsTrapMove([Vec2f(10218.0, -18864.0), SHANDRA_APPROACH], pause_on_combat=False, log=False),
            BT.MoveAndDialog(SHANDRA_APPROACH, SHANDRA_TAKE_DIALOG, pause_on_combat=False, multi_account=True, log=SHARDS_MOVEMENT_LOGS),
            BT.WaitForActiveQuest(LOST_SOULS_QUEST_ID, timeout_ms=15000),
        ],
    )

    return BT.Sequence(
        name="Resolve Shandra Quest After Run",
        children=[
            BT.IsCurrentMap(map_id=ARBOR_BAY, log=True),
            BT.Selector(name='Resolve Lost Souls State In Arbor Bay', children=[quest_already_active, reward_collected_inside, reward_not_collected_inside]),
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state='active', log=True),
        ],
    )


def PrepareNextDungeonRun() -> BehaviorTree:
    already_inside = BT.Sequence(name='Next Run Already Entered', children=[BT.IsCurrentMap(map_id=SOO_LEVEL_1, log=True), BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state='active', log=True)])

    continue_from_arbor = BT.Sequence(name='Enter Next Run From Arbor Bay', children=[BT.IsCurrentMap(map_id=ARBOR_BAY, log=True), BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state='active', log=True), EnterShardsOfOrr()])

    continue_after_maintenance = BT.Sequence(
        name="Reform Party And Enter Next Run From Vlox",
        children=[
            BT.IsCurrentMap(map_id=VLOXS_FALL, log=True),
            BT.IsQuestState(quest_id=LOST_SOULS_QUEST_ID, state='active', log=True),
            run.create_party(),
            run.set_difficulty(),
            run.restock(),
            TravelToShandra(),
            EnterShardsOfOrr(),
        ],
    )

    return BT.Selector(name='Prepare Next Dungeon Run', children=[already_inside, continue_from_arbor, continue_after_maintenance])


def CollectRewardAndReturnToArbor(end_countdown_timeout_ms: int=190000) -> BehaviorTree:
    already_in_arbor = BT.Sequence(
        name="Skip Inside Reward - Already In Arbor Bay",
        children=[
            BT.IsCurrentMap(map_id=ARBOR_BAY, log=True),
            BT.LogMessage(message='The party is already in Arbor Bay. Skipping the inside reward search and resuming the restart preparation.', module_name=MODULE_NAME),
            BT.Succeeder('InsideRewardAlreadyReturnedToArbor'),
        ],
    )

    reward_collected_inside = BT.Sequence(
        name="Collect Shandra Reward Inside Dungeon",
        children=[
            # Do not gate the Shandra lookup behind IsQuestState("complete").
            # TargetAgentByName works independently, while the quest-state mirror
            # can still report "active" for a short time after Fendi/chest.  If
            # Shandra is present, try her directly and let WaitForQuestCleared be
            # the source of truth for whether the reward was actually collected.
            BT.IsCurrentMap(map_id=SOO_LEVEL_3, log=True),
            BT.LogMessage(message='Level 3 confirmed after Fendi. Looking for Shandra by name inside the dungeon.', module_name=MODULE_NAME),
            CollectInsideReward(),
            BT.WaitForQuestCleared(LOST_SOULS_QUEST_ID, timeout_ms=15000),
            BT.LogMessage(message='Shandra was found inside the dungeon and the Lost Souls reward was collected.', module_name=MODULE_NAME),
        ],
    )

    reward_not_collected_inside = BT.Sequence(
        name="Shandra Unavailable Inside Dungeon",
        children=[
            BT.LogMessage(message='Shandra was not found inside the dungeon or the inside reward could not be collected. The reward will be handled in Arbor Bay.', module_name=MODULE_NAME),
            BT.Succeeder('InsideRewardUnavailable'),
            ShardsTrapMove(FENDI_CHEST_SAFE_POSITION, pause_on_combat=False, log=False),
        ],
    )

    return BT.Sequence(
        name="Collect Reward And Return To Arbor",
        children=[
            BT.Selector(name='Resolve Inside Reward', children=[already_in_arbor, reward_collected_inside, reward_not_collected_inside]),
            BT.LogMessage(message='Waiting for the end-of-dungeon countdown and the return to Arbor Bay.', module_name=MODULE_NAME),
            BT.WaitForMapLoad(map_id=ARBOR_BAY, timeout_ms=end_countdown_timeout_ms),
            BT.WaitUntilOnExplorable(timeout_ms=30000),
            BT.Wait(2000),
            BT.LogMessage(message='The party has returned to Arbor Bay. Preparing the next dungeon run.', module_name=MODULE_NAME),
            ShardsTrapMove(SHANDRA_APPROACH,pause_on_combat=False,log=False),
        ],
    )


# endregion


# region 28 | Planner sequence, tooltip, and runtime entry point

# Composition is intentionally separated from runtime BT builders. Each
# factory returns one checkpoint, or a list of individual waypoint checkpoints.
# Never group the returned steps into one BT.Sequence: wipe recovery relies on
# these exact names and on the original order.

def _travel_planner_steps() -> list[Step]:
    """Travel from Vlox to Shandra and enter Shards of Orr."""
    return [
        # Travel and quest setup
        ("Travel To Shandra - Start", TravelToShandraStart),
        *_walk_point_steps(
            "Travel To Shandra",
            ARBOR_BAY,
            ARBOR_TO_SHANDRA_PATH,
            pause_on_combat=True,
            skip_if_in_maps=(SOO_LEVEL_1,),
        ),
        (f"Travel To Shandra - Point {len(ARBOR_TO_SHANDRA_PATH) + 1:02d}", TravelToShandraFinalPoint),
        ("Handle Shandra Quest", HandleShandraQuest),
        ("Enter Shards Of Orr", EnterShardsOfOrr),
    ]


def _level1_planner_steps() -> list[Step]:
    """Floor 1 route, blessing, main door and exit."""
    return [
        # Level 1: blessing, two routes, door, exit
        ("Level 1 Start", Level1_Start),
        *_clear_point_steps("Level 1 First Route", SOO_LEVEL_1, L1_PATH, skip_if_in_maps=(SOO_LEVEL_2, SOO_LEVEL_3)),
        ("Level 1 Open Door", Level1_OpenDoor),
        *_clear_point_steps("Level 1 Route To Level 2", SOO_LEVEL_1, L1_PATH_AFTER_DOOR[:-1], skip_if_in_maps=(SOO_LEVEL_2, SOO_LEVEL_3)),
        (f"Level 1 Route To Level 2 - Point {len(L1_PATH_AFTER_DOOR):02d}", Level1_EnterLevel2),
    ]


def _level2_planner_steps() -> list[Step]:
    """Floor 2 torch/vanquish paths, brazier rooms and lock."""
    return [
        # Level 2: torch mechanics, two brazier routes, final lock
        ("Level 2 Start", Level2_Start),
        ("Level 2 First Torch Approach", Level2_FirstTorchApproach),
        *_torch_point_steps("Level 2 First Torch Drop Route", SOO_LEVEL_2, L2_FIRST_TORCH_DROP_POINT_PATH, pause_on_combat=True, skip_if_in_maps=(SOO_LEVEL_3,)),
        ("Level 2 First Torch Fight", Level2_FirstTorchFight),
        *_torch_point_steps("Level 2 First Brazier Approach", SOO_LEVEL_2, [Vec2f(-9404.44, -17963.49), Vec2f(-11303.00, -14596.00)], pause_on_combat=True, skip_if_in_maps=(SOO_LEVEL_3,)),
        ("Level 2 Brazier Route 1", Level2_BrazierRoute1),
        ("Level 2 Prepare Room 2", Level2_PrepareRoom2),
        *_torch_point_steps("Level 2 Route To Room 2 Drop", SOO_LEVEL_2, L2_TO_ROOM2_DROP, clear_area_radius=Range.Area.value, pause_on_combat=True, skip_if_in_maps=(SOO_LEVEL_3,)),
        *_torch_point_steps("Level 2 Route Back To Room 2 Torch", SOO_LEVEL_2, L2_RETURN_TO_ROOM2_TORCH_PATH, skip_if_in_maps=(SOO_LEVEL_3,)),
        *_torch_point_steps("Level 2 Room 2", SOO_LEVEL_2, L2_ROOM2_PATH, move_tolerance=150.0, skip_if_in_maps=(SOO_LEVEL_3,)),
        *_torch_point_steps("Level 2 Room 2 Final Fight", SOO_LEVEL_2, [Vec2f(-4245.2, -2101.0)], skip_if_in_maps=(SOO_LEVEL_3,)),
        ("Level 2 Brazier Route 2", Level2_BrazierRoute2),
        ("Level 2 Clear Room 2", Level2_ClearRoom2),
        *_clear_point_steps("Level 2 Route To Dungeon Lock", SOO_LEVEL_2, L2_PATH_TO_LOCK, pause_on_combat=True, skip_if_in_maps=(SOO_LEVEL_3,)),
        ("Level 2 Open Dungeon Lock", Level2_OpenDungeonLock),
        *_walk_point_steps("Level 2 Exit Route", SOO_LEVEL_2, L2_EXIT_PATH[:-1], pause_on_combat=False, skip_if_in_maps=(SOO_LEVEL_3,)),
        (f"Level 2 Exit Route - Point {len(L2_EXIT_PATH):02d}", Level2_EnterLevel3),
    ]


def _level3_planner_steps() -> list[Step]:
    """Floor 3, restart-safe Brigant, Fendi and the final chest."""
    return [
        # Level 3: early steps can be skipped after a shrine recovery when
        # the boss-route-unlocked marker has already been recorded.
        *[
            _skip_if_level3_boss_route_unlocked(step_name, factory)
            for step_name, factory in [
                ("Level 3 Start", Level3_Start),
                *_clear_point_steps("Level 3 Main Route", SOO_LEVEL_3, L3_MAIN_PATH),
                *_clear_point_steps("Level 3 Brigant Room Route", SOO_LEVEL_3, L3_BRIGANT_ROOM),
                *_walk_point_steps("Level 3 Torch Route", SOO_LEVEL_3, L3_PATH_TO_TORCH, pause_on_combat=False),
                ("Level 3 Torch And Braziers", Level3_TorchAndBraziers),
                ("Level 3 Brigant", Level3_Brigant),
            ]
        ],
        # Fendi route and final chest stay outside the early-route skip.
        ("Level 3 Brigant Door", Level3_BrigantDoor),
        *_clear_point_steps("Level 3 Route To Fendi", SOO_LEVEL_3, L3_FENDI_PATH, clear_area_radius=Range.Area.value, pause_on_combat=True),
        ("Level 3 Fendi Boss Fight", Level3_FendiFight),
        ("Level 3 Chest", Level3_Chest),
    ]


def get_execution_steps() -> list[Step]:
    """Assemble existing BT checkpoints without changing their order or names."""
    return [
        ("Initialize Bot", lambda: run.initialize(torch.reset())),
        ("Prepare Party And Supplies", PreparePartyAndSupplies),
        *_travel_planner_steps(),
        *_level1_planner_steps(),
        *_level2_planner_steps(),
        *_level3_planner_steps(),
        # End-of-run rewards, maintenance, and next-run state.
        ("Collect Reward And Return To Arbor", CollectRewardAndReturnToArbor),
        ("Resolve Shandra Quest", ResolveShandraQuestAfterRun),
        ("Inventory Check And Maintenance", run.check_bags),
        ("Prepare Next Dungeon Run", PrepareNextDungeonRun),
    ]

# region | Shards-local follower flame protection
# Followers run only this guard, never a second dungeon planner. The leader
# enables the existing Shards widget on party accounts through Messaging.
_SHARDS_FLAME_OWNER = 'Shards of Orr BT: flame hold'
_SHARDS_FLAME_RADIUS = 1400.0
_shards_flame_warning_times: dict[str, float] = {}
_shards_guard_enabled_for: set[tuple[int, str]] = set()
_shards_next_enable_check_s = 0.0


def _shards_flame_warning(key: str, message: str) -> None:
    now = time.monotonic()
    if now - _shards_flame_warning_times.get(key, -100.0) >= 5.0:
        _shards_flame_warning_times[key] = now
        PySystem.Console.Log(MODULE_NAME, message, PySystem.Console.MessageType.Warning)


class _ShardsFollowerFlameHold:
    """Per-client GID 8143 latch; no shared HeroAI runtime hook."""

    def __init__(self) -> None:
        self._agent_id = 0
        self._next_scan_s = 0.0
        self._next_stop_s = 0.0
        self._missing_since_s: float | None = None
        self._lease_requested = False

    def release(self) -> None:
        if self._lease_requested:
            try:
                release_hero_ai_lease(str(Player.GetAccountEmail() or ''), _SHARDS_FLAME_OWNER)
            except Exception as exc:
                _shards_flame_warning('release', f'[FlameHold] Release failed; lease will expire: {exc}')
        if self._agent_id:
            PySystem.Console.Log(MODULE_NAME, '[FlameHold] Local follower hold released.', PySystem.Console.MessageType.Info)
        self._agent_id = 0
        self._lease_requested = False
        self._missing_since_s = None
        self._next_scan_s = 0.0
        self._next_stop_s = 0.0

    def tick(self) -> None:
        now = time.monotonic()
        if now < self._next_scan_s:
            return
        self._next_scan_s = now + 0.15
        try:
            if (not Map.IsMapReady() or Map.IsMapLoading()
                    or int(Map.GetMapID() or 0) != SOO_LEVEL_3
                    or not Party.IsPartyLoaded() or Party.IsPartyLeader()):
                self.release()
                return
            player_id = int(Player.GetAgentID() or 0)
            if player_id <= 0 or Agent.IsDead(player_id):
                self.release()
                return
            px, py = Player.GetXY()
            current = (float(px), float(py))
            if self._agent_id:
                agent = Agent.GetAgentByID(self._agent_id)
                if agent is None:
                    # Brief gaps in agent data do not prematurely release the latch.
                    if self._missing_since_s is None:
                        self._missing_since_s = now
                    elif now - self._missing_since_s >= 5.0:
                        _shards_flame_warning('missing', '[FlameHold] Trap data unavailable for 5s; releasing the hold.')
                        self.release()
                        return
                else:
                    self._missing_since_s = None
                    if not (int(getattr(agent, 'name_properties', 0) or 0) & SHARDS_TRAP_ACTIVE_BIT):
                        self.release()
                        return
            else:
                nearest = min(
                    (trap for trap in _shards_known_traps(active_only=True)
                     if int(trap['gadget_id']) == 8143),
                    key=lambda trap: math.dist(current, (float(trap['x']), float(trap['y']))),
                    default=None,
                )
                if nearest is None:
                    return
                distance = math.dist(current, (float(nearest['x']), float(nearest['y'])))
                if distance > _SHARDS_FLAME_RADIUS:
                    return
                self._agent_id = int(nearest['agent_id'])
                PySystem.Console.Log(MODULE_NAME, f'[FlameHold] GID 8143 ON at {distance:.0f}u; requesting local pause.', PySystem.Console.MessageType.Info)

            try:
                acquire_hero_ai_lease(str(Player.GetAccountEmail() or ''), _SHARDS_FLAME_OWNER, 2000)
            except Exception as exc:
                _shards_flame_warning('api', f'[FlameHold] HeroAI lease unavailable; retrying pause: {exc}')
                return
            if not self._lease_requested:
                PySystem.Console.Log(MODULE_NAME, '[FlameHold] Local HeroAI paused through Messaging.', PySystem.Console.MessageType.Info)
            self._lease_requested = True
            if now >= self._next_stop_s:
                # Normal Move is raw on main and remains raw by default in #253.
                Player.Move(current[0], current[1])
                self._next_stop_s = now + 0.30
        except Exception as exc:
            _shards_flame_warning('tick', f'[FlameHold] Local guard failed: {exc}')


_shards_follower_flame_hold = _ShardsFollowerFlameHold()


def _enable_shards_follower_guards(tree: BottingTree) -> None:
    global _shards_next_enable_check_s
    if not tree.IsStarted() or not tree.IsMultiAccountMode():
        _shards_guard_enabled_for.clear()
        _shards_next_enable_check_s = 0.0
        return
    now = time.monotonic()
    if now < _shards_next_enable_check_s:
        return
    _shards_next_enable_check_s = now + 2.0
    try:
        if not Map.IsMapReady() or Map.IsMapLoading() or not Party.IsPartyLoaded() or not Party.IsPartyLeader():
            return
        map_id = int(Map.GetMapID() or 0)
        if map_id not in (SOO_LEVEL_1, SOO_LEVEL_2, SOO_LEVEL_3):
            _shards_guard_enabled_for.clear()
            return
        from py4gw.engine.bot_building.steps.behaviour_trees.shared import account_emails_in_local_party
        sender = str(Player.GetAccountEmail() or '').strip()
        if not sender:
            return
        for email in account_emails_in_local_party(include_self=False):
            key = (map_id, email)
            if key in _shards_guard_enabled_for:
                continue
            # WidgetManager resolves the script's exact plain filename (no .py).
            index = GLOBAL_CACHE.ShMem.SendMessage(sender, email, SharedCommandType.EnableWidget,
                (0.0, 0.0, 0.0, 0.0), ('Shards Of Orr BT', '', '', ''))
            if index >= 0:
                _shards_guard_enabled_for.add(key)
            else:
                _shards_flame_warning('enable:' + email, '[FlameHold] Could not queue follower widget activation; retrying.')
    except Exception as exc:
        _shards_flame_warning('enable', f'[FlameHold] Follower widget activation failed: {exc}')


def on_disable() -> None:
    # Normal stop/disable restores the snapshot; a crashed or unloaded guard
    # also stops renewing its bounded Messaging lease.
    _shards_follower_flame_hold.release()
    _shards_guard_enabled_for.clear()


# endregion


def main() -> None:
    # A follower must never run a second dungeon plan: its widget only holds on to the flame.
    if not run.is_started:
        if not Map.IsMapReady() or Map.IsMapLoading() or not Party.IsPartyLoaded():
            _shards_follower_flame_hold.release()
            return
        if not Party.IsPartyLeader():
            _shards_follower_flame_hold.tick()
            return
    _shards_follower_flame_hold.release()
    run.main(get_execution_steps)
    _enable_shards_follower_guards(run.tree)


# endregion


if __name__ == "__main__":
    main()
