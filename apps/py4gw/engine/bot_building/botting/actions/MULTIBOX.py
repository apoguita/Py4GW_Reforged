"""`bot.Multibox`: steps that make the user's other accounts do something."""

#region STATES
from typing import TYPE_CHECKING

from py4gw.engine.game_data.consumables import CONSET_MODELS
from py4gw.engine.game_data.consumables import CONSUMABLE_MODELID_TO_EFFECT_NAME
from py4gw.engine.game_data.consumables import PCON_MODELS
from py4gw.engine.systems.widget_loader.widget_manager import get_widget_handler

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting.helpers import BottingClass

from py4gw.engine.game_data.model_enums import ModelID


#region Multibox
class _MULTIBOX:
    def __init__(self, parent: "BottingClass"):
        self.parent = parent
        self._config = parent.config
        self._helpers = parent.helpers
        
    def ResignParty(self):
        self._helpers.Multibox.resign_party()

    def DonateFaction(self):
        self._helpers.Multibox.donate_faction()
        
    def SendDialogToTarget(self, dialog_id: int):
        self._helpers.Multibox.send_dialog_to_target(dialog_id)
        
    def PixelStack(self):
        self._helpers.Multibox.pixel_stack()
        
    def InteractWithTarget(self):
        self._helpers.Multibox.interact_with_target()
        
    def UseConsumable(self, item_id, skill_id):
        self._helpers.Multibox.use_consumable((item_id, skill_id, 0, 0))
        
    def _use(self, model_id: int) -> None:
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE

        self.UseConsumable(model_id, GLOBAL_CACHE.Skill.GetID(CONSUMABLE_MODELID_TO_EFFECT_NAME[model_id]))

    def UseEssenceOfCelerity(self):
        self._use(ModelID.Essence_Of_Celerity.value)
        
    def UseGrailOfMight(self):
        self._use(ModelID.Grail_Of_Might.value)
        
    def UseArmorOfSalvation(self):
        self._use(ModelID.Armor_Of_Salvation.value)
    
    def UseBirthdayCupcake(self):
        self._use(ModelID.Birthday_Cupcake.value)
        
    def UseGoldenEgg(self):
        self._use(ModelID.Golden_Egg.value)
        
    def UseCandyCorn(self):
        self._use(ModelID.Candy_Corn.value)
        
    def UseCandyApple(self):
        self._use(ModelID.Candy_Apple.value)
        
    def UsePumpkinPie(self):
        self._use(ModelID.Slice_Of_Pumpkin_Pie.value)
        
    def UseDrakeKabob(self):
        self._use(ModelID.Drake_Kabob.value)
        
    def UseBowlOfSkalefinSoup(self):
        self._use(ModelID.Bowl_Of_Skalefin_Soup.value)
        
    def UsePahnaiSalad(self):
        self._use(ModelID.Pahnai_Salad.value)
        
    def UseWarSupplies(self):
        self._use(ModelID.War_Supplies.value)

    def UseSummoningStone(self):
        self._helpers.Multibox.use_summoning_stone()
   
   
    def UseConset(self):
        for model_id in CONSET_MODELS:
            self._use(model_id)

    def UsePcons(self):
        for model_id in PCON_MODELS:
            self._use(model_id)

    def UseAllConsumables(self):
        self.UseConset()
        self.UsePcons()

    def RestockItems(self, items):
        """Restock per-model target quantities on every account in the current party."""
        self._helpers.Multibox.restock_items(items)

    def RestockAllPcons(self, quantity: int = 250):
        self._helpers.Multibox.restock_all_pcons(quantity)

    def RestockConset(self, quantity: int = 250):
        self._helpers.Multibox.restock_conset(quantity)

    def RestockResurrectionScroll(self, quantity: int = 250):
        self._helpers.Multibox.restock_resurrection_scroll(quantity)

    def RestockSummoningStones(self, quantity: int = 250):
        self._helpers.Multibox.restock_summoning_stones(quantity)

    def WithdrawGold(self, target_gold: int = 10000, deposit_all: bool = True):
        self._helpers.Multibox.withdraw_gold(target_gold, deposit_all)

    def EnableWidget(self, widget_name: str):
        self._helpers.Multibox.enable_widget(widget_name)

    def DisableWidget(self, widget_name: str):
        self._helpers.Multibox.disable_widget(widget_name)

    def ApplyWidgetPolicy(
        self,
        enable_widgets: tuple[str, ...] = (),
        disable_widgets: tuple[str, ...] = (),
        apply_local: bool = True,
    ):
        """Apply widget enable/disable policy locally and via multibox messaging."""
        if apply_local:
            widget_handler = get_widget_handler()
            for widget_name in enable_widgets:
                if not widget_handler.is_widget_enabled(widget_name):
                    widget_handler.enable_widget(widget_name)
                if widget_name == "HeroAI":
                    self.parent.ResetHeroAICombatState(
                        active=True,
                        following=True,
                        avoidance=True,
                        looting=True,
                        targeting=True,
                        combat=True,
                        skills=True,
                    )
            for widget_name in disable_widgets:
                if widget_handler.is_widget_enabled(widget_name):
                    widget_handler.disable_widget(widget_name)
                if widget_name == "HeroAI":
                    self.parent.ResetHeroAICombatState(
                        active=False,
                        following=False,
                        avoidance=False,
                        looting=False,
                        targeting=False,
                        combat=False,
                        skills=True,
                    )

        for widget_name in enable_widgets:
            self.EnableWidget(widget_name)
        for widget_name in disable_widgets:
            self.DisableWidget(widget_name)

    def SummonAllAccounts(self):
        self._helpers.Multibox.summon_all_accounts()
        
    def SummonAccount(self, account_email: str):
        self._helpers.Multibox.summon_account_by_email(account_email)
        
    def InviteAllAccounts(self):
        self._helpers.Multibox.invite_all_accounts()
        
    def InviteAccount(self, account_email: str):
        self._helpers.Multibox.invite_account_by_email(account_email)
        
    def KickAllAccounts(self):
        self._helpers.Multibox.kick_all_accounts()

    def KickAccount(self, account_email: str):
        self._helpers.Multibox.kick_account_by_email(account_email)

    def SetAccountIsolation(self, isolated: bool, account_email: str = ""):
        self._helpers.Multibox.set_account_isolation(isolated, account_email)

    def LeavePartyOnAllAccounts(self):
        self._helpers.Multibox.leave_party_on_all_accounts()

    def AbandonQuest(self, quest_id: int):
        """Abandon a quest for the leader and broadcast to all other accounts via multibox messaging."""
        self._helpers.Multibox.abandon_quest(quest_id)

    def EquipItemOnAccount(self, char_name: str, model_id: int):
        """Send an equip command for model_id to the account with the given character name."""
        self._helpers.Multibox.equip_item_on_account(char_name, model_id)

    def EquipItemOnAllAccounts(self, char_name_to_model_id: dict):
        """Equip armor/items on accounts using a per-character model_id mapping.

        Since each account may have a different model_id for the same armor piece,
        pass a dict of {character_name: model_id} pairs.

        Example:
            bot.Multibox.EquipItemOnAllAccounts({
                "Warrior Dude":  12345,
                "Necro Gal":     67890,
                "Ranger Guy":    11111,
            })
        """
        self._helpers.Multibox.equip_item_on_all_accounts(char_name_to_model_id)

    def LoadSkillTemplateOnAccount(self, char_name: str, template: str):
        """Send a skill template to the account with the given character name.

        Example:
            bot.Multibox.LoadSkillTemplateOnAccount("Warrior Dude", "OgcAQ3lTQ0kAAAAAAAAAAA")
        """
        self._helpers.Multibox.load_skill_template_on_account(char_name, template)

    def LoadSkillTemplateOnAllAccounts(self, char_name_to_template: dict):
        """Load skill templates on each account using a per-character template mapping.

        Pass a dict of {character_name: template_code} pairs.

        Example:
            bot.Multibox.LoadSkillTemplateOnAllAccounts({
                "Warrior Dude": "OgcAQ3lTQ0kAAAAAAAAAAA",
                "Necro Gal":    "OQdAQ3lTQ0kAAAAAAAAAAA",
                "Ranger Guy":   "OwcAQ3lTQ0kAAAAAAAAAAA",
            })
        """
        self._helpers.Multibox.load_skill_template_on_all_accounts(char_name_to_template)

#endregion
