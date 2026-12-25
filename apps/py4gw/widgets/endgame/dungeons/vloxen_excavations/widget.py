from __future__ import annotations

from collections.abc import Callable
from collections.abc import Sequence
from functools import partial
from typing import TypeVar

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import PathPoint
from py4gw.engine.bot_building.botting_tree.steps.route_points import Step
from py4gw.engine.bot_building.botting_tree.steps.route_points import clear_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import map_guarded_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import point_steps
from py4gw.engine.bot_building.team.accounts import active_accounts
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Map import Map
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.endgame.dungeons._shared.bundle import CombatBundle
from py4gw.widgets.endgame.dungeons._shared.multibox_run import MultiboxDungeonRun
from py4gw.widgets.endgame.dungeons._shared.run_statistics import TrackedDrop

_SkillEntry = TypeVar("_SkillEntry")


MODULE_NAME = 'Vloxen Excavations BT'
INI_PATH = 'Widgets/Automation/Bots/Missions/Dungeons/Vloxen Excavations BT'
INI_FILENAME = 'Vloxen_Excavations_BT.ini'

DUNGEON_MAPS = (604, 605, 606)
QUEST_ID = 0x33C
DUNGEON_KEY_MODEL_ID = 25410
BOSS_KEY_MODEL_ID = 25416
MASTER_GEAR_MODEL_ID = 5717


# ---------------------------------------------------------------------------
# Level 2 Master Gear bundle handling
# Carry the Master Gear while travelling, drop it only when combat starts,
# then recover the bundle before the planner advances.
# ---------------------------------------------------------------------------

master_gear = CombatBundle(MODULE_NAME, "Master Gear", (MASTER_GEAR_MODEL_ID,), combat_radius=Range.Earshot.value)


def _clear_with_master_gear(point: PathPoint, name: str, *, at_gearbox: bool = False) -> BehaviorTree:
    combat = partial(clear_point, point, name, clear_area_radius=Range.Earshot.value, pause_on_combat=True, move_tolerance=150.0)
    return BT.Sequence(
        name=name,
        children=[
            master_gear.fight(name, combat),
            master_gear.pick_up_if_dropped(may_be_used_up=at_gearbox),
            WaitForRecoverablePartyDeaths(name),
        ],
    )


def _master_gear_point_steps(
    prefix: str, map_id: int, points: Sequence[Vec2f], later_maps: Sequence[int]
) -> list[Step]:
    """At the last two points the gear is used on the gearbox, so it may be gone."""
    at_gearbox = partial(_clear_with_master_gear, at_gearbox=True)
    return [
        *point_steps(prefix, map_id, points[:-2], _clear_with_master_gear, skip_if_in_maps=later_maps),
        *point_steps(
            prefix, map_id, points[-2:], at_gearbox, skip_if_in_maps=later_maps, first_number=max(1, len(points) - 1)
        ),
    ]


# ---------------------------------------------------------------------------
# Party resurrection progression guard
# ---------------------------------------------------------------------------

_RESURRECTION_SKILL_NAMES = (
    "Resurrection_Signet", "Resurrect", "Rebirth", "Restore_Life",
    "Resurrection_Chant", "Flesh_of_My_Flesh", "Death_Pact_Signet",
    "Renew_Life", "Signet_of_Return", "Sunspear_Rebirth_Signet",
    "Vengeance", "Lively_Was_Naomei", "We_Shall_Return",
)
_ONE_SHOT_RESURRECTION_SKILL_NAMES = (
    "Resurrection_Signet", "Signet_of_Return", "Sunspear_Rebirth_Signet",
)
_resurrection_skill_cache: tuple[set[int], set[int]] | None = None


def _resurrection_skill_sets() -> tuple[set[int], set[int]]:
    global _resurrection_skill_cache
    if _resurrection_skill_cache is None:
        def _resolve(names: Sequence[str]) -> set[int]:
            ids: set[int] = set()
            for name in names:
                try:
                    skill_id = int(GLOBAL_CACHE.Skill.GetID(name) or 0)
                except Exception:
                    skill_id = 0
                if skill_id > 0:
                    ids.add(skill_id)
            return ids

        _resurrection_skill_cache = (
            _resolve(_RESURRECTION_SKILL_NAMES),
            _resolve(_ONE_SHOT_RESURRECTION_SKILL_NAMES),
        )
    return _resurrection_skill_cache


def _party_player_agent_ids() -> set[int]:
    result: set[int] = set()
    try:
        for member in GLOBAL_CACHE.Party.GetPlayers() or []:
            login = int(getattr(member, "login_number", 0) or 0)
            agent_id = int(
                GLOBAL_CACHE.Party.Players.GetAgentIDByLoginNumber(login) or 0
            ) if login > 0 else 0
            if agent_id > 0:
                result.add(agent_id)
    except Exception:
        pass
    return result


def _dead_party_member_ids() -> list[int]:
    if not Map.IsExplorable():
        return []
    try:
        if not GLOBAL_CACHE.Party.IsPartyLoaded():
            return []
    except Exception:
        return []

    agent_ids = _party_player_agent_ids()
    for getter in (GLOBAL_CACHE.Party.GetHeroes, GLOBAL_CACHE.Party.GetHenchmen):
        try:
            for member in getter() or []:
                agent_id = int(getattr(member, "agent_id", 0) or 0)
                if agent_id > 0:
                    agent_ids.add(agent_id)
        except Exception:
            pass

    dead: list[int] = []
    for agent_id in sorted(agent_ids):
        try:
            if Agent.IsDead(agent_id):
                dead.append(agent_id)
        except Exception:
            pass
    return dead


def _skill_entries_can_resurrect(
    entries: Sequence[_SkillEntry],
    skill_id_fn: Callable[[_SkillEntry], int],
    recharge_fn: Callable[[_SkillEntry], float],
) -> bool:
    resurrection_ids, one_shot_ids = _resurrection_skill_sets()
    for entry in entries:
        try:
            skill_id = int(skill_id_fn(entry) or 0)
        except Exception:
            continue
        if skill_id not in resurrection_ids:
            continue
        if skill_id not in one_shot_ids:
            return True
        try:
            if float(recharge_fn(entry) or 0.0) <= 0.0:
                return True
        except Exception:
            return True
    return False


def _local_player_can_resurrect() -> bool:
    player_id = int(Player.GetAgentID() or 0)
    try:
        if player_id <= 0 or Agent.IsDead(player_id):
            return False
    except Exception:
        return False

    slots = tuple(range(1, 9))
    return _skill_entries_can_resurrect(
        slots,
        lambda slot: int(GLOBAL_CACHE.SkillBar.GetSkillIDBySlot(int(slot)) or 0),
        lambda slot: float(
            getattr(GLOBAL_CACHE.SkillBar.GetSkillData(int(slot)), "recharge", 0) or 0
        ),
    )


def _living_hero_can_resurrect() -> bool:
    for hero_position in range(1, 8):
        try:
            agent_id = int(
                GLOBAL_CACHE.Party.Heroes.GetHeroAgentIDByPartyPosition(hero_position) or 0
            )
            if agent_id <= 0 or Agent.IsDead(agent_id):
                continue
            skillbar = GLOBAL_CACHE.SkillBar.GetHeroSkillbar(hero_position) or []
        except Exception:
            continue

        if _skill_entries_can_resurrect(
            tuple(skillbar),
            lambda skill: int(getattr(getattr(skill, "id", None), "id", 0) or 0),
            lambda skill: float(
                (getattr(skill, "get_recharge")() if callable(getattr(skill, "get_recharge", None))
                 else getattr(skill, "get_recharge", 0)) or 0
            ),
        ):
            return True
    return False


def _living_multibox_can_resurrect() -> bool:
    party_ids = _party_player_agent_ids()
    local_id = int(Player.GetAgentID() or 0)
    map_id = int(Map.GetMapID() or 0)

    for account in active_accounts():
        agent_data = getattr(account, "AgentData", None)
        if agent_data is None:
            continue
        agent_id = int(getattr(agent_data, "AgentID", 0) or 0) if agent_data else 0
        if agent_id <= 0 or agent_id == local_id or agent_id not in party_ids:
            continue

        account_map = int(
            getattr(getattr(agent_data, "Map", None), "MapID", 0) or 0
        )
        if map_id > 0 and account_map > 0 and account_map != map_id:
            continue

        try:
            alive = bool(agent_data.Is_Alive)
        except Exception:
            alive = float(
                getattr(getattr(agent_data, "Health", None), "Current", 0) or 0
            ) > 0.0
        if not alive:
            continue

        skills = tuple(getattr(getattr(agent_data, "Skillbar", None), "Skills", ()) or ())
        if _skill_entries_can_resurrect(
            skills,
            lambda skill: int(getattr(skill, "Id", 0) or 0),
            lambda skill: float(getattr(skill, "Recharge", 0) or 0),
        ):
            return True
    return False


def _party_has_resurrection_provider() -> bool:
    return (
        _local_player_can_resurrect()
        or _living_multibox_can_resurrect()
        or _living_hero_can_resurrect()
    )


def WaitForRecoverablePartyDeaths(name: str) -> BehaviorTree:
    """Wait on a dead ally only while somebody living can still resurrect."""
    waiting = False
    last_dead: tuple[int, ...] = ()

    def _tick(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        nonlocal waiting, last_dead
        dead = tuple(_dead_party_member_ids())

        if not dead:
            if waiting:
                PySystem.Console.Log(
                    MODULE_NAME,
                    f"[PartyGuard] {name}: party alive; continuing.",
                    PySystem.Console.MessageType.Success,
                )
            waiting = False
            last_dead = ()
            return BehaviorTree.NodeState.SUCCESS

        if not _party_has_resurrection_provider():
            PySystem.Console.Log(
                MODULE_NAME,
                f"[PartyGuard] {name}: dead={list(dead)}, no resurrection available; continuing.",
                PySystem.Console.MessageType.Warning,
            )
            waiting = False
            last_dead = ()
            return BehaviorTree.NodeState.SUCCESS

        if not waiting or dead != last_dead:
            PySystem.Console.Log(
                MODULE_NAME,
                f"[PartyGuard] {name}: waiting for resurrection; dead={list(dead)}.",
                PySystem.Console.MessageType.Warning,
            )
        waiting = True
        last_dead = dead
        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name=f"{name} - Recoverable Party Death Guard",
            action_fn=_tick,
            aftercast_ms=250,
        )
    )

def _guarded_step(
    name: str,
    map_id: int,
    child_builder: Callable[[], BehaviorTree],
    skip_if_in_maps: Sequence[int] = (),
) -> tuple[str, Callable[[], BehaviorTree]]:
    """Build one named planner step guarded by its dungeon floor."""
    def _build() -> BehaviorTree:
        return map_guarded_point(
            name=name,
            map_id=map_id,
            child=child_builder(),
            skip_if_in_maps=skip_if_in_maps,
        )
    return name, _build


def _walk(point: PathPoint, _name: str) -> BehaviorTree:
    return BT.Move(point, pause_on_combat=False, tolerance=200.0, log=False)


def _clear(point: PathPoint, name: str) -> BehaviorTree:
    return BT.Sequence(
        name=name,
        children=[
            clear_point(
                point, name, clear_area_radius=Range.Earshot.value, pause_on_combat=True, move_tolerance=150.0
            ),
            WaitForRecoverablePartyDeaths(name),
        ],
    )


_clear_point_steps = partial(point_steps, build=_clear)


UMBRAL_GROTTO = 639
VLOXEN_L1 = 604
VLOXEN_L2 = 605
VLOXEN_L3 = 606

run = MultiboxDungeonRun(
    name=MODULE_NAME,
    settings=Settings(f"{INI_PATH}/{INI_FILENAME}", "global"),
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/vloxen.png",
    dungeon_maps=(VLOXEN_L1, VLOXEN_L2, VLOXEN_L3),
    drops=(TrackedDrop("Glacial Blades", 2474),),
    go_to_merchant=lambda _key: BT.LeaveParty(),
)
ZOLDARK_CHEST_GADGET_ID = 8930

L1_ROUTE_A = [Vec2f(-14012.69, 17499.42), Vec2f(-13940.80, 14189.62), Vec2f(-15562.73, 12802.01), Vec2f(-15866.67, 12077.89), Vec2f(-16674.63, 11373.40), Vec2f(-17888.89, 8412.45), Vec2f(-15903.08, 7179.44), Vec2f(-16412.41, 5098.74),]
L1_ROUTE_B = [Vec2f(-17947.12, 362.90), Vec2f(-17453.41, -1710.54), Vec2f(-17048.75, -4133.35), Vec2f(-17400.95, -7678.41), Vec2f(-15420.14, -9642.28),]
L1_ROUTE_C = [Vec2f(-11938.26, -10147.11), Vec2f(-9661.54, -8094.25), Vec2f(-8263.11, -8681.05), Vec2f(-7779.47, -9563.11), Vec2f(-7015.26, -10162.46), Vec2f(-6277.48, -10446.44), Vec2f(-5766.41, -11150.74)]
L2_ROUTE_2 = [Vec2f(9272.21, 18650.75), Vec2f(9357.84, 17255.71), Vec2f(10692.47, 17235.91), Vec2f(9373.50, 17102.35), Vec2f(7753.37, 16823.10)]
L2_ROUTE_3 = [Vec2f(7263.72, 14475.96), Vec2f(8239.53, 12474.26), Vec2f(6443.35, 10855.06), Vec2f(5937.82, 9730.58), Vec2f(6718.14, 7955.17), Vec2f(7185.29, 6997.63), Vec2f(6778.87, 6530.81), Vec2f(6272.23, 5274.37), Vec2f(5962.67, 4599.72), Vec2f(4811.26, 3809.84), Vec2f(4363.93, 3114.47),]
L2_ROUTE_4 = [Vec2f(5975.64, 1657.54), Vec2f(7019.73, 1388.40), Vec2f(9097.66, 2302.15), Vec2f(11002.14, 2834.40), Vec2f(11598.77, 1514.75), Vec2f(12591.34, 826.54), Vec2f(13339.67, 736.97), Vec2f(13349.67, 756.97), Vec2f(11986.45, 1082.84), Vec2f(11334.95, 2398.49),]
L2_ROUTE_5 = [Vec2f(12259.09, 4419.84), Vec2f(11408.72, 5959.38), Vec2f(10575.46, 7052.96), Vec2f(10526.70, 9283.91), Vec2f(11008.47, 11289.71), Vec2f(10859.30, 12733.59), Vec2f(11111.02, 14245.50), Vec2f(11876.39, 14981.00), Vec2f(12886.33, 13917.00), Vec2f(13774.89, 13214.02), Vec2f(12447.64, 14130.26), Vec2f(13918.97, 13000.46),]
L2_ROUTE_6 = [Vec2f(14603.51, 11518.10), Vec2f(14848.56, 10721.82), Vec2f(14943.88, 10133.65), Vec2f(16288.51, 10017.23), Vec2f(16610.79, 11236.86), Vec2f(17450.86, 12110.67), Vec2f(17376.05, 13146.70), Vec2f(17731.17, 14903.24), Vec2f(17647.40, 16110.80), Vec2f(17119.44, 13801.64), Vec2f(17108.33, 11535.42), Vec2f(15757.00, 9195.92), Vec2f(15508.02, 7016.37), Vec2f(15127.75, 5611.38), Vec2f(15376.79, 4918.63), Vec2f(15649.25, 3954.62), Vec2f(17677.01, 1252.00)]
L2_ROUTE_7 = [Vec2f(17970.06, 5.71), Vec2f(17501.62, -2752.30), Vec2f(17051.55, -4762.02), Vec2f(17000.95, -6870.13)]
L3_ROUTE_2 = [Vec2f(-10391.98, -18317.89), Vec2f(-8342.72, -16899.33), Vec2f(-6496.76, -17201.72), Vec2f(-6507.50, -15145.49), Vec2f(-5693.61, -14118.42), Vec2f(-3188.40, -13957.91),]
L3_ROUTE_3 = [Vec2f(-738.81, -12194.23), Vec2f(-676.24, -10331.64), Vec2f(421.13, -7568.55), Vec2f(1209.92, -6534.67), Vec2f(1078.16, -4993.53), Vec2f(1290.89, -4647.87), Vec2f(825.54, -7097.56), Vec2f(-446.09, -9633.60), Vec2f(-710.72, -12101.01), Vec2f(-635.45, -13022.32)]
L3_BOSS_ROUTE = [Vec2f(-590.76, -13250.43), Vec2f(414.37, -14659.19), Vec2f(1571.07, -15311.25), Vec2f(1852.93, -15672.27)]


_L1_LATER_MAPS = (VLOXEN_L2, VLOXEN_L3)
_L2_LATER_MAPS = (VLOXEN_L3,)
_L2_GEARBOX_PHASES = (
    (L2_ROUTE_2, Vec2f(7399.38, 16863.55)),
    (L2_ROUTE_3, Vec2f(4103.38, 2812.96)),
    (L2_ROUTE_4, Vec2f(11634.61, 2337.24)),
    (L2_ROUTE_5, Vec2f(14124.39, 12534.04)),
)


def PrepareRun() -> BehaviorTree:
    already_inside = BT.Selector(name="Already Inside Vloxen", children=[BT.IsCurrentMap(map_id=m, log=False) for m in DUNGEON_MAPS])
    prepare = BT.Sequence(
        name="Prepare Vloxen Run",
        map_id_or_name=UMBRAL_GROTTO,
        random_travel=True,
        children=[
            run.check_bags(),
            run.create_party(),
            BT.AbandonQuest(quest_id=QUEST_ID, multi_account=True, include_self=True, timeout_ms=10_000, log=True),
            BT.MoveAndDialog(
                Vec2f(-24734.23, 11842.46),
                dialog_id=0x833C01,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(QUEST_ID, timeout_ms=15_000),
            run.set_difficulty(),
            run.restock(),
            run.supplies(False),
        ],
    )
    return BT.Selector(name="Prepare Run Or Resume", children=[already_inside, prepare])


def EnterVloxen() -> BehaviorTree:
    later = BT.Selector(name="Vloxen Already Entered", children=[BT.IsCurrentMap(map_id=m, log=False) for m in DUNGEON_MAPS])
    entry = BT.Sequence(
        name="Umbral Grotto To Vloxen",
        children=[
            run.supplies(False),
            BT.Move(Vec2f(-26428, 10433), pause_on_combat=False, log=False),
            BT.MoveAndExitMap(Vec2f(-25900, 10750), target_map_id=VLOXEN_L1, log=True),
            BT.WaitForMapLoad(map_id=VLOXEN_L1, timeout_ms=60_000),
            run.supplies(True),
        ],
    )
    return BT.Selector(name="Enter Vloxen", children=[later, entry])


def Level1_Start() -> BehaviorTree:
    return map_guarded_point(
        name="Level 1 Start",
        map_id=VLOXEN_L1,
        child=BT.Sequence(
            name="Vloxen Level 1 Start",
            children=[
                run.supplies(True),
                run.statistics.start_run(),
                run.statistics.count_before(),
                BT.AddModelToLootWhitelist(BOSS_KEY_MODEL_ID),
                BT.AddModelToLootWhitelist(DUNGEON_KEY_MODEL_ID),
                BT.MoveAndDialog(
                    Vec2f(-13833.55, 19224.39),
                    dialog_id=0x84,
                    multi_account=True,
                    log=True,
                ),
            ],
        ),
        skip_if_in_maps=(VLOXEN_L2, VLOXEN_L3),
    )


def Level2_Start() -> BehaviorTree:
    return map_guarded_point(
        name="Level 2 Start",
        map_id=VLOXEN_L2,
        child=BT.Sequence(
            name="Vloxen Level 2 Start",
            children=[
                run.statistics.start_floor(2),
                master_gear.prepare(),
                BT.AddModelToLootWhitelist(BOSS_KEY_MODEL_ID),
                BT.AddModelToLootWhitelist(DUNGEON_KEY_MODEL_ID),
                BT.MoveAndDialog(
                    Vec2f(8825.54, 19266.63),
                    dialog_id=0x84,
                    multi_account=True,
                    log=True,
                ),
            ],
        ),
        skip_if_in_maps=_L2_LATER_MAPS,
    )


def Level3_Start() -> BehaviorTree:
    return map_guarded_point(
        name="Level 3 Start",
        map_id=VLOXEN_L3,
        child=BT.Sequence(
            name="Vloxen Level 3 Start",
            children=[
                run.statistics.start_floor(3),
                BT.AddModelToLootWhitelist(BOSS_KEY_MODEL_ID),
                BT.AddModelToLootWhitelist(DUNGEON_KEY_MODEL_ID),
                BT.MoveAndDialog(
                    Vec2f(-12500.44, -17889.25),
                    dialog_id=0x84,
                    multi_account=True,
                    log=True,
                ),
            ],
        ),
    )


def Level3_OpenChest() -> BehaviorTree:
    return map_guarded_point(
        name="Level 3 Open Zoldark Chest",
        map_id=VLOXEN_L3,
        child=BT.Sequence(
            name="Open Zoldark's Chest",
            children=[
                BT.Move([Vec2f(2740, -15282), Vec2f(3600, -15985)]),
                run.statistics.finish_run(),
                run.supplies(False),
                BT.MoveAndInteractWithGadget(
                    gadget_id=ZOLDARK_CHEST_GADGET_ID,
                    pos=Vec2f(3594.00, -17518.00),
                    search_distance=700.0,
                    interaction_distance=Range.Nearby.value,
                    interaction_count=2,
                    interaction_interval_ms=1000,
                    account_settle_ms=3_000,
                    timeout_ms=90_000,
                    multi_account=True,
                    include_self=True,
                    log=True,
                    ignore_destination_npcs=False,
                    ignore_destination_gadgets=True,
                ),
                run.statistics.count_after(),
            ],
        ),
    )


def CollectDredgingReward() -> BehaviorTree:
    already_collected = BT.Sequence(
        name="Dredging Reward Already Collected",
        children=[
            BT.IsQuestState(quest_id=QUEST_ID, state="missing", log=False),
            BT.Succeeder("DredgingRewardAlreadyCollected"),
        ],
    )
    collect = BT.Sequence(
        name="Collect Dredging The Depths Reward",
        children=[
            BT.MoveAndDialog(
                Vec2f(-24725.55, 11821.42),
                dialog_id=0x833C07,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForQuestCleared(QUEST_ID, timeout_ms=15_000),

        ],
    )
    return BT.Selector(
        name="Resolve Dredging Reward",
        children=[already_collected, collect],
    )


def ReturnToUmbralAfterRun() -> BehaviorTree:
    """Return the party to Umbral Grotto after the dungeon chest."""
    return BT.Resign(
        wait_for_map_load=True,
        target_map_id=UMBRAL_GROTTO,
        multi_account=True,
        timeout_ms=10_000,
        log=True,
    )


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = [
        ("Initialize", run.initialize),
        ("Prepare Run", PrepareRun),
        ("Enter Vloxen", EnterVloxen),
        ("Level 1 Start", Level1_Start),
    ]

    # Level 1
    steps.extend(_clear_point_steps(
        "Level 1 Shrine 2 Route", VLOXEN_L1, L1_ROUTE_A,
        skip_if_in_maps=_L1_LATER_MAPS,
    ))
    steps.extend(_clear_point_steps(
        "Level 1 Shrine 3 Route", VLOXEN_L1, L1_ROUTE_B,
        skip_if_in_maps=_L1_LATER_MAPS,
    ))
    steps.extend(_clear_point_steps(
        "Level 1 Boss Key Route", VLOXEN_L1, L1_ROUTE_C,
        skip_if_in_maps=_L1_LATER_MAPS,
    ))
    steps.append(_guarded_step(
        "Level 1 Open Boss Lock", VLOXEN_L1,
        lambda: BT.MoveAndInteractWithGadget(
            pos=Vec2f(-2446.79, -15763.88), search_distance=1_000.0,
            interaction_distance=Range.Nearby.value, interaction_count=1,
            interaction_interval_ms=750, account_settle_ms=1_500,
            timeout_ms=30_000, multi_account=False, include_self=True, log=True,
        ),
        _L1_LATER_MAPS,
    ))
    steps.extend(point_steps(
        "Level 1 Exit Approach", VLOXEN_L1,
        [Vec2f(-2575.37, -17432.12), Vec2f(-2453.90, -18385.10)], _walk,
        skip_if_in_maps=_L1_LATER_MAPS,
    ))
    steps.append(_guarded_step(
        "Level 1 Enter Level 2", VLOXEN_L1,
        lambda: BT.Sequence(
            name="Enter Vloxen Level 2",
            children=[
                BT.MoveAndExitMap(Vec2f(-2150, -19800), target_map_id=VLOXEN_L2, log=True),
                BT.WaitForMapLoad(map_id=VLOXEN_L2, timeout_ms=60_000),
            ],
        ),
        _L1_LATER_MAPS,
    ))

    # Level 2
    steps.append(("Level 2 Start", Level2_Start))
    for index, (route, gearbox_pos) in enumerate(_L2_GEARBOX_PHASES, start=1):
        steps.extend(_master_gear_point_steps(
            f"Level 2 Gearbox {index} Route", VLOXEN_L2, route,
            _L2_LATER_MAPS,
        ))
        steps.append(_guarded_step(
            f"Level 2 Open Gearbox {index}", VLOXEN_L2,
            lambda pos=gearbox_pos: BT.MoveAndInteractWithGadget(
                pos=pos, search_distance=1_000.0,
                interaction_distance=Range.Nearby.value, interaction_count=1,
                interaction_interval_ms=750, account_settle_ms=1_500,
                timeout_ms=30_000, multi_account=False, include_self=True, log=True,
            ),
            _L2_LATER_MAPS,
        ))

    steps.extend(_clear_point_steps(
        "Level 2 Dungeon Key Route", VLOXEN_L2, L2_ROUTE_6[:5],
        skip_if_in_maps=_L2_LATER_MAPS,
    ))
    steps.append(_guarded_step(
        "Level 2 Open Dungeon Lock", VLOXEN_L2,
        lambda: BT.MoveAndInteractWithGadget(
            pos=Vec2f(16603.56, 11368.58), search_distance=1_000.0,
            interaction_distance=Range.Nearby.value, interaction_count=1,
            interaction_interval_ms=750, account_settle_ms=1_500,
            timeout_ms=30_000, multi_account=False, include_self=True, log=True,
        ),
        _L2_LATER_MAPS,
    ))
    steps.extend(_clear_point_steps(
        "Level 2 Keg Station Route", VLOXEN_L2, L2_ROUTE_6[5:10],
        skip_if_in_maps=_L2_LATER_MAPS,
    ))
    steps.append(_guarded_step(
        "Level 2 Take Dwarven Keg", VLOXEN_L2,
        lambda: BT.MoveAndInteractWithGadget(
            pos=Vec2f(17716.05, 16126.33), search_distance=1_000.0,
            interaction_distance=Range.Nearby.value, interaction_count=1,
            interaction_interval_ms=750, account_settle_ms=1_500,
            timeout_ms=30_000, multi_account=False, include_self=True, log=True,
        ),
        _L2_LATER_MAPS,
    ))
    steps.extend(point_steps(
        "Level 2 Carry Keg To Brittle Wall", VLOXEN_L2,
        [Vec2f(15394.34, 4834.77)], _walk,
        skip_if_in_maps=_L2_LATER_MAPS,
    ))
    steps.append(_guarded_step(
        "Level 2 Drop Keg At Brittle Wall", VLOXEN_L2,
        lambda: BT.DropBundle(log=True), _L2_LATER_MAPS,
    ))
    steps.extend(_clear_point_steps(
        "Level 2 Final Shrine Route", VLOXEN_L2, L2_ROUTE_6[10:],
        skip_if_in_maps=_L2_LATER_MAPS,
    ))
    steps.extend(_clear_point_steps(
        "Level 2 Exit Route", VLOXEN_L2, L2_ROUTE_7,
        skip_if_in_maps=_L2_LATER_MAPS,
    ))
    steps.append(_guarded_step(
        "Level 2 Enter Level 3", VLOXEN_L2,
        lambda: BT.Sequence(
            name="Enter Vloxen Level 3",
            children=[
                BT.MoveAndExitMap(Vec2f(19200, -6890), target_map_id=VLOXEN_L3, log=True),
                BT.WaitForMapLoad(map_id=VLOXEN_L3, timeout_ms=60_000),
            ],
        ),
        _L2_LATER_MAPS,
    ))

    # Level 3
    steps.append(("Level 3 Start", Level3_Start))
    steps.extend(_clear_point_steps("Level 3 Mid Shrine Route", VLOXEN_L3, L3_ROUTE_2))
    steps.extend(_clear_point_steps("Level 3 Boss Key And Lock Route", VLOXEN_L3, L3_ROUTE_3))
    steps.append(_guarded_step(
        "Level 3 Open Boss Lock", VLOXEN_L3,
        lambda: BT.MoveAndInteractWithGadget(
            pos=Vec2f(-495.66, -13095.34), search_distance=1_000.0,
            interaction_distance=Range.Nearby.value, interaction_count=1,
            interaction_interval_ms=750, account_settle_ms=1_500,
            timeout_ms=30_000, multi_account=False, include_self=True, log=True,
        ),
    ))
    steps.extend(_clear_point_steps("Level 3 Zoldark Arena", VLOXEN_L3, L3_BOSS_ROUTE))
    steps.append(_guarded_step(
        "Level 3 Clear Zoldark",
        VLOXEN_L3,
        lambda: BT.ClearEnemiesInArea(
            pos=Vec2f(1473.77, -16306.52),
            radius=Range.Spirit.value,
            allowed_alive_enemies=0,
            log=False,
        ),
    ))
    steps.extend([
        ("Level 3 Open Zoldark Chest", Level3_OpenChest),
        ("Return To Umbral Grotto", ReturnToUmbralAfterRun),
        ("Collect Dredging Reward", CollectDredgingReward),
    ])
    return steps


def main() -> None:
    run.main(get_execution_steps)


if __name__ == "__main__":
    main()
