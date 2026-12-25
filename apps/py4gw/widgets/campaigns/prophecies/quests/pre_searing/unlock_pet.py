
from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.map_constants import LAKESIDE_COUNTY_PRESEARING
from py4gw.engine.game_data.map_constants import REGENT_VALLEY_PRESEARING
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import ASHFORD_ABBEY_MAP_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import EXIT_TO_LAKESIDE_COUNTY_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import FROM_ASHFORD_ABBEY_TO_REGENT_VALLEY_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import MASTER_NENTE_ENC_STR
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import MELANDRU_STATUE_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import NEAR_MASTER_NENTE_COORDS
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.globals import STARTER_BOW_MODEL_ID
from py4gw.widgets.campaigns.prophecies.quests.pre_searing.helpers import LogMessage


#unlock ranger profession
def UnlockPet() -> BehaviorTree:
    def is_ranger_primary()-> bool:
        primary, _ = Agent.GetProfessionNames(Player.GetAgentID())
        return primary == "Ranger"

    PET_MODEL_ID: int = 1345
    CHARM_PET_SKILL_ID: int = 411

    return BT.Sequence(
        name="Unlocking Ranger Secondary Profession",
        map_id_or_name=ASHFORD_ABBEY_MAP_ID,
        children=[
            LogMessage("Exiting to Lakeside County"),
            BT.MoveAndExitMap(EXIT_TO_LAKESIDE_COUNTY_COORDS, target_map_id=LAKESIDE_COUNTY_PRESEARING),
            LogMessage("Exiting to Regent Valley"),
            BT.MoveAndExitMap(FROM_ASHFORD_ABBEY_TO_REGENT_VALLEY_COORDS, target_map_id=REGENT_VALLEY_PRESEARING),
            LogMessage("Going to Master Ranger Nente"),
            BT.Move(NEAR_MASTER_NENTE_COORDS),
            BT.MoveAndKill(Vec2f(-17157.31, 10246.58)),
            LogMessage("Interacting with Master Ranger Nente"),
            BT.HandleAutoQuest(pos=None,use_npc_model_or_enc_str= MASTER_NENTE_ENC_STR, buttons=[0, 0],),
            BT.ExecuteIfProfession(profession_name="Ranger",NodeToRun=BT.EquipItemByModelID(STARTER_BOW_MODEL_ID),),
            LogMessage("Interacting with Melandru Statue to charm pet"),
            BT.Move(MELANDRU_STATUE_COORDS, pause_on_combat=False),
            BT.MoveAndTargetByModelID(PET_MODEL_ID),
            BT.CastSkillID(CHARM_PET_SKILL_ID),
            BT.Wait(15000),
            LogMessage("Pet should be charmed, moving back to Master Ranger Nente"),
            
            
            BT.Move(MELANDRU_STATUE_COORDS[1]),
            BT.Move(MELANDRU_STATUE_COORDS[0]),
            BT.Move(NEAR_MASTER_NENTE_COORDS),
            LogMessage("Interacting with Master Ranger Nente to unlock Ranger secondary profession"),
            BT.MoveAndAutoDialogByModelID(
                modelID_or_encStr= MASTER_NENTE_ENC_STR,
                button_number=0,
            ),
            
            BehaviorTree.SelectorNode(
                name="Unlock Ranger Profession",
                children=[
                    BehaviorTree.ConditionNode(
                        name="Is Ranger Primary Profession",
                        condition_fn=is_ranger_primary,
                    ),
                    BT.AutoDialog(),
                ],
            ),
            
            LogMessage("Pet Charmed and Ranger secondary profession unlocked, activating HeroAI and traveling back to Ashford Abbey"),
            BT.Travel(ASHFORD_ABBEY_MAP_ID),
            LogMessage("Finished."),
            
        ],
    )
