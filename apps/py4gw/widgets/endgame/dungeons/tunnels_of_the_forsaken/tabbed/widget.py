from __future__ import annotations

from collections.abc import Callable
from collections.abc import Sequence
from functools import partial

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import PathPoint
from py4gw.engine.bot_building.botting_tree.steps.route_points import Step
from py4gw.engine.bot_building.botting_tree.steps.route_points import clear_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import map_guarded_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import point_steps
from py4gw.engine.bot_building.team.accounts import travel_all_accounts
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.widgets.endgame.dungeons._shared.bundle import CombatBundle
from py4gw.widgets.endgame.dungeons._shared.multibox_run import MultiboxDungeonRun
from py4gw.widgets.endgame.dungeons._shared.run_options import RunOptions
from py4gw.widgets.endgame.dungeons._shared.run_options import Toggle
from py4gw.widgets.endgame.dungeons._shared.run_statistics import RunStatistics
from py4gw.widgets.endgame.dungeons._shared.run_statistics import RunTimer
from py4gw.widgets.endgame.dungeons._shared.run_statistics import TrackedDrop
from py4gw.widgets.endgame.dungeons._shared.run_statistics import floor_timers

MODULE_NAME = 'Tunnels of the Forsaken BT'
INI_PATH = 'Widgets/Automation/Bots/Missions/Dungeons/Tunnels Of The Forsaken BT'
INI_FILENAME = 'Tunnels_Of_The_Forsaken_BT.ini'

DUNGEON_MAPS = (880, 881, 882)
QUEST_ID = 0x5B5


# Preferred non-Europe districts for multibox start travel, in fallback order.
# China/Japan intentionally use English (0), matching Map.TravelToDistrict().
START_DISTRICTS = (("International", (-2, 1, 0)), ("Chinese", (3, 1, 0)), ("Japanese", (4, 1, 0)))


# region Elemental Keystone bundle handling

ELEMENTAL_KEYSTONE_MODEL_ID = 38301

keystone = CombatBundle(MODULE_NAME, "Elemental Keystone", (ELEMENTAL_KEYSTONE_MODEL_ID,), combat_radius=Range.Earshot.value)


def _clear_with_keystone(point: PathPoint, name: str, *, at_door: bool = False) -> BehaviorTree:
    combat = partial(clear_point, point, name, clear_area_radius=Range.Earshot.value, pause_on_combat=True, move_tolerance=150.0)
    return BT.Sequence(
        name=name,
        children=[
            BottingTree.EnableCombatTree(),
            keystone.fight(name, combat),
            keystone.pick_up_if_dropped(may_be_used_up=at_door),
        ],
    )


def _keystone_point_steps(prefix: str, map_id: int, points: Sequence[Vec2f], later_maps: Sequence[int]) -> list[Step]:
    """At the last two points the keystone is used on the door, so it may be gone."""
    at_door = partial(_clear_with_keystone, at_door=True)
    return [
        *point_steps(prefix, map_id, points[:-2], _clear_with_keystone, skip_if_in_maps=later_maps),
        *point_steps(
            prefix, map_id, points[-2:], at_door, skip_if_in_maps=later_maps, first_number=len(points) - 1
        ),
    ]


# endregion


PIKEN_SQUARE = 40
YAKS_BEND = 134
TRAVELERS_VALE = 99
ASCALON_FOOTHILLS = 103
DIESSA_LOWLANDS = 13
THE_BREACH = 102
TUNNELS_L1 = 880
TUNNELS_L2 = 881
TUNNELS_L3 = 882
BOSS_KEY_MODEL_ID = 25416

# Standard Piken route.
BREACH_ROUTE = [Vec2f(21250.00, 3550.00), Vec2f(18850.00, -900.00), Vec2f(19200.00, -4200.00), Vec2f(18000.00, -1700.00)]

# Alternate 6-man route: Yak's Bend -> Traveler's Vale -> Ascalon Foothills
# -> Diessa Lowlands -> The Breach -> Tunnels of the Forsaken.
YAKS_BEND_EXIT = Vec2f(-50.0, 50.0)
TRAVELERS_VALE_ROUTE = [
    Vec2f(8314, -665),
    Vec2f(10992, -1368),
    Vec2f(10422, -4573),
    Vec2f(10861, -8173),
    Vec2f(10378, -12168),
    Vec2f(9148, -15153),
    Vec2f(9772, -17054),
    Vec2f(11364, -17119),
]
ASCALON_FOOTHILLS_ROUTE = [
    Vec2f(-6007, 6342),
    Vec2f(-7967, 4382),
    Vec2f(-5576, 1599),
    Vec2f(-2048, 2226),
    Vec2f(-844, 3446),
    Vec2f(-972, 5100),
    Vec2f(730, 5662),
    Vec2f(2528, 7284),
    Vec2f(4134, 6272),
    Vec2f(6247, 2887),
    Vec2f(3337, -3168),
    Vec2f(7257, -5301),
    Vec2f(7443, -7201),
]
DIESSA_LOWLANDS_ROUTE = [
    Vec2f(-20468, 13104),
    Vec2f(-17761, 10229),
    Vec2f(-17154, 7964),
    Vec2f(-14188, 4980),
    Vec2f(-12684, 6347),
    Vec2f(-9787, 5387),
    Vec2f(-5969, 5601),
    Vec2f(-1754, 4700),
    Vec2f(-439, 1678),
    Vec2f(6697, 1119),
    Vec2f(9574, -7291),
    Vec2f(11012, -10887),
    Vec2f(16213, -10721),
    Vec2f(20583, -13167),
    Vec2f(21988, -15070),
    Vec2f(24345, -15138),
]
SIX_MEN_BREACH_ROUTE = [
    Vec2f(-16044, 3993),
    Vec2f(-13150, 6208),
    Vec2f(-11685, 10031),
    Vec2f(-4167, 8636),
    Vec2f(-747, 3961),
    Vec2f(7971, 5118),
    Vec2f(9434, 3312),
    Vec2f(14556, 1437),
    Vec2f(17414, 2100),
    Vec2f(17711, -186),
    Vec2f(19609, -4005),
    Vec2f(18695, -2976),
    Vec2f(17688, -1284),
]
L1_OPENING = [Vec2f(-13102.00, -6841.00), Vec2f(-11660.00, -7585.00), Vec2f(-7836.00, -9115.00)]
L1_KEY_ROUTE = [Vec2f(-9672.00, -3286.00), Vec2f(-11186.00, -1788.00), Vec2f(-10727.00, -304.00), Vec2f(-8618.00, 3132.00),]
L2_ROUTE = [Vec2f(-2196.00, 12191.00), Vec2f(1228.00, 16292.00), Vec2f(-764.00, 17454.00), Vec2f(-643.00, 20296.00), Vec2f(-2584.00, 21152.00), Vec2f(-3558.00, 21554.00), Vec2f(-3788.00, 21873.00), Vec2f(-6974.00, 20808.00), Vec2f(-9017.00, 21345.00), Vec2f(-9967,21872),Vec2f(-11685,21978),  Vec2f(-16238.00, 17982.00), Vec2f(-16724.00, 15846.00), Vec2f(-13865.00, 17135.00), Vec2f(-12848.00, 18506.00), Vec2f(-10956.00, 19044.00), Vec2f(-9889.00, 18907.00), Vec2f(-8953.00, 18720.00), Vec2f(-7921.00, 18913.00), Vec2f(-7456.00, 18718.00), Vec2f(-6272.00, 17188.00), Vec2f(-5910.00, 14892.00), Vec2f(-7177.00, 13320.00), Vec2f(-10482.00, 14259.00), Vec2f(-10816.00, 15686.00), Vec2f(-12402.00, 15310.00), Vec2f(-14553.00, 12670.00), Vec2f(-16047.00, 10162.00), Vec2f(-16759.00, 7708.00), Vec2f(-16748.00, 5350.00)]
L3_ROUTE_A = [Vec2f(-11162.00, 3309.00), Vec2f(-10127.00, 2505.00), Vec2f(-17353.00, -952.00), Vec2f(-16397.00, -3496.00), Vec2f(-15176.00, -3768.00), Vec2f(-13875.00, -4543.00), Vec2f(-14111.00, -6232.00), Vec2f(-13875.00, -4543.00), Vec2f(-12599.00, -5454.00), Vec2f(-10724.00, -3552.00)]
L3_ROUTE_B = [Vec2f(-9820.00, -2108.00), Vec2f(-8166.00, 1081.00), Vec2f(-5090.00, -78.00), Vec2f(-6212.00, -2777.00)]
L3_BOSS_ROUTE = [Vec2f(-7771.00, -6279.00), Vec2f(-11025.00, -7480.00), Vec2f(-12939.00, -8238.00), Vec2f(-13836.00, -8918.00),]

SURFACE_TIMER = RunTimer(
    "Yak -> Dungeon", "surface_total_time", "surface_fastest", "surface_slowest", count_key="surface_runs"
)
SETTINGS = Settings(f"{INI_PATH}/{INI_FILENAME}", "global")
DROPS = (TrackedDrop("Eternal Blade", 1045),)

run = MultiboxDungeonRun(
    name=MODULE_NAME,
    settings=SETTINGS,
    icon="apps/py4gw/engine/basics/assets/textures/Module_Icons/forsaken.png",
    dungeon_maps=(TUNNELS_L1, TUNNELS_L2, TUNNELS_L3),
    drops=DROPS,
    options=RunOptions(
        SETTINGS, extra_toggles=(Toggle("SixMen", "6 men (Start from Yak's Bend)", on=False),)
    ),
    statistics=RunStatistics(
        MODULE_NAME,
        "Tunnels of the Forsaken",
        SETTINGS,
        floors=floor_timers(3),
        drops=DROPS,
        side_timers=(SURFACE_TIMER,),
    ),
    go_to_merchant=lambda _key: BT.LeaveParty(),
)


def _clear(point: PathPoint, name: str) -> BehaviorTree:
    return BT.Sequence(
        name=f"{name} - Combat Enabled",
        children=[
            BottingTree.EnableCombatTree(),
            clear_point(
                point, name, clear_area_radius=Range.Earshot.value, pause_on_combat=True, move_tolerance=150.0
            ),
        ],
    )


_clear_point_steps = partial(point_steps, build=_clear)


def _walk_without_fighting(point: PathPoint, name: str) -> BehaviorTree:
    """For points close to walls, where chasing an enemy gets the party stuck. The next fight switches combat on."""
    return BT.Sequence(
        name=f"{name} - Combat Disabled",
        children=[
            BottingTree.DisableCombatTree(),
            BT.Move(point, pause_on_combat=False, tolerance=250.0, log=False),
        ],
    )


def _starts_with_six() -> bool:
    return run.options.on("SixMen")


def _travel_to_start() -> BehaviorTree:
    town, name = (YAKS_BEND, "Yak's Bend") if _starts_with_six() else (PIKEN_SQUARE, "Piken Square")
    return BT.Selector(
        name="Travel To Preferred Non-Europe District",
        children=[
            travel_all_accounts(town, name, f"tunnels_start_{label.lower()}", district)
            for label, district in START_DISTRICTS
        ],
    )


def _surface_route_to_map(
    name: str,
    points: Sequence[Vec2f],
    target_map_id: int,
) -> BehaviorTree:
    if not points:
        return BT.Succeeder(f"{name} Empty")

    children: list[BehaviorTree] = [
        BT.VanquishNode(
            [point],
            clear_area_radius=Range.Earshot.value,
            pause_on_combat=True,
            log=True,
        )
        for point in points[:-1]
    ]
    children.append(
        BT.MoveAndExitMap(
            points[-1],
            target_map_id=target_map_id,
            log=True,
        )
    )
    return BT.Sequence(name=name, children=children)


def _six_men_surface_entry() -> BehaviorTree:
    return BT.Sequence(
        name="6 Men Surface Entry",
        children=[
            map_guarded_point(
                "6 Men - Exit Yak's Bend",
                YAKS_BEND,
                BT.Sequence(
                    name="6 Men - Exit Yak's Bend And Start Timer",
                    children=[
                        BT.MoveAndExitMap(
                            YAKS_BEND_EXIT,
                            target_map_id=TRAVELERS_VALE,
                            log=True,
                        ),
                        run.statistics.start_timer(SURFACE_TIMER),
                    ],
                ),
                (TRAVELERS_VALE, ASCALON_FOOTHILLS, DIESSA_LOWLANDS, THE_BREACH, TUNNELS_L1, TUNNELS_L2, TUNNELS_L3),
            ),
            map_guarded_point(
                "6 Men - Traveler's Vale Route",
                TRAVELERS_VALE,
                _surface_route_to_map(
                    "6 Men - Traveler's Vale Route",
                    TRAVELERS_VALE_ROUTE,
                    ASCALON_FOOTHILLS,
                ),
                (ASCALON_FOOTHILLS, DIESSA_LOWLANDS, THE_BREACH, TUNNELS_L1, TUNNELS_L2, TUNNELS_L3),
            ),
            map_guarded_point(
                "6 Men - Ascalon Foothills Route",
                ASCALON_FOOTHILLS,
                _surface_route_to_map(
                    "6 Men - Ascalon Foothills Route",
                    ASCALON_FOOTHILLS_ROUTE,
                    DIESSA_LOWLANDS,
                ),
                (DIESSA_LOWLANDS, THE_BREACH, TUNNELS_L1, TUNNELS_L2, TUNNELS_L3),
            ),
            map_guarded_point(
                "6 Men - Diessa Lowlands Route",
                DIESSA_LOWLANDS,
                _surface_route_to_map(
                    "6 Men - Diessa Lowlands Route",
                    DIESSA_LOWLANDS_ROUTE,
                    THE_BREACH,
                ),
                (THE_BREACH, TUNNELS_L1, TUNNELS_L2, TUNNELS_L3),
            ),
            map_guarded_point(
                "6 Men - The Breach To Tunnels",
                THE_BREACH,
                _surface_route_to_map(
                    "6 Men - The Breach To Tunnels",
                    SIX_MEN_BREACH_ROUTE,
                    TUNNELS_L1,
                ),
                (TUNNELS_L1, TUNNELS_L2, TUNNELS_L3),
            ),
        ],
    )


def PrepareRun() -> BehaviorTree:
    already_inside = BT.Selector(
        name="Already Inside Tunnels",
        children=[BT.IsCurrentMap(map_id=m, log=False) for m in DUNGEON_MAPS],
    )
    prepare = BT.Sequence(
        name="Prepare Tunnels Run",
        children=[
            BT.Subtree(
                name="Travel To Selected Start Outpost",
                subtree_fn=lambda _node: _travel_to_start(),
            ),
            run.check_bags(),
            run.create_party(),
            BT.AbandonQuest(quest_id=QUEST_ID, multi_account=True, include_self=True, timeout_ms=10_000, log=True),
            run.set_difficulty(),
            run.restock(),
            run.supplies(False),
        ],
    )
    return BT.Selector(name="Prepare Run Or Resume", children=[already_inside, prepare])


def EnterTunnels() -> BehaviorTree:
    later = BT.Selector(
        name="Tunnels Already Entered",
        children=[BT.IsCurrentMap(map_id=m, log=False) for m in DUNGEON_MAPS],
    )

    def _build_entry(_node: BehaviorTree.Node) -> BehaviorTree:
        if _starts_with_six():
            return BT.Sequence(
                name="Yak's Bend To Tunnels Level 1 - 6 Men",
                children=[
                    run.supplies(False),
                    _six_men_surface_entry(),
                    BT.WaitForMapLoad(map_id=TUNNELS_L1, timeout_ms=60_000),
                    run.statistics.finish_timer(SURFACE_TIMER),
                    run.supplies(True),
                ],
            )

        return BT.Sequence(
            name="Piken To Tunnels Level 1",
            children=[
                run.supplies(False),
                BT.MoveAndExitMap(Vec2f(20180, 7500), target_map_id=THE_BREACH, log=True),
                BT.Sequence(
                    name="The Breach Route",
                    children=[
                        BT.VanquishNode(
                            [point],
                            clear_area_radius=Range.Earshot.value,
                            pause_on_combat=True,
                            log=True,
                        )
                        for point in BREACH_ROUTE
                    ],
                ),
                BT.MoveAndExitMap(Vec2f(17600, -1300), target_map_id=TUNNELS_L1, log=True),
                BT.WaitForMapLoad(map_id=TUNNELS_L1, timeout_ms=60_000),
                run.supplies(True),
            ],
        )

    entry = BT.Subtree(name="Selected Surface Entry", subtree_fn=_build_entry)
    return BT.Selector(name="Enter Tunnels", children=[later, entry])


def Level1_Start() -> BehaviorTree:
    steps = BT.Sequence(
        name="Tunnels Level 1 Start",
        children=[
            run.supplies(True),
            run.statistics.start_run(),
            run.statistics.count_before(),
            keystone.prepare(),
            BT.AddModelToLootWhitelist(ELEMENTAL_KEYSTONE_MODEL_ID),
            BT.Move(Vec2f(-15247, -5785), pause_on_combat=False, log=False),
        ],
    )
    return map_guarded_point(
        "Level 1 Start",
        TUNNELS_L1,
        steps,
        (TUNNELS_L2, TUNNELS_L3),
    )


def Level1_TakeQuest() -> BehaviorTree:
    steps = BT.Sequence(
        name="Take The Dreamer and the Zealot",
        children=[
            BT.MoveAndDialog(
                Vec2f(-7400, -9462),
                dialog_id=0x85B501,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.WaitForActiveQuest(QUEST_ID, timeout_ms=15_000),
        ],
    )
    return map_guarded_point(
        "Level 1 Take Quest",
        TUNNELS_L1,
        steps,
        (TUNNELS_L2, TUNNELS_L3),
    )


def Level1_EnterLevel2() -> BehaviorTree:
    steps = BT.Sequence(
        name="Enter Tunnels Level 2",
        children=[
            BT.MoveAndExitMap(Vec2f(-8576,5749), target_map_id=TUNNELS_L2, log=True, destination_obstacle_ignore_distance=Range.Spirit.value),
            BT.WaitForMapLoad(map_id=TUNNELS_L2, timeout_ms=60_000),
            run.statistics.start_floor(2),
        ],
    )
    return map_guarded_point(
        "Level 1 Enter Level 2",
        TUNNELS_L1,
        steps,
        (TUNNELS_L2, TUNNELS_L3),
    )


def Level2_Start() -> BehaviorTree:
    steps = BT.Sequence(
        name="Tunnels Level 2 Start",
        children=[
            # Safety restore in case a previous interrupted wall passage left combat disabled.
            BottingTree.EnableCombatTree(),
        ],
    )
    return map_guarded_point(
        "Level 2 Start",
        TUNNELS_L2,
        steps,
        (TUNNELS_L3,),
    )


def Level2_EnterLevel3() -> BehaviorTree:
    steps = BT.Sequence(
        name="Enter Tunnels Level 3",
        children=[
            BT.MoveAndExitMap(Vec2f(-16780, 4324), target_map_id=TUNNELS_L3, log=True),
            BT.WaitForMapLoad(map_id=TUNNELS_L3, timeout_ms=60_000),
            run.statistics.start_floor(3),
        ],
    )
    return map_guarded_point(
        "Level 2 Enter Level 3",
        TUNNELS_L2,
        steps,
        (TUNNELS_L3,),
    )


def Level3_Start() -> BehaviorTree:
    return BT.Sequence(
        name="Tunnels Level 3 Start",
        children=[
            BT.IsCurrentMap(map_id=TUNNELS_L3, log=True),
            BT.AddModelToLootWhitelist(BOSS_KEY_MODEL_ID),
        ],
    )


def Level3_OpenDoor() -> BehaviorTree:
    return BT.Sequence(
        name="Open Level 3 Dungeon Door",
        children=[
            BT.IsCurrentMap(map_id=TUNNELS_L3, log=True),
            BT.MoveAndInteractWithGadget(
                pos=Vec2f(-6442, -4281),
                search_distance=900.0,
                interaction_distance=Range.Nearby.value,
                interaction_count=2,
                interaction_interval_ms=750,
                account_settle_ms=1_500,
                timeout_ms=30_000,
                multi_account=False,
                include_self=True,
                log=True,
            ),
        ],
    )


def Level3_FinishRun() -> BehaviorTree:
    """Collect the dungeon reward and finish timing immediately before the chest."""
    return BT.Sequence(
        name="Level 3 Reward And Chest",
        children=[
            BT.WaitForClearEnemiesInArea(-13836.00, -8918.00, stable_clear_ms=2000, log=True),
            BT.IsCurrentMap(map_id=TUNNELS_L3, log=True),
            BT.MoveAndDialog(
                Vec2f(-16098, -8626),
                dialog_id=0x85B507,
                pause_on_combat=False,
                multi_account=True,
                log=True,
            ),
            BT.InteractTargetAndSendDialog(0x85B507, multi_account=True, log=True),
            BT.SendDialog(0x85B507, multi_account=True, log=True),
            BT.WaitForQuestCleared(QUEST_ID, timeout_ms=15_000),
            run.statistics.finish_run(),
            run.supplies(False),
            BT.MoveAndInteractWithGadget(
                pos=Vec2f(-16066, -8370),
                search_distance=2_500.0,
                interaction_distance=Range.Nearby.value,
                interaction_count=2,
                interaction_interval_ms=750,
                account_settle_ms=1_500,
                timeout_ms=30_000,
                multi_account=True,
                include_self=True,
                log=True,
            ),
            BT.Wait(5_000),
            run.statistics.count_after(),
        ],
    )


def Level3_ReturnToOutpost() -> BehaviorTree:
    """Return every account to the start outpost selected by the 6-men option."""
    return BT.Subtree(
        name="Return To Selected Start Outpost",
        subtree_fn=lambda _node: BT.Resign(
            wait_for_map_load=True,
            target_map_id=(YAKS_BEND if _starts_with_six() else PIKEN_SQUARE),
            multi_account=True,
            timeout_ms=10_000,
            log=True,
        ),
    )


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    return [
        ("Initialize", run.initialize),
        ("Prepare Run", PrepareRun),
        ("Enter Tunnels", EnterTunnels),

        ("Level 1 Start", Level1_Start),
        *_clear_point_steps(
            "Level 1 Opening",
            TUNNELS_L1,
            L1_OPENING,
            skip_if_in_maps=(TUNNELS_L2, TUNNELS_L3),
        ),
        ("Level 1 Take Quest", Level1_TakeQuest),
        *_keystone_point_steps(
            "Level 1 Elemental Keystone Route",
            TUNNELS_L1,
            L1_KEY_ROUTE,
            (TUNNELS_L2, TUNNELS_L3),
        ),
        ("Level 1 Enter Level 2", Level1_EnterLevel2),

        ("Level 2 Start", Level2_Start),
        *_clear_point_steps(
            "Level 2 Route",
            TUNNELS_L2,
            L2_ROUTE[:16],
            skip_if_in_maps=(TUNNELS_L3,),
        ),
        *point_steps(
            "Level 2 Route",
            TUNNELS_L2,
            L2_ROUTE[16:19],
            _walk_without_fighting,
            skip_if_in_maps=(TUNNELS_L3,),
            first_number=17,
        ),
        *_clear_point_steps(
            "Level 2 Route",
            TUNNELS_L2,
            L2_ROUTE[19:],
            skip_if_in_maps=(TUNNELS_L3,),
            first_number=20,
        ),
        ("Level 2 Enter Level 3", Level2_EnterLevel3),

        ("Level 3 Start", Level3_Start),
        *_clear_point_steps("Level 3 Route A", TUNNELS_L3, L3_ROUTE_A),
        *_clear_point_steps("Level 3 Door Approach", TUNNELS_L3, L3_ROUTE_B),
        ("Level 3 Open Dungeon Door", Level3_OpenDoor),
        *_clear_point_steps("Level 3 Boss Route", TUNNELS_L3, L3_BOSS_ROUTE),
        ("Level 3 Reward And Chest", Level3_FinishRun),
        ("Return To Selected Start Outpost", Level3_ReturnToOutpost),
    ]


def main() -> None:
    run.main(get_execution_steps)


if __name__ == "__main__":
    main()
