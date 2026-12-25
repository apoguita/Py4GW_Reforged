from typing import Callable
from typing import TypeAlias

import PyImGui
import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.basics.ui.imgui.wrapper import ImGui
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.acquire_belt_pouch import AcquireBeltPouch
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.acquire_weapon import AcquireWeapon
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.debug import dump_tree_diagnostics
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.farming_routines import RunAllFarmsTree
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.farming_routines import SkaleFarmLoopTree
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.getting_started import GetGettingStartedSequence
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import AIDAN_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import ASCALON_CITY_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import ASHFORD_ABBEY_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import BARRADIN_STATE_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import BROTHER_MHENLO_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import CHARR_AT_THE_GATE_PATH_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import CHARR_AT_THE_GATE_QUEST_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import DUKE_BARRADIN_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import ELEMENTALIST_AZIURE_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import FOIBLES_FAIR_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import FORT_RANIK_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import GADDEN_THE_PROTECTOR_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import GO_TO_GREEN_HILLS_COUNTY_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import GREEN_HILLS_COUNTY_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import ITEMS_BLACKLIST
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import IVOR_TRUESHOT_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import LITTLE_THOM_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import NECROMANCER_MUNNE_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import PRINT_TO_CONSOLE
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import RALENA_STORMBRINGER_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import RURIK_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import RURIK_EXPLORABLE_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import VASAAR_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import WARMASTER_GRAST_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import LogMessage
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import equip_build_for_level
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import exit_current_map
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import merchant_cleanup
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import named_planner_steps_to_sequence
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import start_named_steps_with_heroai_enabled
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import start_tree_with_heroai_enabled
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import subtree_step
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.outpost_unlock import RunAllOutpostUnlocksTree
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.outpost_unlock import UnlockBarradinState
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.outpost_unlock import UnlockFortRanik
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.outpost_unlock import UnlockWizardsFolly
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.tree_builder import CommonMapExit
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.tree_builder import ensure_botting_tree
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.unlock_pet import UnlockPet

BANNER_WIDTH = 350
BANNER_HEIGHT = 175
initialized = False
INI_KEY = ""
INI_PATH = "Widgets/BeautifulPreSearing"
INI_FILENAME = "BeautifulPreSearing.ini"
projects_root = PySystem.Console.get_projects_path()
TEXTURE_PATH = f"{projects_root}/apps/py4gw/widgets/campaigns/prophecies/quests/pre_searing/resources/Beautiful Pre-Searing-banner.png"

draw_move_path = True
draw_move_path_labels = False
draw_move_path_thickness = 4.0
draw_move_waypoint_radius = 15.0
draw_move_current_waypoint_radius = 20.0
selected_debug_tree_name = "Getting Started"
TreeBuilder: TypeAlias = Callable[[], BehaviorTree | None]

def CharrAtTheGate() -> BehaviorTree:
    from py4gw.engine.game.Player import Player
    from py4gw.engine.game.Quest import Quest

    def _is_level_10_or_higher() -> bool:
        return int(Player.GetLevel() or 0) >= 10

    def _has_charr_at_the_gate_quest() -> bool:
        return CHARR_AT_THE_GATE_QUEST_ID in set(Quest.GetQuestLogIds() or [])

    def _refresh_charr_at_the_gate_quest() -> BehaviorTree.NodeState:
        if not _has_charr_at_the_gate_quest():
            return BehaviorTree.NodeState.SUCCESS
        Quest.SetActiveQuest(CHARR_AT_THE_GATE_QUEST_ID)
        Quest.RequestQuestInfo(CHARR_AT_THE_GATE_QUEST_ID, update_marker=True)
        return BehaviorTree.NodeState.SUCCESS

    def _abandon_charr_at_the_gate_quest() -> BehaviorTree.NodeState:
        Quest.AbandonQuest(CHARR_AT_THE_GATE_QUEST_ID)
        return BehaviorTree.NodeState.SUCCESS

    single_cycle = BehaviorTree.SequenceNode(
        name="CharrAtTheGateSingleCycle",
        children=[
            LogMessage("Traveling to Ascalon City for Charr At The Gate"),
            BT.Travel(ASCALON_CITY_MAP_ID),
            equip_build_for_level(),
            merchant_cleanup(
                exclude_models=ITEMS_BLACKLIST,
                destroy_zero_value_items=True,
            ),
            BehaviorTree.SelectorNode(
                name="EnsureCharrAtTheGateQuest",
                children=[
                    BehaviorTree.SequenceNode(
                        name="QuestAlreadyInLog",
                        children=[
                            BehaviorTree.ConditionNode(
                                name="HasCharrAtTheGateQuest",
                                condition_fn=_has_charr_at_the_gate_quest,
                            ),
                            LogMessage("Charr At The Gate quest already in log"),
                        ],
                    ),
                    BehaviorTree.SequenceNode(
                        name="AcquireCharrAtTheGateQuest",
                        children=[
                            LogMessage("Acquiring Charr At The Gate quest from Prince Rurik"),
                            BT.MoveAndAutoDialog(RURIK_COORDS, button_number=0),
                            BT.AutoDialog(),
                            BT.Wait(300),
                            BehaviorTree.ConditionNode(
                                name="HasCharrAtTheGateQuestAfterAcquire",
                                condition_fn=_has_charr_at_the_gate_quest,
                            ),
                        ],
                    ),
                ],
            ),
            exit_current_map(),
            LogMessage("Following Rurik's path"),
            BottingTree.DisableHeroAITree(),
            BT.Move(RURIK_EXPLORABLE_COORDS),
            BT.Wait(2000),
            BT.Move(CHARR_AT_THE_GATE_PATH_COORDS),
            BT.WaitForClearEnemiesInArea(Vec2f(-4636.60, 11331.79), allowed_alive_enemies=1),
            LogMessage("Bailing out!"),
            BT.Travel(ASCALON_CITY_MAP_ID),
            BottingTree.EnableHeroAITree(),
            BehaviorTree.ActionNode(
                name="RefreshCharrAtTheGateQuest",
                action_fn=_refresh_charr_at_the_gate_quest,
                aftercast_ms=250,
            ),
            BehaviorTree.SelectorNode(
                name="AbandonCompletedQuestOrRepeat",
                children=[
                    BehaviorTree.SequenceNode(
                        name="CompletedQuestCleanup",
                        children=[
                            BehaviorTree.ConditionNode(
                                name="HasCompletedCharrAtTheGateQuest",
                                condition_fn=lambda: _has_charr_at_the_gate_quest() and Quest.IsQuestCompleted(CHARR_AT_THE_GATE_QUEST_ID),
                            ),
                            LogMessage("Charr At The Gate completed unexpectedly, abandoning quest"),
                            BehaviorTree.ActionNode(
                                name="AbandonCharrAtTheGateQuest",
                                action_fn=_abandon_charr_at_the_gate_quest,
                                aftercast_ms=250,
                            ),
                        ],
                    ),
                    BehaviorTree.SequenceNode(
                        name="QuestStillRepeatable",
                        children=[
                            LogMessage("Charr At The Gate still repeatable, starting next cycle"),
                        ],
                    ),
                ],
            ),
            BehaviorTree.FailerNode(name="RepeatCharrAtTheGateLoop"),
        ],
    )

    return BehaviorTree(
        BehaviorTree.RepeaterUntilSuccessNode(
            name="CharrAtTheGateUntilLevel10",
            child=BehaviorTree.SelectorNode(
                name="Level10ReachedOrRepeatCharrAtTheGate",
                children=[
                    BehaviorTree.SequenceNode(
                        name="ReachedLevel10",
                        children=[
                            BehaviorTree.ConditionNode(
                                name="IsLevel10OrHigher",
                                condition_fn=_is_level_10_or_higher,
                            ),
                            LogMessage("Reached level 10, stopping Charr At The Gate loop"),
                        ],
                    ),
                    single_cycle,
                ],
            ),
        )
    )
    

def WarriorExtraSkills() -> BehaviorTree:
    return BehaviorTree(
            BehaviorTree.SequenceNode(
                name="Unlock Warrior Extra Skills",
                children=[
                    LogMessage("Traveling to Barradin State"),
                    BT.Travel(BARRADIN_STATE_MAP_ID),
                    merchant_cleanup(
                        exclude_models=ITEMS_BLACKLIST,
                        destroy_zero_value_items=True,
                    ),
                    BT.MoveAndAutoDialog(LITTLE_THOM_COORDS),
                    BT.AutoDialog(),
                    LogMessage("Warrior Extra skills Unlocked"),
                ],
            )
        )

    
def RangerExtraSkills() -> BehaviorTree:
    return CommonMapExit(
        travel_map_id=ASCALON_CITY_MAP_ID,
        path_tree=BehaviorTree(
            BehaviorTree.SequenceNode(
                name="Unlock Ranger Secondary Profession",
                children=[
                    LogMessage("Moving to Barradin State exit"),
                    BT.Move(GO_TO_GREEN_HILLS_COUNTY_COORDS),
                    BT.WaitForMapLoad(GREEN_HILLS_COUNTY_MAP_ID),
                    BT.MoveAndAutoDialog(WARMASTER_GRAST_COORDS),
                    BT.AutoDialog(),
                    BT.MoveAndKill(Vec2f(11586.69, 4460.53), Range.Earshot.value),
                    BT.MoveAndAutoDialog(WARMASTER_GRAST_COORDS),
                    BT.AutoDialog(),
                    BT.Travel(BARRADIN_STATE_MAP_ID),
                    BT.LoadSkillbar("OgESglcFaVxAAAAIA+m2"),
                    BT.MoveAndAutoDialog(DUKE_BARRADIN_COORDS),
                    BT.AutoDialog(),
                    BT.LoadSkillbar("OgESglcFaVxAAAAIA+m2"),
                    LogMessage("Warrior secondary Unlocked"),

                ],
            )
        ),
        exclude_models=ITEMS_BLACKLIST,
    )
    
    
def MonkExtraSkills() -> BehaviorTree:
    return CommonMapExit(
        travel_map_id=ASCALON_CITY_MAP_ID,
        path_tree=BehaviorTree(
            BehaviorTree.SequenceNode(
                name="Unlock Monk Secondary Profession",
                children=[
                    LogMessage("Moving to Barradin State exit"),
                    BT.Move(GO_TO_GREEN_HILLS_COUNTY_COORDS),
                    BT.WaitForMapLoad(GREEN_HILLS_COUNTY_MAP_ID),
                    BT.MoveAndAutoDialog(GADDEN_THE_PROTECTOR_COORDS),
                    BT.AutoDialog(),
                    BT.Travel(ASHFORD_ABBEY_MAP_ID),
                    BT.LoadSkillbar("OwISglcFgkf023bGAAAA"),
                    BT.MoveAndAutoDialog(BROTHER_MHENLO_COORDS, button_number=1),
                    BT.AutoDialog(),
                    LogMessage("Monk Extra skills Unlocked"),
                ],
            )
        ),
        exclude_models=ITEMS_BLACKLIST,
    )
    
def NecromancerExtraSkills() -> BehaviorTree:
    return CommonMapExit(
        travel_map_id=ASHFORD_ABBEY_MAP_ID,
        path_tree=BehaviorTree(
            BehaviorTree.SequenceNode(
                name="Unlock Necromancer Extra Skills",
                children=[
                    LogMessage("Moving to Necromancer Munne"),
                    BT.MoveAndAutoDialog(NECROMANCER_MUNNE_COORDS, button_number=1),
                    BT.AutoDialog(),
                    BT.Travel(ASHFORD_ABBEY_MAP_ID),
                    LogMessage("Necromancer Extra skills Unlocked"),
                ],
            )
        ),
        exclude_models=ITEMS_BLACKLIST,
        alternate_exit="The Catacombs",
    )
    
def MesmerExtraSkills() -> BehaviorTree:
    return BehaviorTree(
            BehaviorTree.SequenceNode(
                name="MesmerExtraSkills",
                children=[
                    BT.LogMessage("traveling to foibles fair to unlock mesmer extra skills"),
                    BT.Travel(FOIBLES_FAIR_MAP_ID),
                    merchant_cleanup(
                        exclude_models=ITEMS_BLACKLIST,
                        destroy_zero_value_items=True,
                    ),
                    BT.MoveAndAutoDialog(VASAAR_COORDS),
                    BT.AutoDialog(),
                    BT.LogMessage("Mesmer Extra skills Unlocked"),
                ]
            )
        )

def ElementalistExtraSkills() -> BehaviorTree:
    return BehaviorTree(
            BehaviorTree.SequenceNode(
                name="ElementalistExtraSkills",
                children=[
                    BT.LogMessage("traveling to foibles fair to unlock elementalist extra skills"),
                    BT.Travel(FOIBLES_FAIR_MAP_ID),
                    merchant_cleanup(
                        exclude_models=ITEMS_BLACKLIST,
                        destroy_zero_value_items=True,
                    ),
                    BT.MoveAndAutoDialog(RALENA_STORMBRINGER_COORDS),
                    BT.Wait(150),
                    BT.AutoDialog(),
                    CommonMapExit(
                        travel_map_id=FOIBLES_FAIR_MAP_ID,
                        path_tree=BehaviorTree(
                            BehaviorTree.SequenceNode(
                                name="Unlock Elementalist Extra Skills",
                                children=[
                                    LogMessage("Moving to Elementalist Aziure"),
                                    BT.MoveAndAutoDialog(ELEMENTALIST_AZIURE_COORDS),
                                    BT.Wait(150),
                                    BT.AutoDialog(),
                                    BT.Travel(FOIBLES_FAIR_MAP_ID),
                                    LogMessage("Elementalist Extra skills Unlocked"),
                                ],
                            )
                        ),
                        exclude_models=ITEMS_BLACKLIST,
                    ),
                    BT.LogMessage("Elementalist Extra skills Unlocked"),
                ]
            )
        )
    
def AcquireExtraSkills() -> BehaviorTree:
    tree = BehaviorTree.SequenceNode(
        name="Profession specific extra skills sequence",
        children=[
            BT.StoreProfessionNames(),
            BehaviorTree.SwitchNode(
                selector_fn=lambda node: node.blackboard.get("player_primary_profession_name", ""),
                cases=[
                    ("Warrior", lambda: WarriorExtraSkills()),
                    ("Ranger", lambda: RangerExtraSkills()),
                    ("Monk", lambda: MonkExtraSkills()),
                    ("Necromancer", lambda: NecromancerExtraSkills()),
                    ("Mesmer", lambda: MesmerExtraSkills()),
                    ("Elementalist", lambda: ElementalistExtraSkills()),
                ],
                name="RunProfessionSequence",
            ),
        ],
    )
    return BehaviorTree(tree)

def CommonExtraSkills() -> BehaviorTree:
    tree = BehaviorTree.SequenceNode(
        name="Common extra skills sequence",
        children=[
            CommonMapExit(
                travel_map_id=FORT_RANIK_MAP_ID,
                path_tree=BehaviorTree(
                    BehaviorTree.SequenceNode(
                        name="Unlock Common Ranger Extra Skills",
                        children=[
                            LogMessage("Moving to Ivor Trueshot"),
                            BT.MoveAndAutoDialog(IVOR_TRUESHOT_COORDS),
                            BT.Wait(150),
                            BT.AutoDialog(),
                            LogMessage("Ivor Trueshot Extra skills Unlocked"),
                        ],
                    )
                ),
                exclude_models=ITEMS_BLACKLIST,
            ),
            CommonMapExit(
                travel_map_id=FOIBLES_FAIR_MAP_ID,
                path_tree=BehaviorTree(
                    BehaviorTree.SequenceNode(
                        name="Unlock Common Ranger Extra Skills Aidan",
                        children=[
                            LogMessage("Moving to Aidan"),
                            BT.MoveAndAutoDialog(AIDAN_COORDS),
                            BT.Wait(150),
                            BT.AutoDialog(),
                            LogMessage("Aidan Extra skills Unlocked"),
                        ],
                    )
                ),
                exclude_models=ITEMS_BLACKLIST,
            ),
        ]
    )
    return BehaviorTree(tree)


def GettingStartedTree():
    return GetGettingStartedSequence(
        print_to_console=PRINT_TO_CONSOLE,
    )


def RunAllGettingStartedTree() -> BehaviorTree:
    return named_planner_steps_to_sequence(
        "RunAllGettingStarted",
        [
            *GettingStartedTree(),
            ("Unlock Pet", lambda: UnlockPet()),
            ("Acquire Weapon", lambda: AcquireWeapon()),
            ("Acquire Belt Pouch", lambda: AcquireBeltPouch(exclude_models=ITEMS_BLACKLIST)),
        ],
    )

ModelID.Ebon_Spider_Leg

def RunAllContentTree() -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.SequenceNode(
            name="RunAllContent",
            children=[
                subtree_step("Run All Getting Started", lambda: RunAllGettingStartedTree()),
                subtree_step("Run All Outpost Unlocks", lambda: RunAllOutpostUnlocksTree()),
                subtree_step("Run All Skills and Professions", lambda: RunAllSkillsAndProfessionsTree()),
                #subtree_step("Run All Farms", lambda: RunAllFarmsTree()),
            ],
        )
    )


def RunAllSkillsAndProfessionsTree() -> BehaviorTree:
    return BehaviorTree(
        BehaviorTree.SequenceNode(
            name="RunAllSkillsAndProfessions",
            children=[
                subtree_step("Unlock Extra Skills", lambda: AcquireExtraSkills()),
                subtree_step("Unlock Common Extra Skills", lambda: CommonExtraSkills()),
            ],
        )
    )


def _draw_help_marker(text: str) -> None:
    PyImGui.same_line(0, 6)
    ImGui.text("(?)")
    ImGui.show_tooltip(text)


def _draw_section_header(
    botting_tree: BottingTree,
    title: str,
    summary: str,
    tooltip: str,
    runner_name: str,
    runner_tree: Callable[[], BehaviorTree],
) -> None:
    ImGui.text(title)
    _draw_help_marker(tooltip)
    ImGui.text(summary)
    _draw_tree_button(
        botting_tree,
        runner_name,
        runner_tree,
        start_label=f"Run Section##{runner_name}",
    )
    ImGui.separator()


def _draw_compact_tree_entry(
    botting_tree: BottingTree,
    name: str,
    summary: str,
    tooltip: str,
    run_tree: BehaviorTree | TreeBuilder | None = None,
) -> None:
    ImGui.text(name)
    _draw_help_marker(tooltip)
    ImGui.text(summary)
    _draw_tree_button(
        botting_tree,
        name,
        run_tree,
        start_label=f"Run##{name}",
    )
    ImGui.separator()


def _draw_compact_named_steps_entry(
    botting_tree: BottingTree,
    name: str,
    summary: str,
    tooltip: str,
    steps_builder: Callable[[], list[tuple[str, Callable[[], BehaviorTree]]]],
    sequence_name: str,
) -> None:
    ImGui.text(name)
    _draw_help_marker(tooltip)
    ImGui.text(summary)
    _draw_named_steps_button(
        botting_tree,
        name,
        steps_builder,
        sequence_name=sequence_name,
        start_label=f"Run##{name}",
    )
    ImGui.separator()


def _draw_welcome_tab() -> None:
    ImGui.push_font("Bold", 22)
    ImGui.text("Welcome to Beautiful Pre-Searing!")
    ImGui.pop_font()

    if ImGui.collapsing_header("About this script", flags=0):
        ImGui.text_wrapped("This script is a comprehensive collection of quests and activities for the Pre-Searing area.")
        ImGui.text_wrapped("Use the Controls tab for all routines. Sections are grouped under compact collapsing headers.")
        ImGui.separator()

    if ImGui.collapsing_header("How to use", flags=0):
        ImGui.bullet_text("Set your looting filters")
        ImGui.bullet_text("Deactivate Automatic Handling in Inventory+")
        ImGui.bullet_text("Deactivate HeroAI or any other combat automator")
        ImGui.bullet_text("Create a new character")
        ImGui.bullet_text('Use "Run All Content" or a section runner to begin')
        ImGui.separator()

    ImGui.separator()


def _draw_controls_tab(botting_tree: BottingTree) -> None:
    ImGui.text("All routines")
    _draw_help_marker("Runs the broad progression flow. Use section runners below if you want a narrower scope.")
    ImGui.text("Starter progression, pet, weapon, belt pouch, and outpost unlocks.")
    _draw_tree_button(
        botting_tree,
        "Run All Content",
        lambda: RunAllContentTree(),
        start_label="Run All",
    )
    ImGui.separator()

    if ImGui.collapsing_header("Getting Started"):
        _draw_section_header(
            botting_tree,
            "Getting Started",
            "Main setup, pet unlock, weapon, and belt pouch.",
            "Runs the early progression block: starter quests, ranger pet unlock, weapon acquisition, and belt pouch.",
            "Run All Getting Started",
            lambda: RunAllGettingStartedTree(),
        )
        _draw_compact_named_steps_entry(
            botting_tree,
            "Getting Started",
            "Starter quest chain.",
            "Completes the early setup quests that unlock core pre-searing progression.",
            lambda: GettingStartedTree(),
            sequence_name="All quests sequence",
        )
        _draw_compact_tree_entry(
            botting_tree,
            "Unlock Pet",
            "Charm pet and unlock secondary.",
            "Captures the pet and completes the ranger secondary unlock path.",
            lambda: UnlockPet(),
        )
        _draw_compact_tree_entry(
            botting_tree,
            "Acquire Weapon",
            "Best-effort weapon progression.",
            "Attempts bonus/collector weapon progression and handles the warrior prep flow.",
            lambda: AcquireWeapon(),
        )
        _draw_compact_tree_entry(
            botting_tree,
            "Acquire Belt Pouch",
            "Inventory upgrade.",
            "Farms skale fins, exchanges for the belt pouch, and equips it.",
            lambda: AcquireBeltPouch(exclude_models=ITEMS_BLACKLIST),
        )

    if ImGui.collapsing_header("Outpost Unlocks"):
        _draw_section_header(
            botting_tree,
            "Outpost Unlocks",
            "Unlock travel paths and outposts.",
            "Runs the full outpost unlock sequence for the script's current pre-searing coverage.",
            "Run All Outpost Unlocks",
            lambda: RunAllOutpostUnlocksTree(),
        )
        _draw_compact_tree_entry(
            botting_tree,
            "Unlock Wizard's Folly",
            "Ashford -> Wizard's Folly -> Foible's Fair.",
            "Unlocks Wizard's Folly and the onward path toward Foible's Fair.",
            lambda: UnlockWizardsFolly(),
        )
        _draw_compact_tree_entry(
            botting_tree,
            "Unlock Barradin State",
            "Ascalon -> Green Hills -> Barradin.",
            "Unlocks Barradin State through the Green Hills route.",
            lambda: UnlockBarradinState(),
        )
        _draw_compact_tree_entry(
            botting_tree,
            "Unlock Fort Ranik",
            "Ashford -> Regent Valley -> Fort Ranik.",
            "Unlocks Fort Ranik using the Regent Valley route.",
            lambda: UnlockFortRanik(),
        )

    if ImGui.collapsing_header("Farms"):
        _draw_section_header(
            botting_tree,
            "Farms",
            "Repeatable material and item farming.",
            "Runs the farm section. Currently this is mainly the skale fin farm path.",
            "Run All Farms",
            lambda: RunAllFarmsTree(),
        )
        _draw_compact_tree_entry(
            botting_tree,
            "Skale Fin Farm",
            "Reusable skale fin loop.",
            "Farms skales for fins using the reusable route helper. Useful for belt pouch support or manual stock.",
            lambda: SkaleFarmLoopTree(),
        )

    if ImGui.collapsing_header("Quests"):
        ImGui.text("Quests")
        _draw_help_marker("Standalone quest routines that do not belong under the broader setup, unlock, or farm sections.")
        ImGui.text("Single-quest runs and quest-specific helpers.")
        ImGui.separator()
        _draw_compact_tree_entry(
            botting_tree,
            "Charr At The Gate",
            "Follow Rurik route and bail out.",
            "Runs the Charr At The Gate quest routine, following Rurik's path and exiting afterward.",
            lambda: CharrAtTheGate(),
        )

    if ImGui.collapsing_header("Skills and Professions"):
        _draw_section_header(
            botting_tree,
            "Skills and Professions",
            "Profession-specific and common skill unlocks.",
            "Runs both profession-specific extra skill unlocks and the shared/common extra skill routes.",
            "Run All Skills and Professions",
            lambda: RunAllSkillsAndProfessionsTree(),
        )
        _draw_compact_tree_entry(
            botting_tree,
            "Unlock Extra Skills",
            "Profession-specific unlock chain.",
            "Chooses the current primary profession route and unlocks its extra pre-searing skills.",
            lambda: AcquireExtraSkills(),
        )
        _draw_compact_tree_entry(
            botting_tree,
            "Unlock Common Extra Skills",
            "Shared ranger-related skill routes.",
            "Runs the common extra skill routes that are not tied to a single primary profession.",
            lambda: CommonExtraSkills(),
        )


#region Debug Tab
def _draw_debug_tab() -> None:
    global selected_debug_tree_name
    botting_tree = ensure_botting_tree()

    _draw_tree_button(
        botting_tree,
        "HeroAI Only",
        None,
        start_label="Start HeroAI Only",
    )
    ImGui.separator()

    tree_names = [
        "Getting Started",
        "HeroAI Only",
        "Unlock Pet",
        "Unlock Wizard's Folly",
        "Unlock Barradin State",
        "Unlock Fort Ranik",
        "Acquire Weapon",
        "Acquire Belt Pouch",
        "Skale Fin Farm",
        "Unlock Warrior Secondary Profession",
    ]
    current_tree_index = tree_names.index(selected_debug_tree_name) if selected_debug_tree_name in tree_names else 0

    if botting_tree.IsStarted():
        ImGui.text_wrapped(f"Active routine: {selected_debug_tree_name}")
        ImGui.text_wrapped("Stop the current routine to switch the debug context.")
    else:
        new_tree_index = PyImGui.combo("Debug Tree", current_tree_index, tree_names)
        if 0 <= new_tree_index < len(tree_names) and tree_names[new_tree_index] != selected_debug_tree_name:
            selected_debug_tree_name = tree_names[new_tree_index]
            if selected_debug_tree_name == "Getting Started":
                botting_tree.SetCurrentNamedPlannerSteps(
                    GettingStartedTree(),
                    name="All quests sequence",
                    auto_start=False,
                )
            elif selected_debug_tree_name == "HeroAI Only":
                botting_tree.SetCurrentTree(None, auto_start=False)
            elif selected_debug_tree_name == "Unlock Pet":
                botting_tree.SetCurrentTree(UnlockPet(), auto_start=False)
            elif selected_debug_tree_name == "Unlock Wizard's Folly":
                botting_tree.SetCurrentTree(UnlockWizardsFolly(), auto_start=False)
            elif selected_debug_tree_name == "Unlock Barradin State":
                botting_tree.SetCurrentTree(UnlockBarradinState(), auto_start=False)
            elif selected_debug_tree_name == "Unlock Fort Ranik":
                botting_tree.SetCurrentTree(UnlockFortRanik(), auto_start=False)
            elif selected_debug_tree_name == "Acquire Weapon":
                botting_tree.SetCurrentTree(AcquireWeapon(), auto_start=False)
            elif selected_debug_tree_name == "Acquire Belt Pouch":
                botting_tree.SetCurrentTree(
                    AcquireBeltPouch(
                        exclude_models=ITEMS_BLACKLIST,
                    ),
                    auto_start=False,
                )
            elif selected_debug_tree_name == "Skale Fin Farm":
                botting_tree.SetCurrentTree(SkaleFarmLoopTree(), auto_start=False)

    if PyImGui.button("Dump Tree Diagnostics"):
        dump_tree_diagnostics(botting_tree, selected_debug_tree_name)
    PyImGui.same_line(0, -1)
    ImGui.text_wrapped("Prints the live tree state and copies the dump to the clipboard.")


    if ImGui.collapsing_header("Draw Move Path Debug Options"):
        global draw_move_path, draw_move_path_labels, draw_move_path_thickness, draw_move_waypoint_radius, draw_move_current_waypoint_radius
        draw_move_path = PyImGui.checkbox("Draw Move Path", draw_move_path)
        draw_move_path_labels = PyImGui.checkbox("Draw Path Labels", draw_move_path_labels)
        draw_move_path_thickness = PyImGui.slider_float("Path Thickness", draw_move_path_thickness, 1.0, 6.0)
        draw_move_waypoint_radius = PyImGui.slider_float("Waypoint Radius", draw_move_waypoint_radius, 15.0, 100.0)
        draw_move_current_waypoint_radius = PyImGui.slider_float("Current Waypoint Radius", draw_move_current_waypoint_radius, 20.0, 120.0)

    botting_tree.DrawDebugConsole(
        child_id="BeautifulPreSearingLog",
        height=200,
        reverse_order=True,
        show_controls=True,
    )


#region tree button
def _draw_tree_button(
    botting_tree: BottingTree,
    name: str,
    run_tree: BehaviorTree | TreeBuilder | None = None,
    start_label: str | None = None,
) -> None:
    global selected_debug_tree_name
    start_button_label = start_label or f"Run {name}"
    if botting_tree.IsStarted() and selected_debug_tree_name == name:
        if PyImGui.button(f"Stop {name}"):
            botting_tree.Stop()
        PyImGui.same_line(0, -1)
        if botting_tree.IsPaused():
            if PyImGui.button(f"Unpause {name}"):
                botting_tree.Pause(False)
        else:
                if PyImGui.button(f"Pause {name}"):
                    botting_tree.Pause(True)
    else:
        if PyImGui.button(start_button_label):
            selected_debug_tree_name = name
            start_tree_with_heroai_enabled(
                botting_tree,
                run_tree() if callable(run_tree) else run_tree,
            )


def _draw_named_steps_button(
    botting_tree: BottingTree,
    name: str,
    steps_builder: Callable[[], list[tuple[str, Callable[[], BehaviorTree]]]],
    sequence_name: str,
    start_label: str | None = None,
) -> None:
    global selected_debug_tree_name
    start_button_label = start_label or f"Run {name}"
    if botting_tree.IsStarted() and selected_debug_tree_name == name:
        if PyImGui.button(f"Stop {name}"):
            botting_tree.Stop()
        PyImGui.same_line(0, -1)
        if botting_tree.IsPaused():
            if PyImGui.button(f"Unpause {name}"):
                botting_tree.Pause(False)
        else:
            if PyImGui.button(f"Pause {name}"):
                botting_tree.Pause(True)
    else:
        if PyImGui.button(start_button_label):
            selected_debug_tree_name = name
            start_named_steps_with_heroai_enabled(
                botting_tree,
                steps_builder(),
                name=sequence_name,
            )

#region draw
def draw() -> None:
    global INI_KEY, selected_debug_tree_name
    if not INI_KEY:
        return

    botting_tree = ensure_botting_tree()
    PyImGui.set_next_window_size((BANNER_WIDTH + 20, 0))
    if ImGui.Begin(ini_key=INI_KEY, name="Beautiful Pre-Searing", flags=PyImGui.WindowFlags.AlwaysAutoResize):
        if ImGui.begin_tab_bar("MainTabBar##BeautifulPreSearing"):
            if ImGui.begin_tab_item("Welcome"):
                ImGui.DrawTexture(TEXTURE_PATH, BANNER_WIDTH, BANNER_HEIGHT)
                ImGui.separator()
                _draw_welcome_tab()
                _draw_tree_button(
                    botting_tree,
                    "Run All Content",
                    lambda: RunAllContentTree(),
                    start_label="Run All Content",
                )
                ImGui.end_tab_item()
            if ImGui.begin_tab_item("Controls"):
                _draw_controls_tab(botting_tree)
                ImGui.end_tab_item()
            if ImGui.begin_tab_item("Debug"):
                _draw_debug_tab()
                ImGui.end_tab_item()
            ImGui.end_tab_bar()
    ImGui.End(ini_key=INI_KEY)

#region main
def main() -> None:
    global INI_KEY, initialized

    if not initialized:
        if not INI_KEY:
            INI_KEY = Settings(f"{INI_PATH}/{INI_FILENAME}", "account").name
            if not INI_KEY:
                return

        ensure_botting_tree().SetCurrentNamedPlannerSteps(
            GettingStartedTree(),
            name="All quests sequence",
            auto_start=False,
        )
        initialized = True

    botting_tree = ensure_botting_tree()
    botting_tree.tick()

    if draw_move_path:
        botting_tree.DrawMovePath(
            draw_labels=draw_move_path_labels,
            path_thickness=draw_move_path_thickness,
            waypoint_radius=draw_move_waypoint_radius,
            current_waypoint_radius=draw_move_current_waypoint_radius,
        )


if __name__ == "__main__":
    main()
