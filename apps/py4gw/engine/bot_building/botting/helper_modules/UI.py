"""The drawing behind `bot.UI`."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from py4gw.engine.bot_building.botting.helpers import BottingHelpers
    
from typing import TYPE_CHECKING

from py4gw.engine.game.frame_tree.frame import Frame
from py4gw.engine.game.frame_tree.frame_ids import FrameId

from .decorators import _yield_step


#region UI
class _UI:
    def __init__(self, parent: "BottingHelpers"):
        self.parent = parent.parent
        self._config = parent._config
        self._helpers = parent
        self._Events = parent.Events  
        self.Keybinds = self._Keybinds(self) 
    
    def iter_cancel_skill_reward_window(self):
        from py4gw.engine.bot_building.Routines import Routines
        global bot  
        yield from Routines.Yield.wait(500)
        cancel_button_frame_id = Frame(FrameId.CancelButton)  # Cancel button frame ID
        if not cancel_button_frame_id.exists:
            return  # No skill reward window open, nothing to cancel
        
        while not cancel_button_frame_id.exists:
            yield from Routines.Yield.wait(1000)
            return
        
        cancel_button_frame_id.click()
        yield from Routines.Yield.wait(1000)
        
    def iter_open_all_bags(self):
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE
        
        if GLOBAL_CACHE.Inventory.IsInventoryBagsOpen():
            return
        
        yield from Routines.Yield.Keybinds.ToggleAllBags()
        
    def iter_close_all_bags(self):
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.systems.global_cache import GLOBAL_CACHE
        
        if not GLOBAL_CACHE.Inventory.IsInventoryBagsOpen():
            return
        
        yield from Routines.Yield.Keybinds.ToggleAllBags()
        
        
    def iter_frame_click(self, frame):
        from py4gw.engine.basics.Console import Console
        from py4gw.engine.basics.Console import ConsoleLog
        from py4gw.engine.bot_building.Routines import Routines
        yield from Routines.Yield.wait(500)
        if not frame.is_usable:
            ConsoleLog("UI Helper", f"Frame {frame} does not exist.", Console.MessageType.Error)
            self._Events.on_unmanaged_fail()
            return
        frame.click()
        yield from Routines.Yield.wait(500)
        
    def iter_frame_click_on_bag_slot(self, bag_id:int, slot:int):
        from py4gw.engine.basics.Console import Console
        from py4gw.engine.basics.Console import ConsoleLog
        from py4gw.engine.bot_building.Routines import Routines
        yield from Routines.Yield.wait(500)
        
        def _get_parent_hash():
            INVENTORY_FRAME_HASH = 291586130  
            return INVENTORY_FRAME_HASH

        def _get_offsets(bag_id:int, slot:int):
            return [0,0,0,bag_id-1,slot+2]

        frame_id = Frame.bag_slot(bag_id, slot)
        if not frame_id.exists:
            ConsoleLog("UI Helper", f"Frame does not exist for bag {bag_id} slot {slot}.", Console.MessageType.Error)
            self._Events.on_unmanaged_fail()
            return
        
        frame_id.click()
        yield from Routines.Yield.wait(125)
        
    def iter_bag_item_click(self, bag_id:int, slot:int):
        from py4gw.engine.basics.Console import Console
        from py4gw.engine.basics.Console import ConsoleLog
        from py4gw.engine.bot_building.Routines import Routines
        yield from Routines.Yield.wait(500)
        
        def _get_parent_hash():
            INVENTORY_FRAME_HASH = 291586130  
            return INVENTORY_FRAME_HASH

        def _get_offsets(bag_id:int, slot:int):
            return [0,0,0,bag_id-1,slot+2]

        frame_id = Frame.bag_slot(bag_id, slot)
        if not frame_id.exists:
            ConsoleLog("UI Helper", f"Frame does not exist for bag {bag_id} slot {slot}.", Console.MessageType.Error)
            self._Events.on_unmanaged_fail()
            return
        
        frame_id.mouse_action(4)
        yield from Routines.Yield.wait(125)

        
    def iter_bag_item_double_click(self, bag_id:int, slot:int):
        from py4gw.engine.basics.Console import Console
        from py4gw.engine.basics.Console import ConsoleLog
        from py4gw.engine.bot_building.Routines import Routines
        yield from Routines.Yield.wait(500)
        
        def _get_parent_hash():
            INVENTORY_FRAME_HASH = 291586130 
            return INVENTORY_FRAME_HASH

        def _get_offsets(bag_id:int, slot:int):
            return [0,0,0,bag_id-1,slot+2]

        frame_id = Frame.bag_slot(bag_id, slot)
        if not frame_id.exists:
            ConsoleLog("UI Helper", f"Frame does not exist for bag {bag_id} slot {slot}.", Console.MessageType.Error)
            self._Events.on_unmanaged_fail()
            return

        frame_id.mouse_action(9)
        yield from Routines.Yield.wait(60)
        frame_id.mouse_click_action(9)
        yield from Routines.Yield.wait(125)
    
    @_yield_step(label="CancelSkillRewardWindow", counter_key="CANCEL_SKILL_REWARD_WINDOW")
    def cancel_skill_reward_window(self):
        yield from self.iter_cancel_skill_reward_window()
            
            
    @_yield_step(label="SendChatMessage", counter_key="SEND_CHAT_MESSAGE")
    def send_chat_message(self, channel: str, message: str):
        from py4gw.engine.bot_building.Routines import Routines
        yield from Routines.Yield.Player.SendChatMessage(channel, message)
        
    @_yield_step(label="SendChatCommand", counter_key="SEND_CHAT_COMMAND")
    def send_chat_command(self, command: str):
        from py4gw.engine.bot_building.Routines import Routines
        yield from Routines.Yield.Player.SendChatCommand(command)

    @_yield_step(label="PrintMessageToConsole", counter_key="SEND_CHAT_MESSAGE")
    def print_message_to_console(self, source:str, message: str):
        from py4gw.engine.bot_building.Routines import Routines
        yield from Routines.Yield.Player.PrintMessageToConsole(source, message)

    @_yield_step(label="ToggleSkillsAndAttributes", counter_key="TOGGLE_SKILLS_AND_ATTRIBUTES")
    def toggle_skills_and_attributes(self):
        from py4gw.engine.bot_building.Routines import Routines
        yield from Routines.Yield.Keybinds.OpenSkillsAndAttributes()


    @_yield_step(label="OpenAllBags", counter_key="OPEN_ALL_BAGS")
    def open_all_bags(self):
        yield from self.iter_open_all_bags()
    @_yield_step(label="CloseAllBags", counter_key="CLOSE_ALL_BAGS")
    def close_all_bags(self):
        yield from self.iter_close_all_bags()
        
    @_yield_step(label="FrameClick", counter_key="FRAME_CLICK")
    def frame_click(self, frame):
        yield from self.iter_frame_click(frame)
        
    @_yield_step(label="FrameClickOnBagSlot", counter_key="FRAME_CLICK_ON_BAG_SLOT")
    def frame_click_on_bag_slot(self, bag_id:int, slot:int):
        yield from self.iter_frame_click_on_bag_slot(bag_id, slot)
        
    @_yield_step(label="BagItemClick", counter_key="BAG_ITEM_CLICK")
    def bag_item_click(self, bag_id:int, slot:int):
        yield from self.iter_bag_item_click(bag_id, slot)
        
    @_yield_step(label="BagItemDoubleClick", counter_key="BAG_ITEM_DOUBLE_CLICK")
    def bag_item_double_click(self, bag_id:int, slot:int):
        yield from self.iter_bag_item_double_click(bag_id, slot)
        
    class _Keybinds:
        def __init__(self, parent: "_UI"):
            self.parent = parent
            self._helpers = self.parent._helpers
            self._config = self.parent._config

        @_yield_step(label="DropBundle", counter_key="DROP_BUNDLE")
        def drop_bundle(self):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.DropBundle()
        
        @_yield_step(label="CloseAllPanels", counter_key="CLOSE_ALL_PANELS")
        def close_all_panels(self):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.CloseAllPanels()
            
        @_yield_step(label="toggle_inventory", counter_key="TOGGLE_INVENTORY")
        def toggle_inventory(self):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.ToggleInventory()
            
        @_yield_step(label="toggle_all_bags", counter_key="TOGGLE_ALL_BAGS")
        def toggle_all_bags(self):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.ToggleAllBags()
            
        @_yield_step(label="open_mission_map", counter_key="OPEN_MISSION_MAP")
        def open_mission_map(self):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.OpenMissionMap()
            
        @_yield_step(label="cycle_equipment_set", counter_key="CYCLE_EQUIPMENT_SET")
        def cycle_equipment_set(self):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.CycleEquipment()

        @_yield_step(label="activate_weapon_set", counter_key="ACTIVATE_WEAPON_SET")
        def activate_weapon_set(self, set_number:int=1):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.ActivateWeaponSet(set_number)
            
        @_yield_step(label="move_fordward", counter_key="MOVE_FORWARD")
        def move_forward(self, duration_ms:int=500):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.MoveForwards(duration_ms)
            
        @_yield_step(label="move_backward", counter_key="MOVE_BACKWARD")
        def move_backward(self, duration_ms:int=500):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.MoveBackwards(duration_ms)
            
        @_yield_step(label="turn_left", counter_key="TURN_LEFT")
        def turn_left(self, duration_ms:int=500):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.TurnLeft(duration_ms)
            
        @_yield_step(label="turn_right", counter_key="TURN_RIGHT")
        def turn_right(self, duration_ms:int=500):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.TurnRight(duration_ms)
            
        @_yield_step(label="strafe_left", counter_key="STRAFE_LEFT")
        def strafe_left(self, duration_ms:int=500):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.StrafeLeft(duration_ms)
            
        @_yield_step(label="strafe_right", counter_key="STRAFE_RIGHT")
        def strafe_right(self, duration_ms:int=500):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.StrafeRight(duration_ms)
            
        @_yield_step(label="cancel_action", counter_key="CANCEL_ACTION")
        def cancel_action(self):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.CancelAction()
            
        @_yield_step(label="clear_party_commands", counter_key="CLEAR_PARTY_COMMANDS")
        def clear_party_commands(self): 
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.ClearPartyCommands()
            
        @_yield_step(label="use_skill", counter_key="USE_SKILL")
        def use_skill(self, slot_number:int):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.UseSkill(slot_number)
            
        @_yield_step(label="use_hero_skill", counter_key="USE_HERO_SKILL")
        def use_hero_skill(self, hero_index:int, slot_number:int):
            from py4gw.engine.bot_building.Routines import Routines
            yield from Routines.Yield.Keybinds.HeroSkill(hero_index, slot_number)
