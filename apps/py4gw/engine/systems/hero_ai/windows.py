from enum import Enum

import PyImGui

from py4gw.engine.basics.Color import Color
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.basics.ui.imgui.IconsFontAwesome5 import IconsFontAwesome5
from py4gw.engine.basics.ui.imgui.WindowModule import WindowModule
from py4gw.engine.basics.ui.imgui.wrapper import ImGui
from py4gw.engine.basics.ui.Overlay import Overlay
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game.UIManager import UIManager
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.accounts.shared_memory.AccountStruct import AccountStruct
from py4gw.engine.systems.accounts.shared_memory.SharedMessageStruct import SharedMessageStruct
from py4gw.engine.systems.game_checks.Agents import Agents
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.widget_loader.widget_manager import get_widget_handler

from .cache_data import CacheData
from .call_target import CallTarget
from .settings import Settings
from .ui import draw_base_consumables_window
from .ui import draw_combined_hero_panel
from .ui import draw_command_panel
from .ui import draw_consumables_window
from .ui import draw_dialog_overlay
from .ui import draw_hero_panel
from .ui import draw_party_overlay
from .ui import draw_party_search_overlay

#region FloatingWindows

class HeroAI_FloatingWindows():
    # TabType
    class TabType(Enum):
        party = 1
        control_panel = 2
        candidates = 3
        flagging = 4
        config = 5
        debug = 6
        messaging = 7
        
    selected_tab: TabType = TabType.party
    settings : Settings = Settings()
    SETTINGS_THROTTLE = ThrottledTimer(50)
    ACCOUNT_THROTTLE = ThrottledTimer(500)
    hero_windows : dict[str, WindowModule] = {}
    messages : list[tuple[int, SharedMessageStruct]] = []
    widget_handler = get_widget_handler()
    init_success:bool  = False
    module_info = None
    
    configure_window : WindowModule = WindowModule(
        module_name="HeroAI Configuration",
        window_name="HeroAI Configuration",
        window_size=(400, 300),
        window_pos=(200, 200),
        can_close=True,
    )
    command_panel_window : WindowModule = WindowModule(
        module_name="HeroAI Command Panel",
        window_name="heroai_command_panel",
        window_size=(200, 100),
        window_pos=(200, 200),
        can_close=False,
        window_flags=PyImGui.WindowFlags(PyImGui.WindowFlags.NoTitleBar | PyImGui.WindowFlags.AlwaysAutoResize),
    )
    
    @staticmethod
    def draw_Targeting_floating_buttons(cached_data: CacheData):
        if not HeroAI_FloatingWindows.settings.ShowFloatingTargets:
            return
        
        if not Map.IsExplorable():
            return
        player_pos = Player.GetXY()
        enemy_array = Agents.GetFilteredEnemyArray(player_pos[0], player_pos[1], Range.SafeCompass.value)

        if len(enemy_array) == 0:
            return

        Overlay().BeginDraw()
        for agent_id in enemy_array:
            x, y, z = Agent.GetXYZ(agent_id)
            screen_x, screen_y = Overlay.WorldToScreen(x, y, z + 25)
            # --- Configuration for "O" (The Outer Ring) ---
            o_x, o_y = screen_x - 12, screen_y - 12
            o_w, o_h = 35, 35

            # --- Configuration for "+" (The Inner Cross) ---
            # Adjust these until the + is perfectly centered inside the O
            plus_x, plus_y = o_x-2, o_y -10
            plus_w, plus_h = 40, 40

            clicked = False

            # 1. Draw the "O" layer
            if ImGui.floating_button(f"O", name=f"O_{agent_id}", 
                                    x=o_x, y=o_y, 
                                    width=o_w, height=o_h, 
                                    font_size=30):
                clicked = True

            # 2. Draw the "+" layer with its own dimensions
            if ImGui.floating_button(f"+", name=f"plus_{agent_id}", 
                                    x=plus_x, y=plus_y, 
                                    width=plus_w, height=plus_h, 
                                    font_size=45):
                clicked = True

            # 3. Shared Logic
            if clicked:
                CallTarget(agent_id, interact=True)
        Overlay().EndDraw()

    @staticmethod
    def DistanceToDestination(cached_data: CacheData):
        account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(cached_data.account_email)
        options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(cached_data.account_email)
        
        if not account:
            return 0.0
        
        if not options:
            return 0.0
                
        if options.IsFlagged:
            if account.AgentPartyData.PartyPosition == 0:
                destination = (options.AllFlag.x, options.AllFlag.y)
            else:
                destination = (options.FlagPos.x, options.FlagPos.y)
        else:
            destination = Agent.GetXY(GLOBAL_CACHE.Party.GetPartyLeaderID())
        return Utils.Distance(destination, Agent.GetXY(Player.GetAgentID()))

    @staticmethod
    def _handle_settings():
        if HeroAI_FloatingWindows.SETTINGS_THROTTLE.IsExpired():
            HeroAI_FloatingWindows.SETTINGS_THROTTLE.Reset()
                            
            if not HeroAI_FloatingWindows.settings.ensure_initialized(): 
                HeroAI_FloatingWindows.SETTINGS_THROTTLE.SetThrottleTime(50)                              
                HeroAI_FloatingWindows.hero_windows.clear()
                info = HeroAI_FloatingWindows.settings.get_hero_panel_info(HeroAI_FloatingWindows.command_panel_window.window_name)
                HeroAI_FloatingWindows.command_panel_window.window_pos = (info.x, info.y)
                HeroAI_FloatingWindows.command_panel_window.first_run = True             
                return
            
            elif HeroAI_FloatingWindows.SETTINGS_THROTTLE.throttle_time != 1000:
                HeroAI_FloatingWindows.SETTINGS_THROTTLE.SetThrottleTime(1000)
            
            HeroAI_FloatingWindows.settings.write_settings()
            
    @staticmethod
    def combined_hero_panel(own_data : AccountStruct, cached_data: CacheData):
        combined_identifier = "combined_hero_panel"
        accounts = cached_data.party.accounts.values()
        
        if not HeroAI_FloatingWindows.settings.ShowPanelOnlyOnLeaderAccount or own_data.AgentPartyData.IsPartyLeader:
            if HeroAI_FloatingWindows.settings.ShowHeroPanels:
                messages = GLOBAL_CACHE.ShMem.GetAllMessages()
            
                if HeroAI_FloatingWindows.settings.CombinePanels:
                                
                    if not combined_identifier in HeroAI_FloatingWindows.hero_windows:
                        info = HeroAI_FloatingWindows.settings.get_hero_panel_info(combined_identifier)
                        HeroAI_FloatingWindows.hero_windows[combined_identifier] = WindowModule(
                            module_name=f"HeroAI - {combined_identifier}",
                            window_name=f"Heroes##HeroAI - {combined_identifier}",
                            window_pos=(info.x, info.y),
                            collapse=info.collapsed,
                            can_close=True,
                        )
                        
                    open = HeroAI_FloatingWindows.hero_windows[combined_identifier].begin(True, PyImGui.WindowFlags.AlwaysAutoResize)
                
                for account in accounts:
                    if not account.AccountEmail or not account.IsAccount:
                        continue
                
                    if account.AccountEmail == Player.GetAccountEmail() and not HeroAI_FloatingWindows.settings.ShowLeaderPanel:
                        continue
                    
                    if not HeroAI_FloatingWindows.settings.CombinePanels:
                        email = account.AccountEmail
                        
                        if not email in HeroAI_FloatingWindows.hero_windows:
                            ConsoleLog("HeroAI", f"Creating Hero Panel for account: {email}")
                            
                            info = HeroAI_FloatingWindows.settings.get_hero_panel_info(email)
                            HeroAI_FloatingWindows.hero_windows[email] = WindowModule(
                                module_name=f"HeroAI - {email}",
                                window_name=f"##HeroAI - {email}",
                                window_pos=(info.x, info.y),
                                collapse=info.collapsed, 
                                can_close=True,
                            )
                            
                        draw_hero_panel(HeroAI_FloatingWindows.hero_windows[email], account, cached_data, messages)
                    else:                    
                        draw_combined_hero_panel(account, cached_data, messages)
                        
                if HeroAI_FloatingWindows.settings.CombinePanels:
                    HeroAI_FloatingWindows.hero_windows[combined_identifier].end()
                    
                    if HeroAI_FloatingWindows.hero_windows[combined_identifier].changed:
                        info = HeroAI_FloatingWindows.settings.get_hero_panel_info(combined_identifier)                        
                        info.x = round(HeroAI_FloatingWindows.hero_windows[combined_identifier].window_pos[0])
                        info.y = round(HeroAI_FloatingWindows.hero_windows[combined_identifier].window_pos[1])
                        info.collapsed = HeroAI_FloatingWindows.hero_windows[combined_identifier].collapse
                        info.open = HeroAI_FloatingWindows.hero_windows[combined_identifier].open
                        HeroAI_FloatingWindows.settings.save_settings()
        
    @staticmethod
    def show_ui(cached_data: CacheData):
        from py4gw.engine.game.Party import Party
        show_ui = not UIManager.IsWorldMapShowing() and not Map.IsMapLoading() and not Map.IsInCinematic() and not Map.Pregame.InCharacterSelectScreen() and Party.IsPartyLoaded()
        if show_ui:  
            own_data = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(cached_data.account_email)
            if not own_data:
                return
            
            HeroAI_FloatingWindows.combined_hero_panel(own_data, cached_data)

            if HeroAI_FloatingWindows.settings.ShowPartyOverlay:
                draw_party_overlay(cached_data, HeroAI_FloatingWindows.hero_windows)
                
            if HeroAI_FloatingWindows.settings.ShowPartySearchOverlay:
                draw_party_search_overlay(cached_data)
            
            if (HeroAI_FloatingWindows.settings.ShowCommandPanel and (own_data.AgentPartyData.IsPartyLeader or not HeroAI_FloatingWindows.settings.ShowCommandPanelOnlyOnLeaderAccount) 
                ):
                draw_command_panel(HeroAI_FloatingWindows.command_panel_window, cached_data)
            
            # Command Hotbars are deprecated — their commands now live on the Launch Bar (see
            # apps/py4gw/engine/systems/hero_ai/command_api.py). The saved hotbar data is kept only so the "Import to Launch
            # Bar" button in the Hotbars settings tab can migrate it; it is no longer rendered.
            # The consumables windows used to be hosted by the hotbar renderer; keep drawing them here
            # so "Open Consumables" (launch bar / command catalog) and the base-UI candy-cane toggle work.

            draw_consumables_window(cached_data)
            draw_base_consumables_window(cached_data)

            draw_dialog_overlay(cached_data, HeroAI_FloatingWindows.messages)
    
    @staticmethod
    def update():
        HeroAI_FloatingWindows._handle_settings()
        if not HeroAI_FloatingWindows.settings._initialized:
            return
        else:
            if not HeroAI_FloatingWindows.init_success:
                HeroAI_FloatingWindows.init_success = True
                PySystem.Console.Log("HeroAI", "HeroAI initialized successfully.", PySystem.Console.MessageType.Info)
        
            
                   
#region Windows
class HeroAI_Windows():
    skill_slot = 0
    HeroFlags: list[bool] = [False, False, False, False, False, False, False, False, False]
    AllFlag = False
    ClearFlags = False
    one_time_set_flag = False
    slot_to_write = 0
    draw_fake_flag = True
    capture_hero_index = -1
    capture_hero_flag = False
    capture_flag_all = False
    outline_color:Color = Color(255, 255, 255, 255)
    color_tick = 0
    _last_pcon_post_ms = 0
    
    class ButtonColor:
        def __init__(self, button_color:Color, hovered_color:Color, active_color:Color, texture_path=""):
            self.button_color = button_color
            self.hovered_color = hovered_color
            self.active_color = active_color
            self.texture_path = texture_path
        

    ButtonColors = {
        "Resign": ButtonColor(button_color=Color(90,0,10,255), hovered_color=Color(160,0,15,255), active_color=Color(210,0,20,255)),  
        "PixelStack": ButtonColor(button_color=Color(90,0,10,255), hovered_color=Color(160,0,15,255), active_color=Color(190,0,20,255)),
        "Flag": ButtonColor(button_color=Color(90,0,10,255), hovered_color=Color(160,0,15,255), active_color=Color(190,0,20,255)),
        "ClearFlags": ButtonColor(button_color=Color(90,0,10,255), hovered_color=Color(160,0,15,255), active_color=Color(190,0,20,255)),
        "Celerity": ButtonColor(button_color = Color(129, 33, 188, 255), hovered_color = Color(165, 100, 200, 255), active_color = Color(135, 225, 230, 255),texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Essence_of_Celerity.png"),
        "GrailOfMight": ButtonColor(button_color=Color(70,0,10,255), hovered_color=Color(160,0,15,255), active_color=Color(252,225,115,255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Grail_of_Might.png"),
        "ArmorOfSalvation": ButtonColor(button_color = Color(96, 60, 15, 255),hovered_color = Color(187, 149, 38, 255),active_color = Color(225, 150, 0, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Armor_of_Salvation.png"),
        "CandyCane": ButtonColor(button_color = Color(63, 91, 54, 255),hovered_color = Color(149, 72, 34, 255),active_color = Color(96, 172, 28, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Rainbow_Candy_Cane.png"),
        "BirthdayCupcake": ButtonColor(button_color = Color(138, 54, 80, 255),hovered_color = Color(255, 186, 198, 255),active_color = Color(205, 94, 215, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Birthday_Cupcake.png"),
        "GoldenEgg": ButtonColor(button_color = Color(245, 227, 143, 255),hovered_color = Color(253, 248, 234, 255),active_color = Color(129, 82, 35, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Golden_Egg.png"),
        "CandyCorn": ButtonColor(button_color = Color(239, 174, 33, 255),hovered_color = Color(206, 178, 148, 255),active_color = Color(239, 77, 16, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Candy_Corn.png"),
        "CandyApple": ButtonColor(button_color = Color(75, 26, 28, 255),hovered_color = Color(202, 60, 88, 255),active_color = Color(179, 0, 39, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Candy_Apple.png"),
        "PumpkinPie": ButtonColor(button_color = Color(224, 176, 126, 255),hovered_color = Color(226, 209, 210, 255),active_color = Color(129, 87, 54, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Slice_of_Pumpkin_Pie.png"),
        "DrakeKabob": ButtonColor(button_color = Color(28, 28, 28, 255),hovered_color = Color(190, 187, 184, 255),active_color = Color(94, 26, 13, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Drake_Kabob.png"),
        "SkalefinSoup": ButtonColor(button_color = Color(68, 85, 142, 255),hovered_color = Color(255, 255, 107, 255),active_color = Color(106, 139, 51, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Bowl_of_Skalefin_Soup.png"),
        "PahnaiSalad": ButtonColor(button_color = Color(113, 43, 25, 255),hovered_color = Color(185, 157, 90, 255),active_color = Color(137, 175, 10, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Pahnai_Salad.png"),
        "WarSupplies": ButtonColor(button_color = Color(51, 26, 13, 255),hovered_color = Color(113, 43, 25, 255),active_color = Color(202, 115, 77, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\War_Supplies.png"),
        "Alcohol": ButtonColor(button_color = Color(58, 41, 50, 255),hovered_color = Color(169, 145, 111, 255),active_color = Color(173, 173, 156, 255), texture_path="apps\\py4gw\\engine\\basics\\assets\\textures\\Consumables\\Trimmed\\Dwarven_Ale.png"),
        "Blank": ButtonColor(button_color= Color(0, 0, 0, 0), hovered_color=Color(0, 0, 0, 0), active_color=Color(0, 0, 0, 0)),
    }

    show_confirm_dialog = False
    dialog_options = []
    target_id = 0

    @staticmethod   
    def DrawOptions(cached_data:CacheData):
        cached_data.ui_state_data.show_classic_controls = PyImGui.checkbox("Show Classic Controls", cached_data.ui_state_data.show_classic_controls)
        try:
            from .ui_base import HeroAI_BaseUI
            if PyImGui.button("Open Follow Options"):
                HeroAI_BaseUI.show_follow_formations_quick_window = True
            ImGui.show_tooltip("Open the base UI Follow Formations options window.")
        except Exception:
            pass

    @staticmethod
    def DrawMessagingOptions(cached_data:CacheData):
        def _post_pcon_message(params):
            self_account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(cached_data.account_email)
            if not self_account:
                return

            now_ms = int(Utils.GetBaseTimestamp())
            if now_ms - HeroAI_Windows._last_pcon_post_ms < 100:
                return
             
            sender_email = cached_data.account_email
            for account in cached_data.party:
                ConsoleLog("Messaging", f"Sending Pcon Message to  {account.AccountEmail}")
                 
                GLOBAL_CACHE.ShMem.SendMessage(sender_email, account.AccountEmail, SharedCommandType.PCon, params)
            HeroAI_Windows._last_pcon_post_ms = now_ms

        if ImGui.colored_button(f"{IconsFontAwesome5.ICON_TIMES}##commands_resign", HeroAI_Windows.ButtonColors["Resign"].button_color, HeroAI_Windows.ButtonColors["Resign"].hovered_color, HeroAI_Windows.ButtonColors["Resign"].active_color):
        #if PyImGui.button(f"{IconsFontAwesome5.ICON_TIMES}##commands_resign"):
            accounts = cached_data.party.accounts.values()
            
            sender_email = cached_data.account_email
            for account in accounts:
                ConsoleLog("Messaging", "Resigning account: " + account.AccountEmail)
                GLOBAL_CACHE.ShMem.SendMessage(sender_email, account.AccountEmail, SharedCommandType.Resign, (0,0,0,0))
        ImGui.show_tooltip("Resign Party")
        
        PyImGui.same_line(0,-1)
        PyImGui.text("|")
        PyImGui.same_line(0,-1)

        if PyImGui.button(f"{IconsFontAwesome5.ICON_COMPRESS_ARROWS_ALT}##commands_pixelstack"):
            self_account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(cached_data.account_email)
            if not self_account:
                return
            
            sender_email = cached_data.account_email
            for account in cached_data.party.accounts.values():
                if self_account.AccountEmail == account.AccountEmail:
                    continue
                ConsoleLog("Messaging", "Pixelstacking account: " + account.AccountEmail)
                GLOBAL_CACHE.ShMem.SendMessage(sender_email, account.AccountEmail, SharedCommandType.PixelStack, (self_account.AgentData.Pos.x,self_account.AgentData.Pos.y,0,0))
        ImGui.show_tooltip("Pixel Stack (Carto Helper)")
        
        PyImGui.same_line(0,-1)

        if PyImGui.button(f"{IconsFontAwesome5.ICON_HAND_POINT_RIGHT}##commands_InteractTarget"):
            target = Player.GetTargetID()
            if target == 0:
                ConsoleLog("Messaging", "No target to interact with.")
                return
            self_account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(cached_data.account_email)
            if not self_account:
                return
            
            sender_email = cached_data.account_email
            for account in cached_data.party.accounts.values():
                if self_account.AccountEmail == account.AccountEmail:
                    continue
                ConsoleLog("Messaging", f"Ordering {account.AccountEmail} to interact with target: {target}")
                GLOBAL_CACHE.ShMem.SendMessage(sender_email, account.AccountEmail, SharedCommandType.InteractWithTarget, (target,0,0,0))
        ImGui.show_tooltip("Interact with Target")
        PyImGui.same_line(0,-1)

        if PyImGui.button(f"{IconsFontAwesome5.ICON_COMMENT_DOTS}##commands_takedialog"):
            target = Player.GetTargetID()
            if target == 0:
                ConsoleLog("Messaging", "No target to interact with.")
                return
            if not UIManager.IsNPCDialogVisible():
                ConsoleLog("Messaging", "No dialog is open.")
                return
            
            self_account = GLOBAL_CACHE.ShMem.GetAccountDataFromEmail(cached_data.account_email)
            if not self_account:
                return
            accounts = cached_data.party.accounts.values()
            sender_email = cached_data.account_email
            for account in accounts:
                if self_account.AccountEmail == account.AccountEmail:
                    continue
                ConsoleLog("Messaging", f"Ordering {account.AccountEmail} to interact with target: {target}")
                GLOBAL_CACHE.ShMem.SendMessage(sender_email, account.AccountEmail, SharedCommandType.TakeDialogWithTarget, (target,0,0,0))
        ImGui.show_tooltip("Get Dialog")
        PyImGui.separator()
        if PyImGui.collapsing_header("PCons"):
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["Celerity"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["Celerity"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["Celerity"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##Esence_unique_name", HeroAI_Windows.ButtonColors["Celerity"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Essence_Of_Celerity.value, GLOBAL_CACHE.Skill.GetID("Essence_of_Celerity_item_effect"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Esence of Celerity")
            
            PyImGui.same_line(0,-1)
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["GrailOfMight"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["GrailOfMight"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["GrailOfMight"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##Grail_unique_name", HeroAI_Windows.ButtonColors["GrailOfMight"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Grail_Of_Might.value, GLOBAL_CACHE.Skill.GetID("Grail_of_Might_item_effect"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Grail of Might")

            PyImGui.same_line(0,-1)
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["ArmorOfSalvation"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["ArmorOfSalvation"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["ArmorOfSalvation"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##Armor_unique_name", HeroAI_Windows.ButtonColors["ArmorOfSalvation"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Armor_Of_Salvation.value, GLOBAL_CACHE.Skill.GetID("Armor_of_Salvation_item_effect"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Armor of Salvation")
            
            PyImGui.same_line(0,-1)
            PyImGui.text("|")
            PyImGui.same_line(0,-1)
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["CandyCane"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["CandyCane"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["CandyCane"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##CandyCane_unique_name", HeroAI_Windows.ButtonColors["CandyCane"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Rainbow_Candy_Cane.value, 0, ModelID.Honeycomb.value, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Rainbow Candy Cane / Honeycomb")
            PyImGui.separator()
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["BirthdayCupcake"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["BirthdayCupcake"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["BirthdayCupcake"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##BirthdayCupcake_unique_name", HeroAI_Windows.ButtonColors["BirthdayCupcake"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Birthday_Cupcake.value, GLOBAL_CACHE.Skill.GetID("Birthday_Cupcake_skill"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Birthday Cupcake")
            
            PyImGui.same_line(0,-1)
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["GoldenEgg"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["GoldenEgg"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["GoldenEgg"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##GoldenEgg_unique_name", HeroAI_Windows.ButtonColors["GoldenEgg"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Golden_Egg.value, GLOBAL_CACHE.Skill.GetID("Golden_Egg_skill"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Golden Egg")
            
            PyImGui.same_line(0,-1)
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["CandyCorn"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["CandyCorn"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["CandyCorn"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##CandyCorn_unique_name", HeroAI_Windows.ButtonColors["CandyCorn"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Candy_Corn.value, GLOBAL_CACHE.Skill.GetID("Candy_Corn_skill"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Candy Corn")
            
            PyImGui.same_line(0,-1)
            PyImGui.text("|")
            PyImGui.same_line(0,-1)
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["Alcohol"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["Alcohol"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["Alcohol"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##Alcohol_unique_name", HeroAI_Windows.ButtonColors["Alcohol"].texture_path, 32, 32):
                pass
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Alcohol (WIP)")

            PyImGui.separator()
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["CandyApple"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["CandyApple"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["CandyApple"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##CandyApple_unique_name", HeroAI_Windows.ButtonColors["CandyApple"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Candy_Apple.value, GLOBAL_CACHE.Skill.GetID("Candy_Apple_skill"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Candy Apple")
            
            PyImGui.same_line(0,-1)
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["PumpkinPie"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["PumpkinPie"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["PumpkinPie"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##PumpkinPie_unique_name", HeroAI_Windows.ButtonColors["PumpkinPie"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Slice_Of_Pumpkin_Pie.value, GLOBAL_CACHE.Skill.GetID("Pie_Induced_Ecstasy"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Slice of Pumpkin Pie")
            
            PyImGui.same_line(0,-1)
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["DrakeKabob"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["DrakeKabob"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["DrakeKabob"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##DrakeKabob_unique_name", HeroAI_Windows.ButtonColors["DrakeKabob"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Drake_Kabob.value, GLOBAL_CACHE.Skill.GetID("Drake_Skin"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Drake Kabob")

            PyImGui.separator()
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["SkalefinSoup"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["SkalefinSoup"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["SkalefinSoup"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##SkalefinSoup_unique_name", HeroAI_Windows.ButtonColors["SkalefinSoup"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Bowl_Of_Skalefin_Soup.value, GLOBAL_CACHE.Skill.GetID("Skale_Vigor"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Skalefin Soup")
            
            PyImGui.same_line(0,-1)
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["PahnaiSalad"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["PahnaiSalad"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["PahnaiSalad"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##PahnaiSalad_unique_name", HeroAI_Windows.ButtonColors["PahnaiSalad"].texture_path, 32, 32):
                _post_pcon_message((ModelID.Pahnai_Salad.value, GLOBAL_CACHE.Skill.GetID("Pahnai_Salad_item_effect"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("Pahnai Salad")
            
            PyImGui.same_line(0,-1)
            
            PyImGui.push_style_color(PyImGui.ImGuiCol.Button, HeroAI_Windows.ButtonColors["WarSupplies"].button_color.to_tuple_normalized())  # On color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, HeroAI_Windows.ButtonColors["WarSupplies"].hovered_color.to_tuple_normalized())  # Hover color
            PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonActive, HeroAI_Windows.ButtonColors["WarSupplies"].active_color.to_tuple_normalized())
            if ImGui.ImageButton("##WarSupplies_unique_name", HeroAI_Windows.ButtonColors["WarSupplies"].texture_path, 32, 32):
                _post_pcon_message((ModelID.War_Supplies.value, GLOBAL_CACHE.Skill.GetID("Well_Supplied"), 0, 0))
            PyImGui.pop_style_color(3)
            ImGui.show_tooltip("War Supplies")
            
