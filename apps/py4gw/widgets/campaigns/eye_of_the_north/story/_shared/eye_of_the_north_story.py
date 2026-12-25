"""The Eye of the North story up to "Finding the Bloodstone", for a party of heroes or of the user's accounts.

A bot makes an `EyeOfTheNorthStory` with its own ways of forming a party, puts the steps in order with
`opening_steps`, `gunnars_hold_step` and `story_steps`, and calls `main` every frame.
"""

from __future__ import annotations

import os
from collections.abc import Callable

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.constants.lists import CONSUMABLE_UPKEEPS
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import ObtainStoryBook
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import path_to_eotn
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import select_and_equip_reward_skill
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import use_bear_skill_4

Step = tuple[str, Callable[[], BehaviorTree]]
MAP_TIMEOUT_MS = 190_000


class EyeOfTheNorthStory:
    def __init__(
        self,
        name: str,
        *,
        account_isolation: bool,
        first_party: Callable[[], BehaviorTree],
        gunnars_hold_party: Callable[[], BehaviorTree],
        norn_party: Callable[[], BehaviorTree],
    ) -> None:
        """The parties are formed before the resurrection pool, before Gunnar's Hold and from there on.

        ``account_isolation`` must be off when a party is made of accounts: it blocks the commands that
        make the other accounts travel and join.
        """
        self.name = name
        self.account_isolation = account_isolation
        self.first_party = first_party
        self.gunnars_hold_party = gunnars_hold_party
        self.norn_party = norn_party
        self._steps: list[Step] = []
        self._tree: BottingTree | None = None

    # region Running the bot

    def set_steps(self, steps: list[Step]) -> None:
        self._steps = steps

    def opening_steps(self) -> list[Step]:
        return [
            ("Initialize Bot", self.initialize),
            ("UnlockEyeOfTheNorthPool", self.unlock_resurrection_pool),
            ("Obtain Story Book", ObtainStoryBook),
        ]

    def gunnars_hold_step(self) -> Step:
        return ("Travel To Gunnar's Hold", self.travel_to_gunnars_hold)

    def story_steps(self) -> list[Step]:
        return [
            ("Travel To Sifhalla", self.travel_to_sifhalla),
            ("Tracking The Nornbear", self.tracking_the_nornbear),
            ("Curse Of The Nornbear", self.curse_of_the_nornbear),
            ("Blood Washes Blood", self.blood_washes_blood),
            ("Travel To Olafstead", self.travel_to_olafstead),
            ("Shrine Of The Raven Spirit", self.shrine_of_the_raven_spirit),
            ("A Gate Too Far", self.a_gate_too_far),
            ("Advance To Longeye's Edge", self.advance_to_longeyes_edge),
            ("Search For The Ebon Vanguard", self.search_for_the_ebon_vanguard),
            ("Warband Of Brothers", self.warband_of_brothers),
            ("What Must Be Done", self.what_must_be_done),
            ("Assault On The Stronghold", self.assault_on_the_stronghold),
            ("Finding Gadd", self.finding_gadd),
            ("Finding The Bloodstone", self.finding_the_bloodstone),
        ]

    def tree(self) -> BottingTree:
        if self._tree is None:
            self._tree = BottingTree.Create(
                self.name,
                main_routine=self._steps,
                routine_name="EotNStorylineSequence",
                repeat=False,
                multi_account=True,
                isolation_enabled=self.account_isolation,
                configure_fn=lambda tree: tree.Config.ConfigureUpkeep(
                    looting_enabled=True,
                    resurrection_scroll=True,
                    auto_inventory_handler_enabled=True,
                    consumable_upkeeps=tuple(int(model_id) for model_id in CONSUMABLE_UPKEEPS),
                    heroai_state_logging=False,
                    enable_party_wipe_recovery=True,
                ),
            )
        return self._tree

    def main(self) -> None:
        tree = self.tree()
        tree.tick()
        icon = os.path.join(PySystem.Console.get_projects_path(), "apps/py4gw/engine/basics/assets/textures/Module_Icons/eotn.png")
        tree.UI.draw_window(icon_path=icon, main_child_dimensions=(500, 350))

    def aggressive(self) -> BehaviorTree:
        return self.tree().Config.Aggressive(
            multi_account=True,
            account_isolation=self.account_isolation,
            pause_on_danger=True,
            auto_loot=True,
            resurrection_scroll=True,
            reset_hero_ai=False,
        )

    def pacifist(self) -> BehaviorTree:
        return self.tree().Config.Pacifist(
            multi_account=True,
            account_isolation=self.account_isolation,
            pause_on_danger=False,
            auto_loot=True,
            resurrection_scroll=True,
            reset_hero_ai=False,
        )

    # endregion
    # region Steps

    def initialize(self) -> BehaviorTree:
        return BT.Sequence(
            name="Initialize EotN Storyline BT",
            children=[
                self.aggressive(),
                BT.LogMessage(
                    message="EotN Storyline BottingTree initialized.",
                    module_name=self.name,
                ),
            ],
        )

    def unlock_resurrection_pool(self) -> BehaviorTree:
        """Optional one-time Hall of Monuments resurrection-pool unlock."""
        return BT.Sequence(
            name="Unlock Eye of the North Resurrection Pool",
            map_id_or_name=675,
            children=[
                self.first_party(),
                BT.MoveAndExitMap(Vec2f(4141, -27703), target_map_id=499),
                BT.Move(Vec2f(3598.97, -22331.73)),
                BT.Wait(10000),
                BT.MoveAndDialog(Vec2f(3537.00, -21937.00),0x839104),
                BT.VanquishNode(path_to_eotn),

                BT.MoveAndExitMap(Vec2f(-5198.0, 5595.0), target_map_id=646),
                # Scrying Pool dialog chain, recorded from a manual run: every page must be sent.
                BT.MoveAndDialog(Vec2f(-6662.00, 6584.00), 0x839104),
                BT.Wait(1_000),
                BT.SendDialog(0x839104),
                BT.Wait(1_000),
                BT.SendDialog(0x839104),
                BT.Wait(1_000),
                BT.SendDialog(0x64C),
                BT.Wait(1_000),
                BT.SendDialog(0x64E),
                BT.Wait(6_000),
                BT.WaitForMapLoad(map_id=646),
                # Target Gwen at her own spot; the old point was nearly equidistant from Gwen and the pool.
                BT.MoveAndDialog(Vec2f(-6583.00, 6672.00), 0x89),
                BT.Wait(1_000),
                BT.SendDialog(0x831904),
                BT.MoveAndDialog(Vec2f(-6133.41, 5717.30), 0x838904),
                BT.MoveAndDialog(Vec2f(-5626.80, 6259.57), 0x839304),
            ],
        )

    def travel_to_gunnars_hold(self) -> BehaviorTree:
        return BT.Sequence(
            name="Run to Gunnar's Hold",
            map_id_or_name="Eye of the North outpost",
            children=[
                self.gunnars_hold_party(),
                self.aggressive(),
                BT.MoveAndExitMap
                    (Vec2f(1522.0, 464.0),target_map_id=499),
                BT.MoveAndDialog(Vec2f(2825.0, -481.0), 0x832801),
                BT.VanquishNode([
                    (2548.84, 7266.08),
                    (1233.76, 13803.42),
                    (978.88, 21837.26),
                    (-4031.0, 27872.0),
                ]),
                BT.WaitForMapLoad(map_id=548),
                BT.Move(Vec2f(14546.0, -6043.0)),
                BT.MoveAndExitMap(Vec2f(15578.0, -6548.0), target_map_id=644, log=True),
            ],
        )

    def travel_to_sifhalla(self) -> BehaviorTree:
        return BT.Sequence(
            name="Run to Sifhalla",
            map_id_or_name=644,
            children=[
                self.norn_party(),
                self.aggressive(),
                BT.MoveAndExitMap(Vec2f(15193, -6387), target_map_name="Norrhart Domains"),
                BT.VanquishNode([
                    (13337.167968, -3869.252929),
                    (9826.771484, 416.337768),
                    (6321.207031, 2398.933349),
                    (2982.609619, 2118.243164),
                    (176.124359, 2252.913574),
                    (-3766.605468, 3390.211669),
                    (-7325.385253, 2669.518066),
                    (-9555.996093, 5570.137695),
                    (-14153.492187, 5198.475585),
                    (-18538.169921, 7079.861816),
                    (-22717.630859, 8757.812500),
                    (-25531.134765, 10925.241210),
                    (-26333.171875, 11242.023437),
                ]),
                BT.WaitForMapLoad(map_name="Drakkar Lake"),
                BT.VanquishNode([
                    (14399.201171, -16963.455078),
                    (12510.431640, -13414.477539),
                    (12011.655273, -9633.283203),
                    (11484.183593, -5569.488769),
                    (12456.843750, -411.864135),
                    (13398.728515, 4328.439453),
                    (14000.825195, 8676.782226),
                    (14210.789062, 12432.768554),
                    (13846.647460, 15850.121093),
                    (13595.982421, 18950.578125),
                    (13567.612304, 19432.314453),
                ]),
                BT.WaitForMapLoad(map_name="Sifhalla"),
            ],
        )

    def tracking_the_nornbear(self) -> BehaviorTree:
        return BT.Sequence(
            name="Tracking the Nornbear",
            map_id_or_name="Sifhalla",
            children=[
                self.norn_party(),
                self.aggressive(),
                BT.MoveAndDialog(Vec2f(14353.0, 23905.0), 0x84),
                BT.WaitForMapLoad(map_id=678),
                BT.Wait(2_000),
                BT.Move(Vec2f(10388.0, 23888.0)),
                BT.Wait(8_500),
                BT.WaitForMapLoad(map_name="Sifhalla", timeout_ms=50000),
                BT.MoveAndDialog(Vec2f(14353.0, 23905.0), 0x832807),
            ],
        )

    def curse_of_the_nornbear(self) -> BehaviorTree:
        return BT.Sequence(
            name="Curse of the Nornbear",
            map_id_or_name="Sifhalla",
            children=[
                self.norn_party(),
                self.aggressive(),
                BT.MoveAndDialog(Vec2f(14353.0, 23905.0), 0x86),
                BT.WaitForMapLoad(map_id=653),
                BT.Wait(2_000),
                BT.Move(Vec2f(-2638.0, 20433.0)),
                BT.Wait(5_000),
                BT.Move(Vec2f(-5793.0, 15818.0)),
                BT.Wait(2_000),
                BT.Move(Vec2f(8105.0, 14089.0)),
                BT.Wait(2_000),
                BT.Move(Vec2f(4940.0, 6551.0)),
                BT.WaitForMapLoad(map_id=643,timeout_ms=60000),
                BT.Wait(2_000),
                BT.Move(Vec2f(14353.0, 23905.0)),
                self.pacifist(),
                BT.MoveAndDialog(Vec2f(14353.0, 23905.0), 0x838904),
                BT.AutoDialog(0x89),
                BT.AutoDialog(0x8A),
            ],
        )

    def blood_washes_blood(self) -> BehaviorTree:
        return BT.Sequence(
            name="Blood Washes Blood",
            map_id_or_name="Sifhalla",
            children=[
                self.aggressive(),
                BT.VanquishNode([(16163.0, 22852.0), (16717.0, 22789.0)]),
                BT.WaitForMapLoad(map_name="Jaga Moraine"),
                BT.VanquishNode([
                    (-11949.0, -23710.0),
                    (-8929.0, -21112.0),
                    (-6111.0, -14675.0),
                    (-5757.0, -13735.0),
                    (-4855.0, -10881.0),
                    (-3702.0, -8096.0),
                    (-2962.0, -7412.0),
                    (-1397.0, -6161.0),
                    (1055.0, -3190.0),
                    (2170.0, -397.0),
                    (2659.0, 484.0),
                    (3151.0, 1355.0),
                    (3726.0, 4064.0),
                    (4621.0, 5918.0),
                ]),
                self.pacifist(),
                BT.MoveAndDialog(Vec2f(4621.0, 5918.0), 0x832001),
                self.aggressive(),
                BT.VanquishNode([
                    (3014.0, 3308.0),
                    (-567.0, -1090.0),
                    (5147.0, -5920.0),
                    (10490.0, -9516.0),
                    (11885.0, -16663.0),
                    (9771.0, -21332.0),
                ]),
                BT.Wait(80_000),
                BT.Move(Vec2f(9221.0, -21462.0)),
                self.pacifist(),
                BT.MoveAndDialog(Vec2f(9504.0, -21390.0), 0x832007),
                BT.MoveAndDialog(Vec2f(9688.0, -21012.0), 0x84),
                BT.MoveAndExitMap(Vec2f(16045.0, -20642.0),target_map_name="Blood Washes Blood"),
                self.aggressive(),
                BT.VanquishNode([
                    (419.0, -3059.0),
                    (-2083.0, 1061.0),
                    (1742.0, 4963.0),
                    (228.0, 10003.0),
                    (3266.0, 12358.0),
                    (3299.0, 13489.0),
                    (365.0, 13684.0),
                    (2752.0, 13410.0),
                    (2258.0, 14533.0),
                    (1446.0, 15008.0),
                    (127.0, 14203.0),
                    (13.0, 13430.0),
                    (795.0, 13120.0),
                    (1519.0, 13251.0),
                    (940.0, 14144.0),
                ]),
                self.pacifist(),
                BT.MoveAndInteract(Vec2f(942.0, 14172.0), log=True),
                BT.MoveAndInteract(Vec2f(942.0, 14172.0), log=True),
                select_and_equip_reward_skill(8),
                use_bear_skill_4(),
                self.aggressive(),
                BT.VanquishNode([
                    (2360.0, 13448.0),
                    (9167.0, 11874.0),
                    (11309.0, 11588.0),
                    (11886.0, 10714.0),
                    (13453.0, 8619.0),
                    (15097.0, 5363.0),
                ]),
                use_bear_skill_4(),
                BT.VanquishNode([
                    (16024.0, 3473.0),
                    (16766.0, 5052.0),
                    (18332.0, 3893.0),
                    (17662.0, 3049.0),
                    (17960.0, 2005.0),
                    (16668.0, 1509.0),
                    (17388.0, -205.0),
                    (15749.0, 167.0),
                    (15724.0, -2018.0),
                ]),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.WaitForMapLoad(map_name="Gunnar's Hold"),
            ],
        )

    def travel_to_olafstead(self) -> BehaviorTree:
        return BT.Sequence(
            name="Run to Olafstead",
            map_id_or_name="Sifhalla",
            children=[
                self.norn_party(),
                self.aggressive(),
                BT.MoveAndExitMap(Vec2f(13663.0, 18683.0), target_map_name="Drakkar Lake"),
                BT.VanquishNode([
                    (13856.0, 5241.0),
                    (9243.0, -3148.0),
                    (10291.0, -14402.0),
                    (7425.0, -19995.0),
                    (4769.0, -23840.0),
                    (6651.0, -26797.0),
                ]),
                BT.WaitForMapLoad(map_name="Varajar Fells"),
                BT.VanquishNode([
                    (8582.0, 11620.0),
                    (5853.0, 10407.0),
                    (1972.0, 12954.0),
                    (-696.0, 8467.0),
                    (-90.0, 6162.0),
                    (-2940.0, 3979.0),
                    (-4395.0, 341.0),
                    (-4759.0, -3843.0),
                    (-3712.0, -4655.0),
                    (-2911.0, -3789.0),
                    (-2351.0, -3477.0),
                    (-3126.0, -2708.0),
                    (-3074.0, -55.0),
                    (-1777.0, 1319.0),
                    (-670.0, 1382.0),
                ]),
                BT.WaitForMapLoad(map_name="Olafstead"),
            ],
        )

    def shrine_of_the_raven_spirit(self) -> BehaviorTree:
        return BT.Sequence(
            name="Shrine of the Raven Spirit",
            map_id_or_name="Olafstead",
            children=[
                self.norn_party(),
                BT.MoveAndDialog(Vec2f(132.0, -684.0), 0x832E01),
                self.aggressive(),
                BT.MoveAndExitMap(Vec2f(-1392.0, 1205.0), target_map_id=553),
                BT.VanquishNode([
                    (-2252.0, 831.0),
                    (-2887.0, -2894.0),
                    (-3211.0, -3843.0),
                    (-3940.0, -3155.0),
                    (-4941.0, 728.0),
                    (-5310.0, 3693.0),
                    (-8984.0, 4861.0),
                    (-12866.0, 5695.0),
                    (-13612.0, 6369.0),
                    (-14355.0, 7040.0),
                    (-14909.0, 7880.0),
                    (-15520.0, 8680.0),
                ]),
                BT.MoveAndDialog(Vec2f(-15696.0, 8732.0), 0x85),
                BT.WaitForClearEnemiesInArea(-15696.0, 8732.0, radius=Range.Spirit.value, stable_clear_ms=180000),
                BT.Travel(target_map_name="Olafstead"),
                BT.MoveAndDialog(Vec2f(132.0, -684.0), 0x832E07),
                BT.Wait(2000),
            
            ],
        )

    def a_gate_too_far(self) -> BehaviorTree:
        return BT.Sequence(
            name="A Gate Too Far",
            map_id_or_name="Olafstead",
            children=[
                self.norn_party(),
                BT.MoveAndDialog(Vec2f(132.0, -684.0), 0x86),
                BT.WaitForMapToChange(map_id=655, timeout_ms=5_000),
                self.aggressive(),
                BT.VanquishNode([
                    (-8731,-5078),
                    (-8020,-3123),
                    (-6013,-3073),
                    (-4692,-2598),
                    (-4282,-1773),
                    (-4536,737),
                    (-6193,1490),
                ],move_tolerance=800),
                BT.VanquishNode([
        (-6243,6484),
        (-7508,7340),
        (-8324,4864),
        (-5239,3585),
    ],log=True),
                BT.WaitForClearEnemiesInArea(
                                -6243,6484,
                                radius=Range.Spirit.value,
                                allowed_alive_enemies=0,
                                interact_interval_ms=750,
                                stable_clear_ms=20_000,
                                keep_player_near_center=False,
                                center_tolerance=750.0,
                                log=True,
                            ),            
                BT.VanquishNode([(-18697.0, 9416.0), (-20211.0, 9897.0)]),
                BT.WaitForMapLoad(map_id=656),
                BT.Wait(2_000),
                BT.Move(Vec2f(17054.0, 6568.0)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Move(Vec2f(13357.0, 11594.0)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Move(Vec2f(11271.0, 17040.0)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Move(Vec2f(5244.0, 17207.0)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Move(Vec2f(3249.0, 17858.0)),
                BT.WaitForMapLoad(map_id=657),
                BT.Wait(2_000),
                BT.Move(Vec2f(6360.0, 16486.0)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Move(Vec2f(5233.0, 12570.0)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Move(Vec2f(6210.0, 10139.0)),
                BT.Move(Vec2f(6716.0, 6344.0)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Move(Vec2f(7702.0, 4015.0)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Move(Vec2f(7510.0, 2854.0)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.WaitForMapLoad(map_id=645),
                BT.Wait(2_000),
            ],
        )

    def advance_to_longeyes_edge(self) -> BehaviorTree:
        return BT.Sequence(
            name="Advance to Longeye's Edge",
            map_id_or_name=644,
            children=[
                self.aggressive(),
                BT.VanquishNode([
                    (15886.204101, -6687.815917),
                    (15183.199218, -6381.958984),
                ]),
                BT.WaitForMapLoad(map_id=548),
                BT.VanquishNode([
                    (14233.820312, -3638.702636),
                    (14944.690429, 1197.740966),
                    (14855.548828, 4450.144531),
                    (17964.738281, 6782.413574),
                    (19127.484375, 9809.458984),
                    (21742.705078, 14057.231445),
                    (19933.869140, 15609.059570),
                    (16294.676757, 16369.736328),
                    (16392.476562, 16768.855468),
                ]),
                BT.WaitForMapLoad(map_id=482),
                BT.VanquishNode([
                    (-11232.550781, -16722.859375),
                    (-7655.780273, -13250.316406),
                    (-6672.132324, -13080.853515),
                    (-5497.732421, -11904.576171),
                    (-3598.337646, -11162.589843),
                    (-3013.927490, -9264.664062),
                    (-1002.166198, -8064.565429),
                    (3533.099609, -9982.698242),
                    (7472.125976, -10943.370117),
                    (12984.513671, -15341.864257),
                    (17305.523437, -17686.404296),
                    (19048.208984, -18813.695312),
                    (19634.173828, -19118.777343),
                ]),
                BT.WaitForMapLoad(map_id=650),
            ],
        )

    def search_for_the_ebon_vanguard(self) -> BehaviorTree:
        return BT.Sequence(
            name="Search for the Ebon Vanguard",
            map_id_or_name=650,
            children=[
                BT.MoveAndDialog(Vec2f(-25160.0, 13505.0), 0x831801),
                self.aggressive(),
                BT.MoveAndExitMap(Vec2f(-21502.0,12458.0),target_map_name="Grothmar Wardowns"),
                BT.VanquishNode([(-14000.0, 4297.0), (-9580.0, -2860.0)]),
                self.pacifist(),
                BT.MoveAndDialog(Vec2f(-9580.0, -2860.0), 0x831807),
                BT.AutoDialog(0x84),
                BT.AutoDialog(0x84),
                BT.WaitForMapLoad(map_id=665),
                self.aggressive(),
                BT.VanquishNode([
                    (5221.0, -3019.0),
                    (18715.0, -3896.0),
                    (20010.0, -66.0),
                    (17938.0, 2493.0),
                    (19705.0, 3742.0),
                ]),
                BT.WaitForMapLoad(map_id=649),
                self.pacifist(),
                BT.MoveAndDialog(Vec2f(19106.0, 413.0), 0x838C01),
                self.aggressive(),
                BT.VanquishNode([
                    (11484.0, 1898.0),
                    (11388.0, 4143.0),
                    (23634.0, 15333.0),
                ]),
                BT.MoveAndExitMap(Vec2f(25604.0, 15412.0), target_map_id=647),
                BT.VanquishNode([
                    (-13181.0, 3067.0),
                    (-14576.0, 10999.0),
                    (-15193.0, 13347.0),
                ]),
                BT.MoveAndInteractWithGadget(Vec2f(-15369.0, 13087.0)),
                BT.Move(Vec2f(-17533.0, 14473.0)),
                BT.Move(Vec2f(-16740.0, 17124.0)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.WaitForMapLoad(map_id=648),
                BT.MoveAndDialog(Vec2f(-19090.86, 18003.03), 0x838C07),
            ],
        )

    def warband_of_brothers(self) -> BehaviorTree:
        """Complete all three levels; the legacy level-3 indentation is fixed."""
        return BT.Sequence(
            name="Warband of Brothers",
            map_id_or_name=648,
            children=[
                self.aggressive(),
                BT.MoveAndDialog(Vec2f(-19094.0, 17945.0), 0x84),
                BT.WaitForMapLoad(map_id=666),
                BT.AddModelToLootWhitelist(24628),
                BT.VanquishNode([
                    (-13404.0, -2958.0),
                    (-7696.0, 4576.0),
                    (-5939.0, 3668.0),
                    (-7823.0, 6395.0),
                    (-5790.0, 7957.0),
                    (-4799.0, 6891.0),
                    (-9905.0, 5280.0),
                    (-13153.0, 3346.0),
                    (-4600.0, 6494.0),
                ]),
                BT.LootItems(distance=Range.Spirit.value),
                BT.MoveAndInteractWithGadget(Vec2f(-4043.76, 6405.57), log=True),
                BT.Wait(2_000),
                BT.VanquishNode([
                    (-1959.15, 7955.19),
                    (1490.38, 8409.88),
                    (3217.90, 8404.31),
                    (-4608.37, 6540.96),
                    (-16482.0, 1716.68),
                    (-18616.02, 806.14),
                    (-19704.0, 318.0),
                ]),
                BT.WaitForMapLoad(map_id=667),
                BT.AddModelToLootWhitelist(24628),
                BT.VanquishNode([
                    (-3290.88, 15187.92),
                    (-1760.07, 12088.74),
                    (-475.83, 11932.78),
                    (-2164.81, 11785.08),
                    (-2061.81, 12930.91),
                    (-2407.16, 14068.22),
                    (-2030.78, 12776.65),
                ]),
                BT.LootItems(distance=Range.Spirit.value),
                BT.MoveAndInteractWithGadget(Vec2f(-2254.0, 11176.0), log=True),
                BT.VanquishNode([
                    (-2404.72, 9076.48),
                    (-1563.08, 11763.31),
                    (6634.50, 17973.61),
                    (7429.30, 13458.01),
                    (13162.54, 9219.06),
                    (15923.27, 8823.71),
                    (16782.0, 8642.0),
                ]),
                BT.WaitForMapLoad(map_id=668),
                BT.AddModelToLootWhitelist(24628),
                BT.VanquishNode([
                    (17337.79, -5963.91),
                    (16669.06, -4763.91),
                    (16089.83, -3724.50),
                    (17007.08, -5518.76),
                    (17159.0, -6461.0),
                ]),
                BT.LootItems(distance=Range.Spirit.value),
                BT.MoveAndInteractWithGadget(Vec2f(17159.0, -6461.0), log=True),
                BT.Wait(2_000),
                BT.VanquishNode([
                    (17808.17, -9149.82),
                    (18827.79, -10402.15),
                    (18742.40, -12129.31),
                    (18194.92, -14704.77),
                    (18334.16, -13903.64),
                    (18704.73, -12773.99),
                    (18284.53, -14134.07),
                ]),
                BT.LootItems(distance=Range.Spirit.value),
                BT.MoveAndInteractWithGadget(Vec2f(18147.0, -14974.0), log=True),
                BT.Wait(2_000),
                BT.VanquishNode([
                    (14379.01, -15352.70),
                    (10392.54, -14173.80),
                    (9714.57, -12360.55),
                    (8907.67, -11354.53),
                    (8425.21, -9845.09),
                    (8900.77, -10740.29),
                    (9908.98, -12902.71),
                ]),
                BT.LootItems(distance=Range.Spirit.value),
                BT.MoveAndInteractWithGadget(Vec2f(10034.0, -14899.0), log=True),
                BT.Wait(2_000),
                BT.VanquishNode([
                    (7685.12, -16387.24),
                    (3930.38, -13150.31),
                    (1072.90, -8136.26),
                ]),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.WaitForMapLoad(map_id=648),
            ],
        )

    def what_must_be_done(self) -> BehaviorTree:
        return BT.Sequence(
            name="What Must Be Done",
            map_id_or_name=648,
            children=[
                self.aggressive(),
                BT.MoveAndDialog(Vec2f(-14185.0, 17040.0), 0x838D01),
                BT.MoveAndExitMap(Vec2f(-15479.0, 13484.0), target_map_id=647),
                BT.VanquishNode([
                    (-12085.0, 8447.0),
                    (-9360.0, -298.0),
                    (-6856.0, -7620.0),
                    (-7908.02, -7825.38),
                ]),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Travel(target_map_id=648),
                BT.MoveAndDialog(Vec2f(-14185.0, 17040.0), 0x84),
                BT.WaitForMapLoad(map_id=674),
                BT.Move(Vec2f(-16946.0, 17319.0)),
                BT.WaitForMapLoad(map_id=648),
                BT.MoveAndDialog(Vec2f(-14185.0, 17040.0), 0x838D07),
            ],
        )

    def assault_on_the_stronghold(self) -> BehaviorTree:
        return BT.Sequence(
            name="Assault on the Stronghold",
            map_id_or_name=648,
            children=[
                self.aggressive(),
                BT.MoveAndExitMap(Vec2f(-15479.0, 13484.0), target_map_id=647),
                BT.MoveAndDialog(Vec2f(-13849.0, 11217.0), 0x84),
                BT.WaitForMapLoad(map_id=669),
                BT.VanquishNode([(5203.0, 12344.0), (5843.0, 9145.0)]),
                BT.MoveAndDialog(Vec2f(5843.0, 9145.0), 0x84),
                BT.MoveAndDialog(Vec2f(5203.0, 12344.0), 0x84),
                BT.Move(Vec2f(936.0, 10709.0)),
                BT.Wait(30_000),
                BT.VanquishNode([
                    (-1671.0, 11103.0),
                    (-4202.0, 11045.0),
                    (-6271.0, 12087.0),
                    (-6896.0, 13899.0),
                    (-6393.0, 9770.0),
                    (-6895.0, 8102.0),
                ]),
                BT.WaitForMapLoad(map_id=649),
                BT.MoveAndDialog(Vec2f(-21069.0, 12353.0), 0x831907),
            ],
        )

    def finding_gadd(self) -> BehaviorTree:
        return BT.Sequence(
            name="Finding Gadd",
            map_id_or_name=624,
            children=[
                BT.MoveAndDialog(Vec2f(16363.0, 15909.0), 0x833301),
                BT.Travel(target_map_id=638),
                self.aggressive(),
                BT.Move(Vec2f(-8755.0, -23240.0)),
                BT.MoveAndDialog(Vec2f(-8295.0, -23572.0), 0x833304),
                BT.VanquishNode([
                    (-8755.0, -23240.0),
                    (-9888.17, -22106.70),
                ]),
                BT.MoveAndExitMap(Vec2f(-9690.0, -19524.0), target_map_id=558),
                BT.VanquishNode([
                    (-4466.15, -21025.91),
                    (-6967.77, -19810.06),
                    (11669.0, -23829.0),
                ]),
                BT.MoveAndDialog(Vec2f(11881.0, -23802.0), 0x833304),
                BT.VanquishNode([(8017.92, -20124.24), (11184.85, -14188.88)]),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Wait(5_000),
                BT.Move(Vec2f(-5740.47, -13723.29)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Wait(5_000),
                BT.Move(Vec2f(2417.11, -25444.55)),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Wait(5_000),
                BT.Move(Vec2f(11758.78, -24063.51)),
                BT.Wait(20_000),
                BT.VanquishNode([
                    (Vec2f(12236.58, -24474.01)),
                    (Vec2f(11675.35, -23909.45)),
                ]),
                BT.AutoDialog(0x833304),
                BT.Wait(10_000),
                BT.Move(Vec2f(11795.0, -24125.0)),
                BT.AutoDialog(0x833307),
            ],
        )

    def finding_the_bloodstone(self) -> BehaviorTree:
        return BT.Sequence(
            name="Finding the Bloodstone",
            map_id_or_name=638,
            children=[
                self.aggressive(),
                BT.Move(Vec2f(-9888.17, -22106.70)),
                BT.MoveAndExitMap(Vec2f(-9690.0, -19524.0), target_map_id=558),
                BT.VanquishNode([(-6967.77, -19810.06), (11669.0, -23829.0)]),
                BT.MoveAndDialog(Vec2f(11795.0, -24125.0), 0x833307),
                BT.AutoDialog(0x84),
                BT.WaitForMapLoad(map_id=661),
                BT.VanquishNode([
                    (12437.0, 16557.0),
                    (12588.0, 14755.0),
                    (15387.0, 6941.0),
                ]),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Wait(10_000),
                BT.VanquishNode([
                    (16165.77, 10441.95),
                    (17149.38, 13434.60),
                    (18529.0, 15977.0),
                    (18170.14, 15771.52),
                ]),
                BT.Wait(30_000),
                BT.MoveAndExitMap(Vec2f(19212.0, 16155.0), target_map_id=662),
                BT.VanquishNode([
                    (-611.51, 5115.83),
                    (3574.70, 3567.62),
                    (4827.10, 1968.97),
                    (11548.76, -2795.90),
                    (14596.0, -7708.0),
                ]),
                BT.WaitUntilOutOfCombat(timeout_ms=120_000),
                BT.Wait(10_000),
                BT.Move(Vec2f(16743.0, -10170.0)),
                BT.Wait(30_000),
                BT.MoveAndExitMap(Vec2f(18450.0, -10273.0), target_map_id=663),
                BT.VanquishNode([
                    (-7249.0, -16397.0),
                    (-10466.0, -16166.0),
                    (-15377.0, -16565.0),
                ]),
                BT.WaitForMapLoad(map_id=638),
            ],
        )

    # endregion
