from __future__ import annotations

import time
import unicodedata
from collections.abc import Callable
from functools import partial
from typing import Protocol
from typing import cast

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import PathPoint
from py4gw.engine.bot_building.botting_tree.steps.route_points import clear_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import point_steps
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as RoutinesBT
from py4gw.engine.bot_building.team.accounts import return_all_accounts
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.model_enums import GadgetModelID
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.game_data.model_enums import SpiritModelID
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.endgame.dungeons._shared.multibox_run import MultiboxDungeonRun
from py4gw.widgets.endgame.dungeons._shared.run_options import RunOptions
from py4gw.widgets.endgame.dungeons._shared.run_statistics import RunStatistics
from py4gw.widgets.endgame.dungeons._shared.run_statistics import RunTimer
from py4gw.widgets.endgame.dungeons._shared.run_statistics import TrackedDrop

MODULE_NAME = 'Voltaic Spear BT'
INI_PATH = 'Widgets/Automation/Bots/Farmers/Weapons/Voltaic Spear BT'
INI_FILENAME = 'Voltaic_Spear_BT.ini'

# Maps copied from Voltaic.au3 / Reforged map enums.
UMBRAL_GROTTO = 639
VERDANT_CASCADES = 566
SLAVERS_EXILE = 577
JUSTICIAR_THOMMIS_ROOM = 620

THOMMIS_DIALOG = 0x84
AGGRO_RADIUS = Range.Spellcast.value + 200.0
_DUNGEON_PRIORITY_ROLE_TERMS = (
    ('Priest', ('priest', 'pretre')),
    ('Defender', ('defender', 'defenseur')),
)
_DUNGEON_SPIRIT_MODEL_IDS = frozenset(int(model.value) for model in SpiritModelID)


# Typed views of the existing Core interfaces; no runtime replacement.
class _DungeonClearNode(Protocol):
    blackboard: dict[str, object]


class _DungeonTargeting(Protocol):
    def ChangeTarget(self, agent_id: int) -> None: ...

    def CallTarget(self, agent_id: int) -> None: ...

    def Interact(self, agent_id: int, call_target: bool) -> None: ...


THOMMIS_CHEST_GADGET_ID = int(
    GadgetModelID.CHEST_DUNGEON_SLAVERS_EXILE_JUSTICIAR_THOMMIS_ROOM.value
)


# Exact route from Voltaic.au3.
UMBRAL_EXIT_PATH = [(-23200.0, 7100.0), (-22735.0, 6339.0)]

VERDANT_PATH = [
    (-19887.0, 6074.0),
    (-10273.0, 3251.0),
    (-6878.0, -329.0),
    (-3041.0, -3446.0),
    (3571.0, -9501.0),
    (10764.0, -6448.0),
    (13063.0, -4396.0),
    (18054.0, -3275.0),
    (20966.0, -6476.0),
    (25298.0, -9456.0),
]

SLAVERS_PORTAL = (25729.0, -9360.0)
THOMMIS_ENTRY_PATH = [(-16797.0, 9251.0), (-17835.0, 12524.0)]
THOMMIS_ROOM_PORTAL = (-18300.0, 12527.0)
THOMMIS_NPC = (-12135.0, -18210.0)

THOMMIS_PATH_1 = [
    (-13500.0, -15750.0),
    (-12500.0, -15000.0),
    (-10400.0, -14800.0),
    (-11500.0, -13300.0),
    (-13400.0, -11500.0),
    (-13700.0, -9550.0),
    (-14100.0, -8600.0),
    (-15000.0, -7500.0),
    (-16500.0, -8000.0),
    (-18800.0, -7850.0),
]

THOMMIS_PATH_2 = [
    (-18500.0, -11500.0),
    (-17700.0, -12500.0),
    (-17500.0, -14250.0),
]

CHEST_POSITION = (-17461.0, -14258.0)

SETTINGS = Settings(f"{INI_PATH}/{INI_FILENAME}", "global")
DROPS = (TrackedDrop("Voltaic Spear", int(ModelID.Voltaic_Spear.value), total_key="TotalVoltaicSpears"),)

run = MultiboxDungeonRun(
    name=MODULE_NAME,
    settings=SETTINGS,
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/Voltaicspear.png",
    # Conset, pcons and summoning stones are only used in this room, never on the way there.
    dungeon_maps=(JUSTICIAR_THOMMIS_ROOM,),
    drops=DROPS,
    options=RunOptions(SETTINGS, section="Config", conset_key="UseConset", pcons_key="UsePcons"),
    statistics=RunStatistics(
        MODULE_NAME,
        "Voltaic Spear",
        SETTINGS,
        runs_key="TotalRuns",
        overall=RunTimer("Overall", "TotalSeconds", "BestSeconds", "WorstSeconds"),
        floors=(
            RunTimer("Verdant", "VerdantTotalSeconds", "VerdantBestSeconds", "VerdantWorstSeconds", "SplitRuns"),
            RunTimer("Thommis", "ThommisTotalSeconds", "ThommisBestSeconds", "ThommisWorstSeconds", "SplitRuns"),
        ),
        drops=DROPS,
    ),
    go_to_merchant=lambda key: BT.Sequence(
        name="Go To The Merchants In Umbral Grotto",
        children=[
            return_all_accounts(
                UMBRAL_GROTTO, "Umbral Grotto", (VERDANT_CASCADES, SLAVERS_EXILE, JUSTICIAR_THOMMIS_ROOM), key
            ),
            BT.LeaveParty(),
        ],
    ),
    default_heroes=(1, 14, 25, 4),
    window_size=(430, 390),
    upkeep={"enable_nearest_shrine_recovery": False},
)


def PrepareRun() -> BehaviorTree:
    return BT.Sequence(
        name='Prepare Voltaic Spear Run',
        map_id_or_name=UMBRAL_GROTTO,
        random_travel=True,
        hard_mode=None,
        children=[
            run.check_bags_in(UMBRAL_GROTTO),
            run.create_party(),
            run.set_difficulty(),
            run.restock(),
            run.supplies(False),
            RoutinesBT.Party.SetTitle(int(TitleID.Asuran.value), log=True),
            BT.LogMessage(
                'Party formed and selected supplies prepared.',
                MODULE_NAME,
            ),
        ],
    )


def ExitUmbralGrotto() -> BehaviorTree:
    return BT.MoveAndExitMap(
        UMBRAL_EXIT_PATH,
        target_map_id=VERDANT_CASCADES,
        timeout_ms=45_000,
        log=True,
    )


def StartVerdantCascades() -> BehaviorTree:
    return BT.Sequence(
        name='Start Verdant Cascades',
        children=[
            BT.IsCurrentMap(VERDANT_CASCADES, log=True),
            run.statistics.start_run(),
        ],
    )


def _normalized_agent_name(agent_id: int) -> str:
    name = Agent.GetNameByID(agent_id) or ''
    return ''.join(
        character
        for character in unicodedata.normalize('NFKD', name.casefold())
        if not unicodedata.combining(character)
    )


def _dungeon_enemy_priority(agent_id: int) -> tuple[int, str]:
    # Recheck decoded names, including the plural markers seen in the runtime log.
    name = _normalized_agent_name(agent_id).replace('[s]', '')
    # Hostile summons can have Enemy allegiance, so type checks alone are insufficient.
    if (
        Agent.IsSpirit(agent_id)
        or Agent.GetModelID(agent_id) in _DUNGEON_SPIRIT_MODEL_IDS
        or name.startswith(('esprit ', 'spirit of '))
        or name.endswith(' spirit')
    ):
        return len(_DUNGEON_PRIORITY_ROLE_TERMS) + 1, 'Spirit'
    if Agent.IsMinion(agent_id) or name in ('serviteur squelette', 'bone minion'):
        return len(_DUNGEON_PRIORITY_ROLE_TERMS) + 1, 'Minion'
    for rank, (role, terms) in enumerate(_DUNGEON_PRIORITY_ROLE_TERMS):
        if any(term in name for term in terms):
            return rank, role
    return len(_DUNGEON_PRIORITY_ROLE_TERMS), 'Nearest'


def _dungeon_enemies_in_area(
    point: tuple[float, float],
    radius: float,
) -> list[int]:
    radius_sq = float(radius) ** 2
    enemies: list[int] = []
    for agent_id in AgentArray.GetEnemyArray():
        if not Agent.IsAlive(agent_id):
            continue
        enemy_x, enemy_y = Agent.GetXY(agent_id)
        if (enemy_x - point[0]) ** 2 + (enemy_y - point[1]) ** 2 <= radius_sq:
            enemies.append(agent_id)
    return enemies


def _select_dungeon_clear_target(
    enemies: list[int],
    preferred_agent_id: int = 0,
) -> tuple[int, str] | None:
    if not enemies:
        return None
    player_x, player_y = Player.GetXY()
    candidates: list[tuple[int, int, float, int, str]] = []
    for agent_id in enemies:
        rank, role = _dungeon_enemy_priority(agent_id)
        enemy_x, enemy_y = Agent.GetXY(agent_id)
        distance_sq = (enemy_x - player_x) ** 2 + (enemy_y - player_y) ** 2
        # Preserve focus among equal-priority enemies, even if another is nearer.
        candidates.append((rank, int(agent_id != preferred_agent_id), distance_sq, agent_id, role))
    _, _, _, target_id, role = min(candidates)
    return target_id, role


def _dungeon_priority_clear_enemies(
    point: tuple[float, float],
    radius: float = AGGRO_RADIUS,
    interact_interval_ms: int = 750,
) -> BehaviorTree:
    """Own targeting only while this waypoint's movement has finished."""
    last_target_id = 0
    last_interact_ms = 0
    last_pause_reason = ''

    def _pause_reason(node: _DungeonClearNode) -> str:
        blackboard = node.blackboard
        player_id = Player.GetAgentID()
        if not player_id or not Agent.IsAlive(player_id):
            return 'player_dead'
        if bool(blackboard.get('PAUSE_MOVEMENT', False)):
            return 'external_pause'
        if Agent.IsCasting(player_id):
            return 'casting'
        index, message = GLOBAL_CACHE.ShMem.PreviewNextMessage(Player.GetAccountEmail())
        if (
            index != -1
            and message
            and message.Command == SharedCommandType.PickUpLoot
            and bool(getattr(message, 'Running', False))
        ):
            return 'loot_message_active'
        return ''

    def _clear(node: _DungeonClearNode) -> BehaviorTree.NodeState:
        nonlocal last_target_id, last_interact_ms, last_pause_reason
        blackboard = node.blackboard
        if bool(blackboard.get('USER_INTERRUPT_ACTIVE', False)):
            last_target_id = 0
            last_interact_ms = 0
            last_pause_reason = ''
            return BehaviorTree.NodeState.FAILURE

        pause_reason = _pause_reason(node)
        if pause_reason:
            if pause_reason != last_pause_reason:
                PySystem.Console.Log(
                    MODULE_NAME,
                    f'Dungeon priority clear paused due to {pause_reason}.',
                    PySystem.Console.MessageType.Info,
                )
            last_pause_reason = pause_reason
            return BehaviorTree.NodeState.RUNNING
        last_pause_reason = ''

        enemies = _dungeon_enemies_in_area(point, radius)
        blackboard['clear_area_enemy_count'] = len(enemies)
        blackboard['clear_area_center'] = point
        blackboard['clear_area_radius'] = radius
        blackboard['clear_area_allowed_alive_enemies'] = 0
        selected = _select_dungeon_clear_target(enemies, last_target_id)
        if selected is None:
            last_target_id = 0
            last_interact_ms = 0
            blackboard.pop('clear_area_target_id', None)
            PySystem.Console.Log(
                MODULE_NAME,
                f'Dungeon priority area clear at {point}.',
                PySystem.Console.MessageType.Success,
            )
            return BehaviorTree.NodeState.SUCCESS

        target_id, role = selected
        blackboard['clear_area_target_id'] = target_id
        now_ms = int(time.monotonic() * 1000.0)
        target_changed = target_id != last_target_id
        if not target_changed and now_ms - last_interact_ms < interact_interval_ms:
            return BehaviorTree.NodeState.RUNNING

        targeting = cast(_DungeonTargeting, Player)
        if Player.GetTargetID() != target_id:
            targeting.ChangeTarget(target_id)
        if target_changed:
            targeting.CallTarget(target_id)
            target_name = _normalized_agent_name(target_id) or f'agent {target_id}'
            target_x, target_y = Agent.GetXY(target_id)
            target_distance = ((target_x - point[0]) ** 2 + (target_y - point[1]) ** 2) ** 0.5
            reason = 'initial_target'
            previous_detail = ''
            if last_target_id:
                previous_alive = Agent.IsAlive(last_target_id)
                previous_distance_text = 'n/a'
                if not previous_alive:
                    reason = 'previous_not_alive'
                else:
                    previous_x, previous_y = Agent.GetXY(last_target_id)
                    previous_distance = ((previous_x - point[0]) ** 2 + (previous_y - point[1]) ** 2) ** 0.5
                    previous_distance_text = f'{previous_distance:.0f}'
                    if previous_distance > radius:
                        reason = 'previous_outside_radius'
                    elif last_target_id not in enemies:
                        reason = 'previous_missing_from_enemies'
                    else:
                        reason = 'priority_changed'
                previous_detail = (
                    f', previous_id={last_target_id}, previous_alive={previous_alive}'
                    f', previous_distance={previous_distance_text}'
                )
            PySystem.Console.Log(
                MODULE_NAME,
                f'Dungeon clear target -> {target_name} '
                f'(id={target_id}, model={Agent.GetModelID(target_id)}, role={role}, enemies={len(enemies)}, '
                f'waypoint={point}, distance={target_distance:.0f}/{radius:.0f}, '
                f'reason={reason}{previous_detail}).',
                PySystem.Console.MessageType.Info,
            )
        targeting.Interact(target_id, False)
        last_target_id = target_id
        last_interact_ms = now_ms
        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.ConditionNode(
            name='Clear Dungeon Enemies With Priority',
            condition_fn=_clear,
        )
    )


def _dungeon_priority_move_and_kill(
    point: PathPoint,
    *,
    clear_area_radius: float = AGGRO_RADIUS,
    pause_on_combat: bool | None = True,
    flag_heroes_to_waypoint: bool = False,
    move_tolerance: float = 175.0,
) -> BehaviorTree:
    """Like Shards' Fendi fight, give the clear phase exclusive target control."""
    center = (float(point.x), float(point.y)) if isinstance(point, Vec2f) else (float(point[0]), float(point[1]))
    return BT.Sequence(
        name='Move And Kill With Dungeon Target Priority',
        children=[
            BT.Move(
                point,
                pause_on_combat=pause_on_combat,
                tolerance=move_tolerance,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                log=False,
            ),
            _dungeon_priority_clear_enemies(center, radius=clear_area_radius),
            BT.Move(
                point,
                pause_on_combat=True,
                tolerance=400.0,
                flag_heroes_to_waypoint=flag_heroes_to_waypoint,
                log=False,
            ),
        ],
    )

_clear_point_steps = partial(point_steps, build=partial(clear_point, clear_area_radius=Range.Spellcast.value))


def _clear_thommis_point(point: PathPoint, _name: str) -> BehaviorTree:
    # Do not also run the stock clear: it would overwrite our target.
    return _dungeon_priority_move_and_kill(
        point, clear_area_radius=Range.Spellcast.value, pause_on_combat=None, move_tolerance=500.0
    )


def EnterSlaversExile() -> BehaviorTree:
    return BT.MoveAndExitMap(
        SLAVERS_PORTAL,
        target_map_id=SLAVERS_EXILE,
        timeout_ms=45_000,
        log=True,
    )


def EnterThommisRoom() -> BehaviorTree:
    entry = BT.MoveAndExitMap(
        THOMMIS_ROOM_PORTAL,
        target_map_id=JUSTICIAR_THOMMIS_ROOM,
        timeout_ms=45_000,
        log=True,
    )
    return BT.Sequence(
        name='Enter Thommis Room And Resume Consumables',
        children=[
            entry,
            BT.WaitUntilOnExplorable(timeout_ms=30_000),
            run.supplies(True),
        ],
    )


def StartThommisFight() -> BehaviorTree:
    return BT.Sequence(
        name='Start Thommis Fight',
        children=[
            BT.IsCurrentMap(JUSTICIAR_THOMMIS_ROOM, log=True),
            run.statistics.start_floor(2),
            run.statistics.count_before(),
            BT.MoveAndDialog(
                THOMMIS_NPC,
                THOMMIS_DIALOG,
                pause_on_combat=False,
                multi_account=False,
                log=True,
            ),
            BT.Wait(1_000),
        ],
    )


def OpenAndLootChest() -> BehaviorTree:
    return BT.Sequence(
        name='Open And Loot Thommis Chest',
        children=[
            BT.Move(
                CHEST_POSITION,
                pause_on_combat=True,
                tolerance=150.0,
                ignore_destination_obstacles=True,
                ignore_destination_npcs=False,
                ignore_destination_gadgets=True,
                log=True,
            ),
            BehaviorTree(
                BehaviorTree.WaitUntilNode(
                    name='Wait Until Stopped At Chest',
                    condition_fn=lambda: (
                        BehaviorTree.NodeState.RUNNING
                        if Agent.IsMoving(Player.GetAgentID())
                        else BehaviorTree.NodeState.SUCCESS
                    ),
                    timeout_ms=2_000,
                    throttle_interval_ms=100,
                )
            ),
            BT.Wait(125),
            # Include the final approach; exclude the chest interaction and loot.
            run.statistics.finish_run(),
            RoutinesBT.Agents.MoveAndInteractWithGadget(
                gadget_id=THOMMIS_CHEST_GADGET_ID,
                pos=CHEST_POSITION,
                search_distance=700.0,
                interaction_distance=Range.Nearby.value,
                interaction_count=2,
                interaction_interval_ms=1000,
                account_settle_ms=3000,
                timeout_ms=90000,
                multi_account=True,
                include_self=True,
                log=True,
            ),
            BT.Wait(8_000),
            run.statistics.count_after(),
        ],
    )

def ReturnToUmbralGrotto() -> BehaviorTree:
    return BT.Sequence(
        name="Return To Umbral Grotto",
        children=[
            run.supplies(False),
            BT.Resign(
                wait_for_map_load=True,
                target_map_name="Umbral Grotto",
                multi_account=True,
            ),
            BT.Wait(2_000),

        ],
    )


def _walk_to_point(point: PathPoint, _name: str) -> BehaviorTree:
    return BT.Move(point, pause_on_combat=False, tolerance=175.0, log=True)


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    return [
        ('Initialize Bot', run.initialize),
        ('Prepare Run', PrepareRun),
        ('Exit Umbral Grotto', ExitUmbralGrotto),
        ('Start Verdant Cascades', StartVerdantCascades),
        *_clear_point_steps("Verdant Cascades", VERDANT_CASCADES, VERDANT_PATH),
        ('Enter Slavers Exile', EnterSlaversExile),
        *point_steps('Slavers Approach', SLAVERS_EXILE, THOMMIS_ENTRY_PATH, _walk_to_point),
        ('Enter Thommis Room', EnterThommisRoom),
        ('Start Thommis Fight', StartThommisFight),
        *point_steps('Thommis Part 1', JUSTICIAR_THOMMIS_ROOM, THOMMIS_PATH_1, _clear_thommis_point),
        *point_steps('Thommis Part 2', JUSTICIAR_THOMMIS_ROOM, THOMMIS_PATH_2, _clear_thommis_point),
        ('Open And Loot Chest', OpenAndLootChest),
        ('Return To Umbral Grotto', ReturnToUmbralGrotto),
    ]


def main() -> None:
    run.main(get_execution_steps)


if __name__ == '__main__':
    main()
