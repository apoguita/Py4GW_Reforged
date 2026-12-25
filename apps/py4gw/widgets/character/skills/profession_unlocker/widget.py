
import PyImGui

from py4gw.engine.basics.Color import Color
from py4gw.engine.basics.Color import ColorPalette
from py4gw.engine.basics.ui.imgui.wrapper import ImGui
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Inventory import Inventory
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.systems.global_cache import GLOBAL_CACHE


class BasicWindow:
    def __init__(self, window_name="Basic Window", window_size=(350.0, 400.0)):
        self.name = window_name
        self.size = window_size
    def Show(self):
        pass

class ProUnlockWindow(BasicWindow):
    PROFESSION_PRESETS = [
        ("Mesmer", "0x584"),
        ("Necromancer", "0x484"),
        ("Elementalist", "0x684"),
        ("Monk", "0x384"),
        ("Warrior", "0x184"),
        ("Ranger", "0x284"),
        ("Ritualist", "0x884"),
        ("Paragon", "0x984"),
        ("Assassin", "0x784"),
        ("Dervish", "0xA84"),
    ]

    PROFESSION_ICON_MAP = {
        "Warrior": "apps/py4gw/engine/basics/assets/textures/Profession_Icons/[1] - Warrior.png",
        "Ranger": "apps/py4gw/engine/basics/assets/textures/Profession_Icons/[2] - Ranger.png",
        "Monk": "apps/py4gw/engine/basics/assets/textures/Profession_Icons/[3] - Monk.png",
        "Necromancer": "apps/py4gw/engine/basics/assets/textures/Profession_Icons/[4] - Necromancer.png",
        "Mesmer": "apps/py4gw/engine/basics/assets/textures/Profession_Icons/[5] - Mesmer.png",
        "Elementalist": "apps/py4gw/engine/basics/assets/textures/Profession_Icons/[6] - Elementalist.png",
        "Assassin": "apps/py4gw/engine/basics/assets/textures/Profession_Icons/[7] - Assassin.png",
        "Ritualist": "apps/py4gw/engine/basics/assets/textures/Profession_Icons/[8] - Ritualist.png",
        "Paragon": "apps/py4gw/engine/basics/assets/textures/Profession_Icons/[9] - Paragon.png",
        "Dervish": "apps/py4gw/engine/basics/assets/textures/Profession_Icons/[10] - Dervish.png",
    }

    def __init__(self):
        super().__init__(window_name="Profession Unlocker", window_size=(400.0, 420.0))
        self.dialog_ids = []
        self.selected_idx = -1
        self.bot_running = False
        self.bot_initialized = False
        self.input_dialog_id = ""
        self.last_action_time = 0
        self.pause_requested = False
        self.save_load_path = ""
        self.cached_character_name = None
        self.requested_name = False
        self.last_agent_id = None
        self.selected_profession_idx = 0

    def get_player_name(self):
        try:
            agent_id = Player.GetAgentID()
            if agent_id != self.last_agent_id:
                self.cached_character_name = None
                self.requested_name = False
                self.last_agent_id = agent_id
            if not self.requested_name:
                Agent.RequestName(agent_id)
                self.requested_name = True
            if Agent.IsNameReady(agent_id):
                self.cached_character_name = Agent.GetNameByID(agent_id)
            return self.cached_character_name if self.cached_character_name else "(loading...)"
        except Exception:
            return "(unknown)"

    def ensure_minimum_gold(self, minimum=4500):
        try:
            gold_inv = GLOBAL_CACHE.Inventory.GetGoldOnCharacter()
            gold_storage = GLOBAL_CACHE.Inventory.GetGoldInStorage()
            if gold_inv >= minimum:
                return True
            needed = minimum - gold_inv
            if gold_inv + gold_storage < minimum:
                pass
            Inventory.WithdrawGold(needed)  # or try GLOBAL_CACHE.Inventory.WithdrawGold(needed)
            return True
        except Exception as e:
            pass
            return False

    def send_dialog(self, dialog_id):
        # Ensure at least 4500 gold before profession change, but do not abort if not enough
        self.ensure_minimum_gold(4500)
        try:
            if isinstance(dialog_id, str):
                if dialog_id.startswith('0x') or dialog_id.startswith('0X'):
                    value = int(dialog_id, 16)
                else:
                    value = int(dialog_id)
            else:
                value = int(dialog_id)
            Player.SendDialog(value)
            pass
        except Exception as e:
            pass

    def ShowProfessionPresets(self):
        PyImGui.text("Select Profession:")
        profession_names = [name for name, _ in self.PROFESSION_PRESETS]
        self.selected_profession_idx = PyImGui.combo("Profession", self.selected_profession_idx, profession_names)
        if PyImGui.button("Change Profession"):
            _, dialog_id = self.PROFESSION_PRESETS[self.selected_profession_idx]
            self.send_dialog(dialog_id)
        PyImGui.separator()

    def ShowTeleportButton(self):
        if PyImGui.button("Teleport to GToB"):
            try:
                Map.Travel(248)  # Corrected map ID for Great Temple Of Balthazar
                pass
            except Exception as e:
                pass
        PyImGui.separator()

    def ShowMainControls(self):
        profession_name = self.PROFESSION_PRESETS[self.selected_profession_idx][0]
        icon_path = self.PROFESSION_ICON_MAP.get(profession_name)
        window_width = PyImGui.get_window_width()
        window_height = PyImGui.get_window_height()
        # Make the icon even larger, up to 100% of the window size, max 750px
        icon_size = max(64, min(int(min(window_width, window_height) * 1.0), 750))
        if icon_path:
            content_pos = PyImGui.get_cursor_screen_pos()
            x = content_pos[0] + (window_width - icon_size) // 2
            y = content_pos[1] + (window_height - icon_size) // 2
            ImGui.DrawTextureInDrawList((x, y), (icon_size, icon_size), icon_path)
        char_name = self.get_player_name()
        PyImGui.text(f"Current Character: {char_name}")
        PyImGui.separator()
        self.ShowTeleportButton()
        self.ShowProfessionPresets()
        # Start/Pause section removed

    def get_profession_color(self, profession):
        color = ColorPalette.GetColor("Gray")
        if profession == "Warrior":
            color = ColorPalette.GetColor("GW_Warrior")
        elif profession == "Ranger":
            color = ColorPalette.GetColor("GW_Ranger")
        elif profession == "Monk":
            color = ColorPalette.GetColor("GW_Monk")
        elif profession == "Necromancer":
            color = ColorPalette.GetColor("GW_Necromancer")
        elif profession == "Mesmer":
            color = ColorPalette.GetColor("GW_Mesmer")
        elif profession == "Elementalist":
            color = ColorPalette.GetColor("GW_Elementalist")
        elif profession == "Assassin":
            color = ColorPalette.GetColor("GW_Assassin")
        elif profession == "Ritualist":
            color = ColorPalette.GetColor("GW_Ritualist")
        elif profession == "Paragon":
            color = ColorPalette.GetColor("GW_Paragon")
        elif profession == "Dervish":
            color = ColorPalette.GetColor("GW_Dervish")
        faded_color = Color(color.r, color.g, color.b, 75)  # More subtle alpha
        return color, faded_color

    def Show(self):
        # Make the window resizable (remove AlwaysAutoResize)
        flags = int(PyImGui.WindowFlags.NoScrollbar | PyImGui.WindowFlags.NoTitleBar | PyImGui.WindowFlags.NoCollapse)
        profession_name = self.PROFESSION_PRESETS[self.selected_profession_idx][0]
        _, faded_color = self.get_profession_color(profession_name)
        PyImGui.push_style_color(PyImGui.ImGuiCol.WindowBg, faded_color.to_tuple_normalized())
        if PyImGui.begin(self.name, False, flags):
            self.ShowMainControls()
            PyImGui.end()
        PyImGui.pop_style_color(1)


# Main entry for Py4GW
window = ProUnlockWindow()
def main():
    window.Show() 
