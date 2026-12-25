"""Background coroutines that keep consumables, morale and combat going."""

from typing import TYPE_CHECKING
from typing import Protocol
from typing import cast

from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Item import has_active_party_summon
from py4gw.engine.game.Item import has_summoning_sickness
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.consumables import SUMMONING_STONE_MODELS
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting.helpers import BottingHelpers
    
from typing import TYPE_CHECKING


#region UPKEEPERS
class _HeroAIPauseOwner(Protocol):
    def AcquireHeroAIHold(self, account_email: str) -> None: ...
    def ReleaseHeroAIHold(self, account_email: str) -> None: ...


class _Upkeepers:
    def __init__(self, parent: "BottingHelpers"):
        self.parent = parent.parent
        self._config = parent._config
        self._Events = parent.Events
        self.cancel_movement_triggered = False
        self._hero_ai_pause_holds: dict[str, tuple[str, _HeroAIPauseOwner]] = {}
        self._hero_ai_pause_cleanup_pending: set[str] = set()
        self._hero_ai_legacy_range_override_applied = False
        
    
    def apply_hero_ai_pause(self, reason: str = "upkeep") -> bool:
        """Acquire a reason-owned reference to Messaging's existing snapshot."""
        if reason in self._hero_ai_pause_holds:
            if reason not in self._hero_ai_pause_cleanup_pending:
                return True
            if not self.release_hero_ai_pause(reason):
                return False
        account_email = Player.GetAccountEmail()
        if not account_email or GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email) is None:
            return False

        from py4gw.engine.systems.widget_loader.widget_manager import get_widget_handler

        handler = get_widget_handler()
        if not handler:
            raise RuntimeError("Widget Manager is unavailable; cannot acquire HeroAI pause")
        widget = handler.get_widget_info("Messaging")
        owner_module = widget.module if widget is not None else None
        if (owner_module is None
                or not callable(getattr(owner_module, "AcquireHeroAIHold", None))
                or not callable(getattr(owner_module, "ReleaseHeroAIHold", None))):
            raise RuntimeError("Messaging's HeroAI pause owner is unavailable; restart PY4GW")
        owner = cast(_HeroAIPauseOwner, owner_module)
        self._hero_ai_pause_holds[reason] = (account_email, owner)
        try:
            owner.AcquireHeroAIHold(account_email)
        except Exception:
            # Acquire can retain its canonical snapshot when native cleanup
            # is temporarily unavailable. Retain its handle rather than lose it.
            self._hero_ai_pause_cleanup_pending.add(reason)
            try:
                self.release_hero_ai_pause(reason)
            except Exception:
                pass
            raise
        return True

    def release_hero_ai_pause(self, reason: str | None = "upkeep") -> bool:
        """Release captured-account references; keep unavailable cleanup pending."""
        reasons = list(self._hero_ai_pause_holds) if reason is None else [reason]
        complete = True
        for key in reasons:
            held = self._hero_ai_pause_holds.get(key)
            if held is None:
                continue
            account_email, owner = held
            if GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email) is None:
                complete = False
                continue
            owner.ReleaseHeroAIHold(account_email)
            del self._hero_ai_pause_holds[key]
            self._hero_ai_pause_cleanup_pending.discard(key)
        if not self._hero_ai_pause_holds:
            self.cancel_movement_triggered = False
        return complete

    def upkeep_hero_ai(self):
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.systems.hero_ai.settings import Settings
        from py4gw.engine.systems.widget_loader.widget_manager import get_widget_handler
        handler = get_widget_handler()

        def set_botting_range_mode(active: bool) -> None:
            if active:
                if not self._hero_ai_legacy_range_override_applied:
                    Settings().set_runtime_combat_range_mode_override(Settings.COMBAT_RANGE_MODE_LEGACY)
                    self._hero_ai_legacy_range_override_applied = True
            elif self._hero_ai_legacy_range_override_applied:
                Settings().set_runtime_combat_range_mode_override(None)
                self._hero_ai_legacy_range_override_applied = False

        while True:   
            pause_requested = bool(getattr(self._config.upkeep, "hero_ai_paused", None) and self._config.upkeep.hero_ai_paused.is_active())

            operator_paused = self._config.FSM.is_operator_paused()
            if pause_requested or operator_paused:
                if pause_requested:
                    self.apply_hero_ai_pause("upkeep")
                else:
                    self.release_hero_ai_pause("upkeep")
                if operator_paused:
                    self.apply_hero_ai_pause("operator")
                else:
                    self.release_hero_ai_pause("operator")

                # If an interaction started while moving, stop once and let it settle.
                if Agent.IsMoving(Player.GetAgentID()) and not self.cancel_movement_triggered:
                    yield from Routines.Yield.Movement.StopMovement()
                    self.cancel_movement_triggered = True

                yield from Routines.Yield.wait(200)
                continue
            elif self._hero_ai_pause_holds:
                if not self.release_hero_ai_pause(None):
                    yield from Routines.Yield.wait(200)
                    continue

            if not self._config.upkeep.hero_ai.is_active():
                set_botting_range_mode(False)
                if handler.is_widget_enabled("HeroAI"):
                    handler.disable_widget("HeroAI")
                yield from Routines.Yield.wait(500)
                continue

            set_botting_range_mode(True)
              
            if not (self.parent.config.pause_on_danger_fn()):
                self.cancel_movement_triggered = False
            
            if (self.parent.config.pause_on_danger_fn() and 
                Agent.IsMoving(Player.GetAgentID()) and
                not self.cancel_movement_triggered):
                yield from Routines.Yield.Movement.StopMovement()
                self.cancel_movement_triggered = True
                    
            if self._config.upkeep.hero_ai.is_active() and not handler.is_widget_enabled("HeroAI"):
                handler.enable_widget("HeroAI")
            elif not self._config.upkeep.hero_ai.is_active() and handler.is_widget_enabled("HeroAI"):
                handler.disable_widget("HeroAI")
            yield from Routines.Yield.wait(500)

    def upkeep_build_ticker(self):
        from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr
        from py4gw.engine.bot_building.Routines import Routines

        while True:
            if not self._config.upkeep.build_ticker.is_active():
                yield from Routines.Yield.wait(250)
                continue

            build = self._config.build_handler
            if build is None or type(build) is BuildMgr:
                yield from Routines.Yield.wait(250)
                continue

            try:
                yield from build.ProcessSkillCasting()
            except NotImplementedError:
                yield from Routines.Yield.wait(250)
        
    def upkeep_auto_inventory_management(self):
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.systems.inventory.AutoInventoryHandler import AutoInventoryHandler
        inventory_handler = AutoInventoryHandler()
        while True:
            if self._config.upkeep.auto_inventory_management.is_active() and not inventory_handler.module_active:
                inventory_handler.module_active = True
            elif not self._config.upkeep.auto_inventory_management.is_active() and inventory_handler.module_active:
                inventory_handler.module_active = False
                
            yield from Routines.Yield.wait(500)
        
    def upkeep_auto_loot(self):
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.game_data.game_data_enums import Range
        from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
        from py4gw.engine.systems.system_settings.loot_filters import LootFilters
        from py4gw.engine.systems.widget_loader.widget_manager import get_widget_handler
        def LootingRoutineActive():
            account_email = Player.GetAccountEmail()
            index, message = GLOBAL_CACHE.ShMem.PreviewNextMessage(account_email)

            if index == -1 or message is None:
                return False

            if message.Command != SharedCommandType.PickUpLoot:
                return False
            return True

        handler = get_widget_handler()

        while True:
            if not self._config.upkeep.auto_loot.is_active():
                yield from Routines.Yield.wait(500)
                continue

            # Enforce strict priority when combat is enabled:
            # combat > loot > movement.
            if handler.is_widget_enabled("HeroAI"):
                player_id = Player.GetAgentID()
                if (
                    self.parent.config.pause_on_danger_fn()
                    or Agent.IsInCombatStance(player_id)
                    or Routines.Checks.Agents.InAggro()
                    or Routines.Checks.Agents.IsCloseToAggro()
                    or Routines.Checks.Party.IsPartyMemberInDanger()
                ):
                    yield from Routines.Yield.wait(500)
                    continue
             
            if self.parent.config.pause_on_danger_fn():
                yield from Routines.Yield.wait(500)
                continue
            
            loot_array = LootFilters().GetLootArray(Range.Earshot.value)
            if len(loot_array) == 0:
                yield from Routines.Yield.wait(500)
                continue
            player_email = Player.GetAccountEmail()
            GLOBAL_CACHE.ShMem.SendMessage(
                player_email,
                player_email,
                SharedCommandType.PickUpLoot,
                (0, 0, 0, 0),
            )
            yield from Routines.Yield.wait(500)
            while LootingRoutineActive():
                yield from Routines.Yield.wait(100)
            


    def upkeep_armor_of_salvation(self):    
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.armor_of_salvation.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_ArmorOfSalvation()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_essence_of_celerity(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True: 
            if self._config.upkeep.essence_of_celerity.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_EssenceOfCelerity()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_grail_of_might(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.grail_of_might.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_GrailOfMight()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_green_rock_candy(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.green_rock_candy.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_GreenRockCandy()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_red_rock_candy(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.red_rock_candy.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_RedRockCandy()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_blue_rock_candy(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.blue_rock_candy.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_BlueRockCandy()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_birthday_cupcake(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.birthday_cupcake.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_BirthdayCupcake()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_slice_of_pumpkin_pie(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.slice_of_pumpkin_pie.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_SliceOfPumpkinPie()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_bowl_of_skalefin_soup(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.bowl_of_skalefin_soup.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_BowlOfSkalefinSoup()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_candy_apple(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.candy_apple.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_CandyApple()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_candy_corn(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.candy_corn.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_CandyCorn()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_drake_kabob(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.drake_kabob.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_DrakeKabob()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_golden_egg(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.golden_egg.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_GoldenEgg()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_pahnai_salad(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.pahnai_salad.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_PahnaiSalad()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_war_supplies(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.war_supplies.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_WarSupplies()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_alcohol(self):
        import PyEffects

        from py4gw.engine.bot_building.Routines import Routines
        target_alc_level = 2
        disable_drunk_effects = False
        if disable_drunk_effects:
            PyEffects.PyEffects.ApplyDrunkEffect(0, 0)
        while True:
            if self._config.upkeep.alcohol.is_active():
                
                yield from Routines.Yield.Upkeepers.Upkeep_Alcohol(target_alc_level, disable_drunk_effects)
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_city_speed(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.city_speed.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_City_Speed()
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_morale(self):
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.game.Map import Map
        while True:
            # Morale/death-penalty upkeep is explorable-only. Do not even enter
            # the morale consumable flow while idling in outposts.
            if not Map.IsExplorable():
                yield from Routines.Yield.wait(500)
            elif self._config.upkeep.four_leaf_clover.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_Morale(100)
            elif self._config.upkeep.honeycomb.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_Morale(110)
            elif self._config.upkeep.morale.is_active():
                target_morale = int(self._config.upkeep.morale.get("target_morale"))
                target_morale = max(0, min(110, target_morale))
                yield from Routines.Yield.Upkeepers.Upkeep_Morale(target_morale)
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_summoning_stone(self):
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.game.Agent import Agent
        from py4gw.engine.game.Map import Map
        from py4gw.engine.game.Player import Player
        from py4gw.engine.game_data.model_enums import ModelID
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE
        
        # Priority list for summoning stones (items)
        priority_stones = [
            ModelID.Legionnaire_Summoning_Crystal.value,  # Priority 1: Legionnaire
            ModelID.Igneous_Summoning_Stone.value,  # Priority 2: Igneous (if level < 20)
        ]
        
        # Other stones (items)
        other_stones = SUMMONING_STONE_MODELS

        while True:
            if self._config.upkeep.summoning_stone.is_active():
                # Check if we're in an explorable area
                if not Map.IsExplorable():
                    yield from Routines.Yield.wait(1000)
                    continue
                
                # Check if player is alive
                if Agent.IsDead(Player.GetAgentID()):
                    yield from Routines.Yield.wait(1000)
                    continue
                
                # Check if player has skill points (required to use summoning stones)
                current_sp, _ = Player.GetSkillPointData()
                if current_sp <= 0:
                    yield from Routines.Yield.wait(1000)
                    continue

                # Check if player has Summoning Sickness effect
                has_summoning_sickness_active = has_summoning_sickness(Player.GetAgentID())
                has_alive_summon = has_active_party_summon(GLOBAL_CACHE.Party.GetOthers())
                
                # Only use stone if no summoning sickness AND no alive summon exists
                if not has_summoning_sickness_active and not has_alive_summon:
                    # Try Legionnaire first
                    stone_id = GLOBAL_CACHE.Inventory.GetFirstModelID(priority_stones[0])
                    if stone_id:
                        GLOBAL_CACHE.Inventory.UseItem(stone_id)
                    else:
                        # Try Igneous if level < 20
                        level = Agent.GetLevel(Player.GetAgentID())
                        if level < 20:
                            stone_id = GLOBAL_CACHE.Inventory.GetFirstModelID(priority_stones[1])
                            if stone_id:
                                GLOBAL_CACHE.Inventory.UseItem(stone_id)
                        
                        # Try other stones if Legionnaire and Igneous not available
                        if not stone_id:
                            for stone_model_id in other_stones:
                                stone_id = GLOBAL_CACHE.Inventory.GetFirstModelID(stone_model_id)
                                if stone_id:
                                    GLOBAL_CACHE.Inventory.UseItem(stone_id)
                                    break
                
                yield from Routines.Yield.wait(1000)
            else:
                yield from Routines.Yield.wait(500)

    def upkeep_imp(self):
        from py4gw.engine.bot_building.Routines import Routines
        while True:
            if self._config.upkeep.imp.is_active():
                yield from Routines.Yield.Upkeepers.Upkeep_Imp()
            else:
                yield from Routines.Yield.wait(500)
