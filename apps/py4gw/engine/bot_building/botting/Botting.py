"""`Botting`: a bot written as a list of steps that run in order (coroutines on an FSM)."""

from functools import partial
from types import MethodType
from typing import Any
from typing import Callable
from typing import Optional

from py4gw.engine.bot_building.botting.actions.DIALOGS import _DIALOGS
from py4gw.engine.bot_building.botting.actions.EVENTS import _EVENTS
from py4gw.engine.bot_building.botting.actions.INTERACT import _INTERACT
from py4gw.engine.bot_building.botting.actions.ITEMS import _ITEMS
from py4gw.engine.bot_building.botting.actions.MAP import _MAP
from py4gw.engine.bot_building.botting.actions.MERCHANT import _MERCHANTS
from py4gw.engine.bot_building.botting.actions.MOVE import _MOVE
from py4gw.engine.bot_building.botting.actions.MULTIBOX import _MULTIBOX
from py4gw.engine.bot_building.botting.actions.PARTY import _PARTY
from py4gw.engine.bot_building.botting.actions.PLAYER import _PLAYER
from py4gw.engine.bot_building.botting.actions.PROPERTIES import _PROPERTIES
from py4gw.engine.bot_building.botting.actions.QUEST import _QUEST
from py4gw.engine.bot_building.botting.actions.SKILLBAR import _SKILLBAR
from py4gw.engine.bot_building.botting.actions.STATES import _STATES
from py4gw.engine.bot_building.botting.actions.TARGET import _TARGET
from py4gw.engine.bot_building.botting.actions.TEMPLATES import _TEMPLATES
from py4gw.engine.bot_building.botting.actions.UI import _UI
from py4gw.engine.bot_building.botting.actions.WAIT import _WAIT
from py4gw.engine.bot_building.botting.config import BotConfig
from py4gw.engine.bot_building.botting.helpers import BottingHelpers
from py4gw.engine.bot_building.build_base.build_mgr import BuildMgr


class BottingClass:
    def __init__(self, bot_name="DefaultBot",
                 #CONFIG
                 config_log_actions: bool = False,
                 config_halt_on_death: bool = True,
                 config_stop_on_party_wipe: bool = True,
                 config_pause_on_danger: bool = False,
                 config_movement_timeout: int = 15000,
                 config_movement_tolerance: int = 150,
                 config_draw_path: bool = False,
                 config_use_occlusion: bool = True,
                 config_snap_to_ground: bool = True,
                 config_snap_to_ground_segments: int = 8,
                 config_floor_offset: int = 20,
                 config_follow_path_color: Any = None,
                 custom_build: Optional[BuildMgr] = None,
                 #UPKEEP
                 #A
                 upkeep_alcohol_active: bool = False,
                 upkeep_alcohol_target_drunk_level: int = 2,
                 upkeep_alcohol_disable_visual: bool = True,
                 upkeep_armor_of_salvation_active: bool = False,
                 upkeep_armor_of_salvation_restock: int = 0,
                 upkeep_auto_inventory_management_active = False,
                 upkeep_auto_loot_active = False,
                 #B
                 upkeep_birthday_cupcake_active: bool = False,
                 upkeep_birthday_cupcake_restock: int = 0,
                 upkeep_blue_rock_candy_active: bool = False,
                 upkeep_blue_rock_candy_restock: int = 0,
                 upkeep_bowl_of_skalefin_soup_active: bool = False,
                 upkeep_bowl_of_skalefin_soup_restock: int = 0,
                 upkeep_build_ticker_active: bool = False,
                 #C
                 upkeep_candy_apple_active: bool = False,
                 upkeep_candy_apple_restock: int = 0,
                 upkeep_candy_corn_active: bool = False,
                 upkeep_candy_corn_restock: int = 0,
                 upkeep_city_speed_active: bool = False,
                 #D
                 upkeep_drake_kabob_active: bool = False,
                 upkeep_drake_kabob_restock: int = 0,
                 #E
                 upkeep_essence_of_celerity_active: bool = False,
                 upkeep_essence_of_celerity_restock: int = 0,
                 #F
                 upkeep_four_leaf_clover_active: bool = False,
                 upkeep_four_leaf_clover_restock: int = 0,
                 #G
                 upkeep_golden_egg_active: bool = False,
                 upkeep_golden_egg_restock: int = 0,
                 upkeep_grail_of_might_active: bool = False,
                 upkeep_grail_of_might_restock: int = 0,
                 upkeep_green_rock_candy_active: bool = False,
                 upkeep_green_rock_candy_restock: int = 0,
                 #H
                 upkeep_hero_ai_active: bool = False,
                 upkeep_honeycomb_active: bool = False,
                 upkeep_honeycomb_restock: int = 0,
                 #I
                 upkeep_imp_active: bool = False,
                 #L
                 leave_empty_inventory_slots: int = 0,
                 #M
                 upkeep_morale_active:bool = False,
                 upkeep_morale_target_level: int = 110,
                 #P
                 upkeep_pahnai_salad_active: bool = False,
                 upkeep_pahnai_salad_restock: int = 0,
                 #R
                 upkeep_red_rock_candy_active: bool = False,
                 upkeep_red_rock_candy_restock: int = 0,
                 #S
                 upkeep_slice_of_pumpkin_pie_active: bool = False,
                 upkeep_slice_of_pumpkin_pie_restock: int = 0,
                 #S
                 upkeep_summoning_stone_active: bool = False,
                 #W
                 upkeep_war_supplies_active: bool = False,
                 upkeep_war_supplies_restock: int = 0,
                    #merchants
                 upkeep_identify_kits_active: bool = False,
                 upkeep_identify_kits_restock: int = 2,
                 upkeep_salvage_kits_active: bool = False,
                 upkeep_salvage_kits_restock: int = 4,
                 ):
        #internal configuration
        self.bot_name = bot_name
        from py4gw.engine.systems.widget_loader import bot_registry as BotRegistry
        BotRegistry.register(self)

        self.config = BotConfig(self, bot_name,
                                config_log_actions=config_log_actions,
                                config_halt_on_death=config_halt_on_death,
                                config_stop_on_party_wipe=config_stop_on_party_wipe,
                                config_pause_on_danger=config_pause_on_danger,
                                config_movement_timeout=config_movement_timeout,
                                config_movement_tolerance=config_movement_tolerance,
                                config_draw_path=config_draw_path,
                                config_use_occlusion=config_use_occlusion,
                                config_snap_to_ground=config_snap_to_ground,
                                config_snap_to_ground_segments=config_snap_to_ground_segments,
                                config_floor_offset=config_floor_offset,
                                config_follow_path_color=config_follow_path_color,
                                custom_build=custom_build,
                                #UPKEEP
                                #A
                                alcohol_active=upkeep_alcohol_active,
                                alcohol_target_drunk_level=upkeep_alcohol_target_drunk_level,
                                alcohol_disable_visual=upkeep_alcohol_disable_visual,
                                armor_of_salvation_active=upkeep_armor_of_salvation_active,
                                armor_of_salvation_restock=upkeep_armor_of_salvation_restock,
                                auto_inventory_management_active=upkeep_auto_inventory_management_active,
                                auto_loot_active=upkeep_auto_loot_active,
                                #B
                                birthday_cupcake_active=upkeep_birthday_cupcake_active,
                                birthday_cupcake_restock=upkeep_birthday_cupcake_restock,
                                blue_rock_candy_active=upkeep_blue_rock_candy_active,
                                blue_rock_candy_restock=upkeep_blue_rock_candy_restock,
                                bowl_of_skalefin_soup_active=upkeep_bowl_of_skalefin_soup_active,
                                bowl_of_skalefin_soup_restock=upkeep_bowl_of_skalefin_soup_restock,
                                build_ticker_active=upkeep_build_ticker_active,
                                #C
                                candy_apple_active=upkeep_candy_apple_active,
                                candy_apple_restock=upkeep_candy_apple_restock,
                                candy_corn_active=upkeep_candy_corn_active,
                                candy_corn_restock=upkeep_candy_corn_restock,
                                city_speed_active=upkeep_city_speed_active,
                                #D
                                drake_kabob_active=upkeep_drake_kabob_active,
                                drake_kabob_restock=upkeep_drake_kabob_restock,
                                #E
                                essence_of_celerity_active=upkeep_essence_of_celerity_active,
                                essence_of_celerity_restock=upkeep_essence_of_celerity_restock,
                                #F
                                four_leaf_clover_active=upkeep_four_leaf_clover_active,
                                four_leaf_clover_restock=upkeep_four_leaf_clover_restock,
                                #G
                                golden_egg_active=upkeep_golden_egg_active,
                                golden_egg_restock=upkeep_golden_egg_restock,
                                grail_of_might_active=upkeep_grail_of_might_active,
                                grail_of_might_restock=upkeep_grail_of_might_restock,
                                green_rock_candy_active=upkeep_green_rock_candy_active,
                                green_rock_candy_restock=upkeep_green_rock_candy_restock,
                                #H
                                hero_ai_active=upkeep_hero_ai_active,
                                honeycomb_active=upkeep_honeycomb_active,
                                honeycomb_restock=upkeep_honeycomb_restock,
                                #I
                                imp_active=upkeep_imp_active,
                                #L
                                leave_empty_inventory_slots=leave_empty_inventory_slots,
                                #M
                                morale_active=upkeep_morale_active,
                                morale_target_level=upkeep_morale_target_level,
                                #P
                                pahnai_salad_active=upkeep_pahnai_salad_active,
                                pahnai_salad_restock=upkeep_pahnai_salad_restock,
                                #R
                                red_rock_candy_active=upkeep_red_rock_candy_active,
                                red_rock_candy_restock=upkeep_red_rock_candy_restock,
                                #S
                                slice_of_pumpkin_pie_active=upkeep_slice_of_pumpkin_pie_active,
                                slice_of_pumpkin_pie_restock=upkeep_slice_of_pumpkin_pie_restock,
                                summoning_stone_active=upkeep_summoning_stone_active,
                                #W
                                war_supplies_active=upkeep_war_supplies_active,
                                war_supplies_restock=upkeep_war_supplies_restock,
                                #merchants
                                identify_kits_active=upkeep_identify_kits_active,
                                identify_kits_restock=upkeep_identify_kits_restock,
                                salvage_kits_active=upkeep_salvage_kits_active,
                                salvage_kits_restock=upkeep_salvage_kits_restock
                                )

        self.helpers = BottingHelpers(self)
        #region SubClasses
        self.States = _STATES(self)
        self.Properties = _PROPERTIES(self)
        self.UI = _UI(self)
        self.Items = _ITEMS(self)
        self.Merchant = _MERCHANTS(self)
        self.Dialogs = _DIALOGS(self)
        self.Wait = _WAIT(self)
        self.Move = _MOVE(self)
        self.Map = _MAP(self)
        self.Interact = _INTERACT(self)
        self.Party = _PARTY(self)
        self.Player = _PLAYER(self)
        self.Events = _EVENTS(self)
        self.Target = _TARGET(self)
        self.SkillBar = _SKILLBAR(self)
        self.Multibox = _MULTIBOX(self)
        self.Templates = _TEMPLATES(self)
        self.Quest = _QUEST(self)

    #region internal Helpers
    def _start_coroutines(self):
        # add all upkeep coroutines once
        H = self.helpers.Upkeepers
        #return
        self.config.FSM.AddManagedCoroutine("keep_alcohol",        H.upkeep_alcohol())
        self.config.FSM.AddManagedCoroutine("keep_city_speed",     H.upkeep_city_speed())
        self.config.FSM.AddManagedCoroutine("keep_morale",         H.upkeep_morale())
        self.config.FSM.AddManagedCoroutine("keep_armor_salv",     H.upkeep_armor_of_salvation())
        self.config.FSM.AddManagedCoroutine("keep_celerity",       H.upkeep_essence_of_celerity())
        self.config.FSM.AddManagedCoroutine("keep_grail",          H.upkeep_grail_of_might())
        self.config.FSM.AddManagedCoroutine("keep_blue_candy",     H.upkeep_blue_rock_candy())
        self.config.FSM.AddManagedCoroutine("keep_green_candy",    H.upkeep_green_rock_candy())
        self.config.FSM.AddManagedCoroutine("keep_red_candy",      H.upkeep_red_rock_candy())
        self.config.FSM.AddManagedCoroutine("keep_cupcake",        H.upkeep_birthday_cupcake())
        self.config.FSM.AddManagedCoroutine("keep_pumpkin_pie",    H.upkeep_slice_of_pumpkin_pie())
        self.config.FSM.AddManagedCoroutine("keep_soup",           H.upkeep_bowl_of_skalefin_soup())
        self.config.FSM.AddManagedCoroutine("keep_candy_apple",    H.upkeep_candy_apple())
        self.config.FSM.AddManagedCoroutine("keep_candy_corn",     H.upkeep_candy_corn())
        self.config.FSM.AddManagedCoroutine("keep_drake_kabob",    H.upkeep_drake_kabob())
        self.config.FSM.AddManagedCoroutine("keep_golden_egg",     H.upkeep_golden_egg())
        self.config.FSM.AddManagedCoroutine("keep_pahnai_salad",   H.upkeep_pahnai_salad())
        self.config.FSM.AddManagedCoroutine("keep_war_supplies",   H.upkeep_war_supplies())
        self.config.FSM.AddManagedCoroutine("keep_imp",            H.upkeep_imp())
        self.config.FSM.AddManagedCoroutine("keep_summoning_stone", H.upkeep_summoning_stone())
        self.config.FSM.AddManagedCoroutine("keep_hero_ai",        H.upkeep_hero_ai())
        self.config.FSM.AddManagedCoroutine("keep_build_ticker",   H.upkeep_build_ticker())
        self.config.FSM.AddManagedCoroutine("keep_auto_inventory_management", H.upkeep_auto_inventory_management())
        self.config.FSM.AddManagedCoroutine("keep_auto_loot",      H.upkeep_auto_loot())
        self.config.events.start()

        """if self.States.coroutines:
            for name, routine_or_fn in list(self.States.coroutines.items()):
                self.config.FSM.AddManagedCoroutine(name, routine_or_fn)"""

    #region Routines
    def Routine(self):
        print("This method should be overridden in the subclass.")
        pass

    def SetMainRoutine(self, routine: Callable) -> None:
        """
        This method Overrides the main routine for the bot.
        """
        if isinstance(routine, MethodType):  # Already bound to its own object, so __get__ would not pass the bot.
            self.Routine = partial(routine, self)
            return
        try:
            self.Routine = routine.__get__(self, self.__class__)
        except AttributeError:
            self.Routine = routine

    def RebuildRoutine(self) -> bool:
        """Throw the steps away so the next Update builds them again, for example after a settings change.

        Does nothing and returns False while the bot is running.
        """
        if self.config.fsm_running:
            return False
        self.Stop()
        fsm = self.config.FSM
        fsm.states.clear()
        fsm.current_state = None
        fsm.state_counter = 0
        fsm.finished = False
        self.config.counters.clear_all()
        self.config.initialized = False
        return True

    def Start(self):
        if not self.helpers.Upkeepers.release_hero_ai_pause(None):
            return
        self.config.FSM.resume_by_operator()
        self.config.FSM.start()
        self.config.fsm_running = True

    def Stop(self):
        # Stop progression before cleanup, even if native restoration fails.
        self.config.fsm_running = False
        self.config.FSM.resume_by_operator()
        self.config.FSM.RemoveAllManagedCoroutines()
        self.config.FSM.stop()
        self.config.upkeep.hero_ai_paused.set_now("active", False)

        self.helpers.Upkeepers.release_hero_ai_pause(None)

    def _release_operator_pause(self) -> bool:
        return self.helpers.Upkeepers.release_hero_ai_pause("operator")

    def Pause(self):
        """Pause route progression and HeroAI through the shared snapshot owner."""
        if not self.config.fsm_running:
            return
        self.config.FSM.pause_by_operator()
        # Operator and temporary interaction pauses are independent references
        # to the same Messaging-owned snapshot, not competing option copies.
        try:
            self.helpers.Upkeepers.apply_hero_ai_pause("operator")
        finally:

            from py4gw.engine.bot_building.Routines import Routines
            from py4gw.engine.game.Player import Player

            # Moving to our current position is not a reliable cancellation of an
            # already-active click-to-move command. Queue the same short backwards
            # key action used by the proven StopMovement routine. This runs once;
            # it does not hold the player in place, so manual intervention remains
            # possible while the route is paused.
            Player.Move(*Player.GetXY())
            self.config.FSM.AddManagedCoroutine(
                "operator_pause_stop_movement",
                Routines.Yield.Movement.StopMovement(),
            )
            self.config.state_description = "Paused"

    def Resume(self):
        """Resume a route paused explicitly by the operator."""
        if not self.config.fsm_running:
            return
        if not self._release_operator_pause():
            return
        self.config.FSM.resume_by_operator()
        self.config.state_description = "Running"

    def StartAtStep(self, step_name: str) -> None:
        self.Stop()
        if not self.helpers.Upkeepers.release_hero_ai_pause(None):
            return
        self.config.FSM.resume_by_operator()
        self.config.fsm_running = True
        self.config.FSM.reset()
        self.config.FSM.jump_to_state_by_name(step_name)

    def ResetHeroAICombatState(
        self,
        active: bool = True,
        *,
        following: bool = True,
        avoidance: bool | None = None,
        looting: bool | None = None,
        targeting: bool = True,
        combat: bool = True,
        skills: bool = True,
    ) -> None:
        from py4gw.engine.game.Player import Player
        from py4gw.engine.systems.accounts.shared_memory.Globals import SHMEM_MAX_NUMBER_OF_SKILLS
        from py4gw.engine.systems.accounts.shared_memory.HeroAIOptionStruct import HeroAIOptionStruct
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE

        upkeepers = getattr(getattr(self, "helpers", None), "Upkeepers", None)
        if upkeepers is not None and not upkeepers.release_hero_ai_pause(None):
            return
        self.config.upkeep.hero_ai_paused.set_now("active", False)
        self.config.upkeep.hero_ai.set_now("active", active)

        account_email = Player.GetAccountEmail()
        if not account_email:
            return

        if avoidance is None:
            avoidance = active
        if looting is None:
            looting = active and combat

        options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(account_email) or HeroAIOptionStruct()
        options.Following = bool(following)
        options.Avoidance = bool(avoidance)
        options.Looting = bool(looting)
        options.Targeting = bool(targeting)
        options.Combat = bool(combat)
        if skills:
            for skill_index in range(SHMEM_MAX_NUMBER_OF_SKILLS):
                options.Skills[skill_index] = bool(active and combat)
        GLOBAL_CACHE.ShMem.SetHeroAIOptionsByEmail(account_email, options)

    #region Travel helpers
    def Travel_To_Random_District(
        self,
        target_map_id: int = 0,
        target_map_name: str = "",
        region_pool: str = "eu",
    ) -> None:
        """Travel to a random allowed region pool."""
        self.Map.Travel_To_Random_District(target_map_id, target_map_name, region_pool)

    def Update(self):
        if self.config.fsm_running:
            self.config.state_description = "Paused" if self.config.FSM.is_operator_paused() else "Running"
            
        if not self.config.fsm_running:
            self.helpers.Upkeepers.release_hero_ai_pause(None)
            self.config.FSM.stop()

        if not self.config.initialized:
            self.Routine()
            self.config.initialized = True
        if self.config.fsm_running:
            self._start_coroutines()
            self.config.FSM.update()

    def OverrideBuild(self, build: BuildMgr) -> None:
        self.config.build_handler = build
        if not build.is_combat_automator_compatible:
            self.config.upkeep.hero_ai.set_now("active", False)
            self.config.upkeep.hero_ai_paused.set_now("active", False)
            self.config.upkeep.build_ticker.set_now("active", True)
