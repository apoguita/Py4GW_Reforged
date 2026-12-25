#region Imports
import os
import traceback

import PyImGui

from py4gw.builds.any_profession.hero_ai import HeroAI_Build

MODULE_NAME = "HeroAI"

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.bot_building.build_base.build_mgr import BuildRegistry
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.hero_ai import resurrection_scroll
from py4gw.engine.systems.hero_ai import team_viewer_broadcast
from py4gw.engine.systems.hero_ai.cache_data import CacheData
from py4gw.engine.systems.hero_ai.follow.follower_runtime import FollowExecutionState
from py4gw.engine.systems.hero_ai.follow.follower_runtime import execute_follower_follow
from py4gw.engine.systems.hero_ai.follow.follower_runtime import get_follow_destination_distance
from py4gw.engine.systems.hero_ai.follow.follower_runtime import is_follow_recovery_active
from py4gw.engine.systems.hero_ai.ui import draw_configure_window
from py4gw.engine.systems.hero_ai.ui import draw_skip_cutscene_overlay
from py4gw.engine.systems.hero_ai.ui import tick_consumable_upkeep
from py4gw.engine.systems.hero_ai.ui_base import HeroAI_BaseUI
from py4gw.engine.systems.hero_ai.windows import HeroAI_FloatingWindows

#region GLOBALS
LOOT_THROTTLE_CHECK = ThrottledTimer(250)

cached_data = CacheData()
heroai_build = HeroAI_Build(cached_data)
build_registry = BuildRegistry(default_fallback_name="HeroAI")
map_quads : list[Map.Pathing.Quad] = []
#region Looting
def LootingNode(cached_data: CacheData)-> BehaviorTree.NodeState:
    options = cached_data.account_options
    if not options or not options.Looting:
        return BehaviorTree.NodeState.FAILURE

    if is_follow_recovery_active(cached_data, follow_execution_state):
        return BehaviorTree.NodeState.FAILURE
    
    if cached_data.data.in_aggro:
        return BehaviorTree.NodeState.FAILURE
    
    
    account_email = Player.GetAccountEmail()
    index, message = GLOBAL_CACHE.ShMem.PreviewNextMessage(account_email)

    if index != -1 and message and message.Command == SharedCommandType.PickUpLoot:
        if LOOT_THROTTLE_CHECK.IsExpired():
            return BehaviorTree.NodeState.FAILURE
        return BehaviorTree.NodeState.RUNNING
    
    if GLOBAL_CACHE.Inventory.GetFreeSlotCount() <= 1:
        return BehaviorTree.NodeState.FAILURE
    
    from py4gw.engine.systems.system_settings.loot_filters import LootFilters

    loot_array = LootFilters().GetLootArray(Range.Earshot.value)

    if len(loot_array) == 0:
        return BehaviorTree.NodeState.FAILURE

    self_account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(account_email)
    if self_account:
        GLOBAL_CACHE.ShMem.SendMessage(
            self_account.AccountEmail,
            self_account.AccountEmail,
            SharedCommandType.PickUpLoot,
            (0, 0, 0, 0),
        )
        LOOT_THROTTLE_CHECK.Reset()
        # Return RUNNING so the tree knows the task started
        return BehaviorTree.NodeState.RUNNING

    return BehaviorTree.NodeState.FAILURE




#region Combat
def HandleOutOfCombat(cached_data: CacheData):
    options = cached_data.account_options
    
    if not options or not options.Combat:  # halt operation if combat is disabled
        heroai_build.ResetTickExecution()
        return False
    
    if cached_data.data.in_aggro:
        return False

    if is_follow_recovery_active(cached_data, follow_execution_state):
        heroai_build.ResetTickExecution()
        return False

    player_agent_id = Player.GetAgentID()
    if cached_data.combat_handler.InCastingRoutine() or Agent.IsCasting(player_agent_id):
        return False

    heroai_build.set_cached_data(cached_data)
    next(heroai_build.Tick(is_in_combat=False), None)
    return heroai_build.DidTickSucceed()

def HandleCombat(cached_data: CacheData):
    options = cached_data.account_options
    
    if not options or not options.Combat:  # halt operation if combat is disabled
        heroai_build.ResetTickExecution()
        return False

    if is_follow_recovery_active(cached_data, follow_execution_state):
        heroai_build.ResetTickExecution()
        return False
    
    if not cached_data.data.in_aggro:
        return False

    heroai_build.set_cached_data(cached_data)
    next(heroai_build.Tick(is_in_combat=True), None)
    return heroai_build.DidTickSucceed()



#region Following
following_flag = False
follow_execution_state = FollowExecutionState()
FOLLOW_INI_FILENAMES = (
    "FollowModule_Formations.ini",
    "FollowModule_Settings.ini",
)
printed_widget_list = False

def _follow_ini_paths() -> list[str]:
    base_path = os.path.join(
        PySystem.Console.get_projects_path(),
        "Settings",
        "Global",
        "HeroAI",
    )
    return [os.path.join(base_path, filename) for filename in FOLLOW_INI_FILENAMES]

def _follow_ini_ready() -> bool:
    return all(os.path.exists(path) for path in _follow_ini_paths())

def EnsureFollowModuleIni() -> None:
    if _follow_ini_ready():
        return

    try:
        from py4gw.engine.systems.hero_ai.follow.editor import _init_once
        _init_once()
    except Exception as e:
        PySystem.Console.Log(MODULE_NAME, f"Follow formation INI bootstrap failed: {e}", PySystem.Console.MessageType.Error)

def Follow(cached_data: CacheData) -> BehaviorTree.NodeState:
    if not cached_data.data.is_leader:
        return execute_follower_follow(cached_data, follow_execution_state)
    
    return BehaviorTree.NodeState.FAILURE  # leader doesn't follow anyone

def handle_UI (cached_data: CacheData):
    global HeroAI_BT
    team_viewer_broadcast.tick()
    if not cached_data.ui_state_data.show_classic_controls:
        HeroAI_BaseUI.DrawEmbeddedWindow(cached_data)
    else:
        HeroAI_BaseUI.DrawControlPanelWindow(cached_data)
        if HeroAI_FloatingWindows.settings.ShowPartyPanelUI:
            HeroAI_BaseUI.DrawFollowerUI(cached_data)

    if HeroAI_BaseUI.show_debug:
        HeroAI_BaseUI.draw_debug_window(HeroAI_BT)

    HeroAI_FloatingWindows.show_ui(cached_data)
    HeroAI_BaseUI.DrawBuildMatchesWindow(cached_data, build_registry)
    HeroAI_BaseUI.DrawFollowFormationsQuickWindow(cached_data)
   
def initialize(cached_data: CacheData) -> bool:
    if not Routines.Checks.Map.MapValid():
        heroai_build.ClearBuildContract()
        return False
    
    if not GLOBAL_CACHE.Party.IsPartyLoaded():
        heroai_build.ResetTickExecution()
        return False
        
    if not Map.IsExplorable():  # halt operation if not in explorable area
        heroai_build.ClearBuildContract()
        return False

    if Map.IsInCinematic():  # halt operation during cinematic
        heroai_build.ResetTickExecution()
        return False
    
    HeroAI_BaseUI._process_flagging_runtime(cached_data)
    #HeroAI_FloatingWindows.draw_Targeting_floating_buttons(cached_data)     
    heroai_build.set_cached_data(cached_data)
    player_agent_id = Player.GetAgentID()
    if not Agent.IsAlive(player_agent_id) or Agent.IsKnockedDown(player_agent_id):
        heroai_build.ResetTickExecution()
    cached_data.UpdateCombat()
    return True

        
#region main  
#DEPRECATED FOR BEHAVIOUR TREE IMPLEMENTATION
#KEPT FOR REFERENCE
"""def UpdateStatus(cached_data: CacheData) -> bool:
    
    if (
            not Agent.IsAlive(Player.GetAgentID())
            or (HeroAI_FloatingWindows.DistanceToDestination(cached_data) >= Range.SafeCompass.value)
            or Agent.IsKnockedDown(Player.GetAgentID())
            or cached_data.combat_handler.InCastingRoutine()
            or Agent.IsCasting(Player.GetAgentID())
        ):
            return False

    
    if LootingRoutineActive():
        return True

    if HandleOutOfCombat(cached_data):
        return True

    if Agent.IsMoving(Player.GetAgentID()):
        return False

    if Loot(cached_data):
        return True

    if Follow(cached_data):
        cached_data.follow_throttle_timer.Reset()
        return True

    if HandleCombat(cached_data):
        cached_data.auto_attack_timer.Reset()
        return True

    return False"""

def IsUserInterrupting() -> bool:
    from py4gw.engine.basics.io_enums import Key
    io = PyImGui.get_io()
    
    if io.want_capture_keyboard or io.want_capture_mouse:
        return False
    
    movement_keys = [
        Key.W.value, Key.A.value, Key.S.value, Key.D.value,
        Key.Q.value, Key.E.value, Key.Z.value, Key.R.value,
        Key.UpArrow.value, Key.DownArrow.value, 
        Key.LeftArrow.value, Key.RightArrow.value
    ]
    
    for vk in movement_keys:
        if PyImGui.is_key_down(vk):
            return True

    if (PyImGui.is_mouse_down(0) and PyImGui.is_mouse_down(1)) or PyImGui.is_mouse_down(2):
        return True

    return False
    
    
GlobalGuardNode = BehaviorTree.SequenceNode(
    name="GlobalGuard",
    children=[
        BehaviorTree.ConditionNode(
            name="IsAlive",
            condition_fn=lambda:
                Agent.IsAlive(Player.GetAgentID())
        ),

        BehaviorTree.ConditionNode(
            name="DistanceSafe",
            condition_fn=lambda:
                get_follow_destination_distance(cached_data) < Range.SafeCompass.value
                or is_follow_recovery_active(cached_data, follow_execution_state)
        ),

        BehaviorTree.ConditionNode(
            name="NotKnockedDown",
            condition_fn=lambda:
                not Agent.IsKnockedDown(Player.GetAgentID())
        ),
        
    ],
)
  
CastingBlockNode = BehaviorTree.ConditionNode(
    name="IsCasting",
    condition_fn=lambda:
        BehaviorTree.NodeState.RUNNING
        if (
            (
                cached_data.combat_handler.InCastingRoutine()
                and not is_follow_recovery_active(cached_data, follow_execution_state)
            )
            or Agent.IsCasting(Player.GetAgentID())
        )
        else BehaviorTree.NodeState.SUCCESS
)

    
    
def movement_interrupt() -> BehaviorTree.NodeState:
    # During a smart unstuck detour, BT.Move must be ticked at full HeroAI
    # BT rate so it can steer the engine target continuously 
    if follow_execution_state.stuck.mode != "idle":
        return BehaviorTree.NodeState.FAILURE  # let Follow run every tick during detour
    if Agent.IsMoving(Player.GetAgentID()):
        return BehaviorTree.NodeState.SUCCESS   # block lower-priority automation for this tick
    return BehaviorTree.NodeState.FAILURE      # allow next branch


def user_interrupt() -> BehaviorTree.NodeState:
    #if IsUserInterrupting():
    #    return BehaviorTree.NodeState.SUCCESS   # block lower-priority automation for this tick
    return BehaviorTree.NodeState.FAILURE      # allow next branch


HeroAI_BT = BehaviorTree.SequenceNode(name="HeroAI_Main_BT",
    children=[
        # ---------- GLOBAL HARD GUARD ----------
        GlobalGuardNode,
        CastingBlockNode,

        # ---------- PRIORITY SELECTOR ----------
        BehaviorTree.SelectorNode(name="UpdateStatusSelector",
            children=[
                # Looting routine already active (allowed anytime)
                BehaviorTree.ActionNode(name="LootingRoutine",
                    action_fn=lambda: LootingNode(cached_data),
                ),

                # Out-of-combat behavior (allowed while moving)
                BehaviorTree.ActionNode(
                    name="HandleOutOfCombat",
                    action_fn=lambda: (
                        BehaviorTree.NodeState.SUCCESS
                        if HandleOutOfCombat(cached_data)
                        else BehaviorTree.NodeState.FAILURE
                    ),
                ),

                # User / external movement override (blocks below)
                BehaviorTree.ActionNode(
                    name="UserInterrupt",
                    action_fn=lambda: user_interrupt(),
                ),

                # Follow
                BehaviorTree.ActionNode(
                    name="Follow",
                    action_fn=lambda: Follow(cached_data),
                ),

                BehaviorTree.ActionNode(
                    name="MovementInterrupt",
                    action_fn=lambda: movement_interrupt(),
                ),

                # Combat
                BehaviorTree.ActionNode(
                    name="HandleCombat",
                    action_fn=lambda: (
                        cached_data.auto_attack_timer.Reset()
                        or BehaviorTree.NodeState.SUCCESS
                        if HandleCombat(cached_data)
                        else BehaviorTree.NodeState.FAILURE
                    ),
                ),
            ],
        ),
    ],
)


#region real_main
def configure():
    draw_configure_window(MODULE_NAME, HeroAI_FloatingWindows.configure_window)
    
modulo = 0

def main():
    global cached_data, map_quads, modulo
    
    try:
        cached_data.Update()
        tick_consumable_upkeep(cached_data)

        EnsureFollowModuleIni()
        HeroAI_FloatingWindows.update()
        handle_UI(cached_data)
        resurrection_scroll.tick()
        
        if initialize(cached_data):
            modulo += 1
            if modulo >= 2:
                modulo = 0
                HeroAI_BT.tick()
        else:
            map_quads.clear()
            HeroAI_BT.reset()



    except ImportError as e:
        PySystem.Console.Log(MODULE_NAME, f"ImportError encountered: {str(e)}", PySystem.Console.MessageType.Error)
        PySystem.Console.Log(MODULE_NAME, f"Stack trace: {traceback.format_exc()}", PySystem.Console.MessageType.Error)
    except ValueError as e:
        PySystem.Console.Log(MODULE_NAME, f"ValueError encountered: {str(e)}", PySystem.Console.MessageType.Error)
        PySystem.Console.Log(MODULE_NAME, f"Stack trace: {traceback.format_exc()}", PySystem.Console.MessageType.Error)
    except TypeError as e:
        PySystem.Console.Log(MODULE_NAME, f"TypeError encountered: {str(e)}", PySystem.Console.MessageType.Error)
        PySystem.Console.Log(MODULE_NAME, f"Stack trace: {traceback.format_exc()}", PySystem.Console.MessageType.Error)
    except Exception as e:
        # Catch-all for any other unexpected exceptions
        PySystem.Console.Log(MODULE_NAME, f"Unexpected error encountered: {str(e)}", PySystem.Console.MessageType.Error)
        PySystem.Console.Log(MODULE_NAME, f"Stack trace: {traceback.format_exc()}", PySystem.Console.MessageType.Error)
    finally:
        pass

def minimal():    
    draw_skip_cutscene_overlay()

def on_enable():
    heroai_build.ClearBuildContract()
    HeroAI_FloatingWindows.settings.reset()
    HeroAI_FloatingWindows.SETTINGS_THROTTLE.SetThrottleTime(50)

__all__ = ['main', 'configure', 'on_enable']
