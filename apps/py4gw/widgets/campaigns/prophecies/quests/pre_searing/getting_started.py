from typing import Callable

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.map_constants import ASCALON_CITY_PRESEARING
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import AMIN_SABERLIN_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import ARTEMIS_THE_RANGER_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import ASCALON_CITY_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import ASHFORD_ABBEY_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import CIGIO_THE_MONK_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import CLEAR_ENEMIES_AREA_RADIUS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import DEVONA_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import EXIT_ASCALON_CITY_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import GO_TO_ASHFORD_ABBEY_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import HAVERSDAN_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import HOWLAND_THE_ELEMENTALIST_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import LAKESIDE_COUNTY_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import LOST_GWEN_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import MEERAK_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import SEBEDOH_THE_MESMER_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import SIR_TYDIUS_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import TOWN_CRYER_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import VAN_THE_WARRIOR_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import VERATA_THE_NECROMANCER_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import VERATA_THE_NECROMANCER_ENC_STRING
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import WAIT_FOR_HAVERSDAN_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import LogMessage


def Sequence_001_Common() -> BehaviorTree:
    return BT.Sequence(
        name="Starting common sequence",
        map_id_or_name=ASCALON_CITY_PRESEARING,
        children=[
            LogMessage("Starting Absolute Pre-Searing"),
            LogMessage("Taking Quest with Town Crier"),
            BT.HandleAutoQuest(TOWN_CRYER_COORDS),
            LogMessage("Taking Quest with Sir Tydius"),
            BT.HandleAutoQuest(SIR_TYDIUS_COORDS, buttons=[0, 0]),
            LogMessage("Exiting map and moving to Lakeside County"),
            BT.MoveAndExitMap(EXIT_ASCALON_CITY_COORDS, target_map_id=LAKESIDE_COUNTY_MAP_ID),
        ],
    )

def Warrior_001_Sequence() -> BehaviorTree:
    SKALE_KILLSPOT_COORDS: Vec2f = Vec2f(4915.27, -2893.53)
    return BT.Sequence(
        name="Warrior 001 sequence",
        children=[
            LogMessage("Taking Quest with Van the Warrior"),
            BT.HandleAutoQuest(VAN_THE_WARRIOR_COORDS, buttons=[0, 0]),
            LogMessage("Moving to Skale killing spot"),
            BT.MoveAndKill(SKALE_KILLSPOT_COORDS, clear_area_radius=CLEAR_ENEMIES_AREA_RADIUS),
            LogMessage("area is clear, moving back to Van the Warrior"),
            BT.HandleAutoQuest(VAN_THE_WARRIOR_COORDS),
        ],
    )


def Ranger_001_Sequence() -> BehaviorTree:
    SKALE_KILLSPOT_COORDS: Vec2f = Vec2f(5702.27, -4308.52)

    return BT.Sequence(
        name="Ranger 001 sequence",
        children=[
            LogMessage("Taking Quest with Artemis the Ranger"),
            BT.HandleAutoQuest(ARTEMIS_THE_RANGER_COORDS, buttons=[0, 0]),
            LogMessage("Moving to Skale killing spot"),
            BT.MoveAndKill(SKALE_KILLSPOT_COORDS, clear_area_radius=CLEAR_ENEMIES_AREA_RADIUS),
            LogMessage("area is clear, moving back to Artemis the Ranger"),
            BT.HandleAutoQuest(ARTEMIS_THE_RANGER_COORDS),
        ],
    )

def Monk_001_Sequence() -> BehaviorTree:
    SKALE_KILLSPOT_COORDS: Vec2f = Vec2f(4915.27, -2893.53)
    
    return BT.Sequence(
        name="Monk 001 sequence",
        children=[
            LogMessage("Returning to Cigio the Monk"),
            BT.HandleAutoQuest(CIGIO_THE_MONK_COORDS, buttons=[0, 0]),
            LogMessage("Moving to Skale killing spot"),
            BT.MoveAndKill(SKALE_KILLSPOT_COORDS, clear_area_radius=CLEAR_ENEMIES_AREA_RADIUS),
            LogMessage("area is clear, moving to Gwen"),
            BT.MoveAndInteract(LOST_GWEN_COORDS,target_distance=Range.Area.value),
            LogMessage("moving back to Cigio the Monk"),
            BT.HandleAutoQuest(CIGIO_THE_MONK_COORDS),
        ],
    )

def Necromancer_001_Sequence() -> BehaviorTree:
    SKALE_KILLSPOT_COORDS: Vec2f = Vec2f(4583.08, 726.40)
    
    return BT.Sequence(
        name="Necromancer 001 sequence",
        children=[
            LogMessage("Taking Quest with Verata the Necromancer"),
            BT.HandleAutoQuest(VERATA_THE_NECROMANCER_COORDS, buttons=[0, 0]),
            LogMessage("Moving to Skale killing spot"),
            BT.MoveAndKill(SKALE_KILLSPOT_COORDS, clear_area_radius=CLEAR_ENEMIES_AREA_RADIUS),
            LogMessage("Waiting for Verata to finish Casting"),
            BT.HandleAutoQuest(pos=None, use_npc_model_or_enc_str=VERATA_THE_NECROMANCER_ENC_STRING,require_quest_marker=True),
        ],
    )


def Mesmer_001_Sequence() -> BehaviorTree:
    SKALE_KILLSPOT_COORDS: Vec2f = Vec2f(4583.08, 726.40)

    return BT.Sequence(
        name="Mesmer 001 sequence",
        children=[
            LogMessage("Taking Quest with Sebedoh the Mesmer"),
            BT.HandleAutoQuest(SEBEDOH_THE_MESMER_COORDS, buttons=[0, 0]),
            LogMessage("Moving to Skale killing spot"),
            BT.MoveAndKill(SKALE_KILLSPOT_COORDS, clear_area_radius=CLEAR_ENEMIES_AREA_RADIUS),
            LogMessage("area is clear, moving back to Sebedoh the Mesmer"),
            BT.HandleAutoQuest(SEBEDOH_THE_MESMER_COORDS),
        ],
    )

def Elementalist_001_Sequence() -> BehaviorTree:
    SKALE_KILLSPOT_COORDS: Vec2f = Vec2f(4915.27, -2893.53)
    CLEANUP_MODEL_IDS: tuple[int, ...] = (ModelID.Shimmering_Scale.value,)

    return BT.Sequence(
        name="Elementalist 001 sequence",
        children=[
            LogMessage("Taking Quest with Howland the Elementalist"),
            BT.HandleAutoQuest(HOWLAND_THE_ELEMENTALIST_COORDS, buttons=[0, 0]),
            LogMessage("Moving to Skale killing spot"),
            BT.MoveAndKill(SKALE_KILLSPOT_COORDS, clear_area_radius=CLEAR_ENEMIES_AREA_RADIUS),
            LogMessage("area is clear, moving back to Howland the Elementalist"),
            BT.HandleAutoQuest(HOWLAND_THE_ELEMENTALIST_COORDS),
            LogMessage("Cleaning up remaining quest items"),
            BT.DestroyItems(model_ids=list(CLEANUP_MODEL_IDS)),
        ],
    )



def Profession_Specific_Quest_001_Sequence() -> BehaviorTree:
    return BT.GetNodeByProfession(
        WarriorNode=Warrior_001_Sequence(),
        RangerNode=Ranger_001_Sequence(),
        MonkNode=Monk_001_Sequence(),
        NecromancerNode=Necromancer_001_Sequence(),
        MesmerNode=Mesmer_001_Sequence(),
        ElementalistNode=Elementalist_001_Sequence(),
    )

def Sequence_002_Common() -> BehaviorTree: 
    HAVERSDAN_WAIT_MS: int = 18000

    tree = BehaviorTree.SequenceNode(
        name="Starting common sequence",
        children=[
            LogMessage("Waiting for Haversdan to arrive"),
            BT.Move(WAIT_FOR_HAVERSDAN_COORDS),
            BT.Wait(duration_ms=HAVERSDAN_WAIT_MS, log=True),
            LogMessage("Moving to Haversdan"),
            BT.HandleAutoQuest(HAVERSDAN_COORDS),
            LogMessage("Moving to Ashford Devona"),
            BT.HandleAutoQuest(DEVONA_COORDS, buttons=[0, 0]),
            LogMessage("Moving to Ashford Abbey"),
            BT.MoveAndExitMap(GO_TO_ASHFORD_ABBEY_COORDS, target_map_id=ASHFORD_ABBEY_MAP_ID),
            LogMessage("Moving to Meerak"),
            BT.HandleAutoQuest(MEERAK_COORDS),
            LogMessage("Traveling to Ascalon City to turn in quests"),
            BT.Travel(ASCALON_CITY_MAP_ID),
            LogMessage("Turning in quests to Amin Saberlin"),
            BT.HandleAutoQuest(AMIN_SABERLIN_COORDS, buttons=[0, 0]),
            LogMessage("Routines complete"),
        ],
    )
    return BehaviorTree(tree)



def GetGettingStartedSequence(print_to_console: bool = True) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    global MODULE_NAME, PRINT_TO_CONSOLE
    MODULE_NAME = "GettingStartedSequence"
    PRINT_TO_CONSOLE = print_to_console
    return [
        ("Sequence_001_Common", lambda: Sequence_001_Common()),
        ("Profession_Specific_Quest_001_Sequence", lambda: Profession_Specific_Quest_001_Sequence()),
        ("Sequence_002_Common", lambda: Sequence_002_Common()),
    ]
