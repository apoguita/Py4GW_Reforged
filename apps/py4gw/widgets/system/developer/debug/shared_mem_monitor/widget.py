from collections.abc import Callable
from datetime import datetime
from datetime import timedelta
from typing import List
from typing import Tuple

import PyImGui
import PySystem

from py4gw.engine.basics.Color import Color
from py4gw.engine.basics.Color import ColorPalette
from py4gw.engine.basics.ui.imgui.wrapper import ImGui
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Map import Map
from py4gw.engine.game_data.game_data_enums import ProfessionShort
from py4gw.engine.game_data.region_enums import Campaign
from py4gw.engine.systems.accounts.shared_memory.AccountStruct import AccountStruct
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.character.titles._shared.title_data import TitleData
from py4gw.widgets.system.developer._shared.experience_data import ExperienceData
from py4gw.widgets.system.developer._shared.faction_data import FactionData
from py4gw.widgets.system.developer._shared.faction_data import FactionNode

MODULE_NAME = "Shared Memory Monitor"
  
SMM = GLOBAL_CACHE.ShMem    
BASE_PATH = PySystem.Console.get_projects_path()
GAME_UI_TEXTURE_BASE_PATH = BASE_PATH + "\\apps\\py4gw\\engine\\basics\\assets\\textures\\Game UI\\"

active_players :list[AccountStruct] = []

def begin_striped_table(label: str, columns: int = 2, width: float = 0.0):
    PyImGui.push_style_color(PyImGui.ImGuiCol.TableRowBg, Color(128, 128, 128, 128).to_tuple_normalized())  # light gray
    PyImGui.push_style_color(PyImGui.ImGuiCol.TableRowBgAlt, Color(64, 64, 64, 128).to_tuple_normalized()) # slightly darker

    flags = (
        PyImGui.TableFlags.Borders |
        PyImGui.TableFlags.RowBg |
        PyImGui.TableFlags.SizingStretchProp
    )

    return PyImGui.begin_table(label, columns, flags, width, 0)
    

def end_striped_table():
    PyImGui.end_table()
    PyImGui.pop_style_color(2)



#region AccountInfo
def draw_account_info(player: AccountStruct):

    current_tick = PySystem.get_tick_count64()
    age_ms = max(0, current_tick - player.LastUpdated) # Time since update in ms
    timestamp = datetime.now() - timedelta(milliseconds=age_ms)
    milliseconds = int(timestamp.microsecond / 1000)

    num_heroes = SMM.GetNumHeroesFromPlayers(player.AgentData.AgentID)
    num_pets = SMM.GetNumPetsFromPlayers(player.AgentData.AgentID)
    player_buffs = [buff.SkillId for buff in player.AgentData.Buffs.Buffs if buff.SkillId != 0]
    num_buffs = len(player_buffs)

    if begin_striped_table("AccountInfoTable", 2):

        def row(label, value):
            PyImGui.table_next_row()
            PyImGui.table_set_column_index(0); PyImGui.text(label)
            PyImGui.table_set_column_index(1); value()

        # --- Basic info rows ---
        row("Account Email",     lambda: PyImGui.text(player.AccountEmail))
        row("Account Name",      lambda: PyImGui.text(player.AccountName))
        row("Character Name",    lambda: PyImGui.text(player.AgentData.CharacterName))
        row("Slot Number",       lambda: PyImGui.text(str(player.SlotNumber)))
        row("Last Updated",      lambda: PyImGui.text(f"{timestamp.strftime('%H:%M:%S')}.{milliseconds:03d}"))

        # -----------------------------------
        # HEROES
        # -----------------------------------
        PyImGui.table_next_row()
        PyImGui.table_set_column_index(0); PyImGui.text("Heroes")
        PyImGui.table_set_column_index(1)
        if PyImGui.tree_node(f"Heroes ({num_heroes})"):
            heroes = SMM.GetHeroesFromPlayers(player.AgentData.AgentID)
            
            for hero in heroes:
                PyImGui.text(f"{hero.AgentData.CharacterName} (HeroID: {hero.AgentData.HeroID}) Slot: {hero.SlotNumber}")
            PyImGui.tree_pop()

        # -----------------------------------
        # PETS
        # -----------------------------------
        PyImGui.table_next_row()
        PyImGui.table_set_column_index(0); PyImGui.text("Pets")
        PyImGui.table_set_column_index(1)
        if PyImGui.tree_node(f"Pets ({num_pets})"):
            pets = SMM.GetPetsFromPlayers(player.AgentData.AgentID)
            for pet in pets:
                PyImGui.text(f"{pet.AgentData.CharacterName} (PlayerID: {pet.AgentData.AgentID}) Slot: {pet.SlotNumber}")
            PyImGui.tree_pop()

        # -----------------------------------
        # BUFFS
        # -----------------------------------
        PyImGui.table_next_row()
        PyImGui.table_set_column_index(0); PyImGui.text("Buffs")
        PyImGui.table_set_column_index(1)
        if PyImGui.tree_node(f"Buffs ({num_buffs})"):
            for buff_id in player_buffs:
                buff_name = GLOBAL_CACHE.Skill.GetName(buff_id)
                PyImGui.text(f"Buff ID: {buff_id} - Name: {buff_name}")
            PyImGui.tree_pop()

        end_striped_table()
        
        PyImGui.spacing()
        PyImGui.spacing()
        
    # --------------------------------------------------------
    # Collapsing Header + TABLE 2: Legacy Data
    # --------------------------------------------------------
    if PyImGui.collapsing_header("Account LegacyData (used on legacy scripts)"):

        if begin_striped_table("LegacyDataTable", 2):

            def lrow(label, value):
                PyImGui.table_next_row()
                PyImGui.table_set_column_index(0); PyImGui.text(label)
                PyImGui.table_set_column_index(1); PyImGui.text(str(value))

            lrow("PlayerID",       player.AgentData.AgentID)
            lrow("OwnerPlayerID",  player.AgentData.OwnerAgentID)
            lrow("MapID",          player.AgentData.Map.MapID)
            lrow("Map Region",     player.AgentData.Map.Region)
            lrow("Map District",   player.AgentData.Map.District)
            lrow("Map Language",   player.AgentData.Map.Language)
            lrow("Is Slot Active", player.IsSlotActive)
            lrow("Is Account",     player.IsAccount)
            lrow("IsHero",         player.IsHero)
            lrow("IsPet",          player.IsPet)
            lrow("IsNPC",          player.IsNPC)
            lrow("HeroID",         player.AgentData.HeroID)
            lrow("PartyID",         player.AgentPartyData.PartyID)

            lrow(
                "Player HP",
                f"{int(player.AgentData.Health.Current * player.AgentData.Health.Max)} / "
                f"{player.AgentData.Health.Max}  Regen: {player.AgentData.Health.Regen:.2f}"
            )

            lrow(
                "Player Energy",
                f"{int(player.AgentData.Energy.Current * player.AgentData.Energy.Max)} / "
                f"{player.AgentData.Energy.Max}  Regen: {player.AgentData.Energy.Regen:.2f}"
            )

            lrow(
                "Player XYZ",
                f"({player.AgentData.Pos.x:.2f}, {player.AgentData.Pos.y:.2f}, {player.AgentData.Pos.z:.2f})"
            )

            lrow("Facing Angle", f"{Utils.RadToDeg(player.AgentData.RotationAngle):.2f}")
            lrow("Target ID",    player.AgentData.TargetID)
            lrow("Login Number", player.AgentData.LoginNumber)
            lrow("Is Ticked",    player.AgentPartyData.IsTicked)

            end_striped_table()

#region HeroAI Info
def draw_heroai_info(player: AccountStruct):
    hero_ai_options = GLOBAL_CACHE.ShMem.GetHeroAIOptionsFromEmail(player.AccountEmail)
    if hero_ai_options is None:
        PyImGui.text("No HeroAI options found for this account.")
        return

    if begin_striped_table("HeroAIOptionsTable", 2):

        def row(label, value):
            PyImGui.table_next_row()
            PyImGui.table_set_column_index(0); PyImGui.text(label)
            PyImGui.table_set_column_index(1); value()

        row("Following", lambda: PyImGui.text(str(hero_ai_options.Following)))
        row("Avoidance", lambda: PyImGui.text(str(hero_ai_options.Avoidance)))
        row("Looting",   lambda: PyImGui.text(str(hero_ai_options.Looting)))
        row("Targeting", lambda: PyImGui.text(str(hero_ai_options.Targeting)))
        row("Combat",    lambda: PyImGui.text(str(hero_ai_options.Combat)))

        # Skills
        PyImGui.table_next_row()
        PyImGui.table_set_column_index(0); PyImGui.text("Skills")
        PyImGui.table_set_column_index(1)
        for idx, enabled in enumerate(hero_ai_options.Skills):
            PyImGui.text(f"Skill Slot {idx + 1}: {'Enabled' if enabled else 'Disabled'}")

        end_striped_table()

#endregion HeroAI Info

#region Rank Info          
def draw_rank_info(player: AccountStruct):
    if PyImGui.collapsing_header("Rank Data", PyImGui.TreeNodeFlags.NoFlag):
        PyImGui.text(f"Rank: {player.RankData.Rank}")
        PyImGui.text(f"Rating: {player.RankData.Rating}")
        PyImGui.text(f"Qualifier Points: {player.RankData.QualifierPoints}")
        PyImGui.text(f"Wins: {player.RankData.Wins}")
        PyImGui.text(f"Losses: {player.RankData.Losses}")
        PyImGui.text(f"Tournament Reward Points: {player.RankData.TournamentRewardPoints}")

#region Factions, titles and experience
class AccountFactions(FactionData):
    """The faction panel with another account's shared numbers."""
    def __init__(self, player: AccountStruct):
        def shared(name: str) -> Callable[[], tuple[int, int, int]]:
            faction = getattr(player.FactionData, name)
            return lambda: (faction.Current, faction.TotalEarned, faction.Max)

        self.nodes = [FactionNode(name, shared(name)) for name in ("Balthazar", "Kurzick", "Luxon", "Imperial")]
        self.update()


class AccountTitles(TitleData):
    """The title panel with another account's shared points."""
    def __init__(self, player: AccountStruct):
        self.points = {title.TitleID: title.CurrentPoints for title in player.TitlesData.Titles}
        self.active_title_id = player.TitlesData.ActiveTitleID


class AccountExperience(ExperienceData):
    """The experience panel with another account's shared numbers."""
    def __init__(self, player: AccountStruct):
        self.level = player.ExperienceData.Level
        self.experience = player.ExperienceData.Experience
        self.progress_pct = player.ExperienceData.ProgressPct
        self.current_skill_points = player.ExperienceData.CurrentSkillPoints
        self.total_earned_skill_points = player.ExperienceData.TotalEarnedSkillPoints


def draw_available_characters(player: AccountStruct):
    PyImGui.text("Available Characters:")

    if PyImGui.begin_table("##char_table", 6, PyImGui.TableFlags.Borders | PyImGui.TableFlags.RowBg):
        # Headers
        table_flags = PyImGui.TableFlags.NoFlag
        PyImGui.table_setup_column("Lvl",table_flags,  init_width_or_weight=60.0)
        PyImGui.table_setup_column("Name",table_flags,  init_width_or_weight=300.0)
        PyImGui.table_setup_column("Map",table_flags,  init_width_or_weight=300.0)
        PyImGui.table_setup_column("Profs",table_flags,  init_width_or_weight=115.0)
        PyImGui.table_setup_column("Campaign",table_flags,  init_width_or_weight=230.0)
        PyImGui.table_setup_column("Type",table_flags,  init_width_or_weight=60.0)
        

        PyImGui.table_headers_row()

        # Rows
        for char in player.AvailableCharacters.Characters:
            if char.Name == "":
                continue  # skip empty slots
            PyImGui.table_next_row()

            # Level
            PyImGui.table_set_column_index(0)
            PyImGui.text(str(char.Level if char.Level <= 20 else 20))
            # Name
            PyImGui.table_set_column_index(1)
            PyImGui.text(char.Name)

            # Map
            PyImGui.table_set_column_index(2)
            PyImGui.text(Map.GetMapName(char.MapID))

            # Professions
            PyImGui.table_set_column_index(3)
            primary = ProfessionShort(char.Professions[0]).name
            secondary = ProfessionShort(char.Professions[1]).name
            PyImGui.text(f"{primary}/{secondary}")

            # Campaign
            PyImGui.table_set_column_index(4)
            PyImGui.text(Campaign(char.CampaignID).name)

            # Type
            PyImGui.table_set_column_index(5)
            PyImGui.text("PvP" if char.IsPvP else "PvE")

        PyImGui.end_table()

#region Player Data
class PlayerData:
    BITS_PER_ENTRY = 32
    show_details_global: dict[str, bool] = {}
    skill_name_cache: dict[int, str] = {}

    def __init__(self, player: AccountStruct):
        self.target_id: int = player.AgentData.TargetID
        self.observing_id: int = player.AgentData.ObservingID
        self.player_uuid: Tuple[int, int, int, int] = player.AgentData.UUID

        # RAW ARRAYS
        self.missions_completed: List[int] = player.MissionData.NormalModeCompleted
        self.missions_bonus: List[int] = player.MissionData.NormalModeBonus
        self.missions_completed_hm: List[int] = player.MissionData.HardModeCompleted
        self.missions_bonus_hm: List[int] = player.MissionData.HardModeBonus
        self.unlocked_character_skills: List[int] = player.UnlockedSkills.Skills

        # UI toggles (checkbox states)
        self.show_details = PlayerData.show_details_global

        # ========================
        # INTERNAL CACHES ADDED
        # ========================
        self._cache_expanded = {
            "missions_completed":      {"raw": None, "expanded": []},
            "missions_bonus":          {"raw": None, "expanded": []},
            "missions_completed_hm":   {"raw": None, "expanded": []},
            "missions_bonus_hm":       {"raw": None, "expanded": []},
            "unlocked_skills":         {"raw": None, "expanded": []},
        }

        # Caches map names forever
        self._map_name_cache: dict[int, str] = {}
        self._skill_name_cache: dict[int, str] = PlayerData.skill_name_cache

    # =====================================================================
    # CACHING HELPERS (NO SIGNATURE CHANGES)
    # =====================================================================

    def _expand_bit_array(self, raw_list: List[int], cache_entry: dict) -> list:
        """
        Turn the bitfield into [(id, bool)] using EXACT same (id, flag) pairs.
        Recomputes only when raw changes.
        """
        if raw_list is cache_entry["raw"]:
            return cache_entry["expanded"]

        if raw_list == cache_entry["raw"]:
            return cache_entry["expanded"]

        # New array → rebuild
        cache_entry["raw"] = list(raw_list)
        out = []
        bits = self.BITS_PER_ENTRY

        for i, mask in enumerate(raw_list):
            base = i * bits
            for bit in range(bits):
                entry_id = base + bit
                flag = bool((mask >> bit) & 1)
                out.append((entry_id, flag))

        cache_entry["expanded"] = out
        return out

    def _get_map_name(self, map_id: int) -> str:
        """Store map names permanently."""
        if map_id not in self._map_name_cache:
            map_name = Map.GetMapName(map_id)
            if not map_name:
                map_name = "Unknown"
            self._map_name_cache[map_id] = map_name
        return self._map_name_cache[map_id]

    def _get_skill_name(self, skill_id: int) -> str:
        if skill_id not in self._skill_name_cache:
            self._skill_name_cache[skill_id] = GLOBAL_CACHE.Skill.GetName(skill_id)
        return self._skill_name_cache[skill_id]

    # =====================================================================
    # DRAW — EXACT SAME STRUCTURE YOU PROVIDED
    # =====================================================================

    def draw_content(self):
        PyImGui.text(f"Target ID: {self.target_id}")
        PyImGui.text(f"Observing ID: {self.observing_id}")
        PyImGui.text("Player UUID:")
        PyImGui.same_line(0, -1)
        for i, part in enumerate(self.player_uuid):
            PyImGui.text(f"{part}")
            if i < 3:
                PyImGui.same_line(0, -1)

        # ------------------------------------------------------------
        # MISSIONS COMPLETED
        # ------------------------------------------------------------
        if PyImGui.collapsing_header("Missions Completed", PyImGui.TreeNodeFlags.NoFlag):

            # EXACT checkbox usage, NO CHANGE
            self.show_details["missions_not_completed"] = PyImGui.checkbox(
                "Show Not Completed Missions",
                self.show_details.get("missions_not_completed", False)
            )

            expanded = self._expand_bit_array(
                self.missions_completed,
                self._cache_expanded["missions_completed"]
            )

            PyImGui.text(f"entries:{len(self.missions_completed)} -{len(self.missions_completed)*32} total missions tracked.")
            show = self.show_details["missions_not_completed"]

            for map_id, completed in expanded:
                if self._get_map_name(map_id) == "undefined":
                    continue  # skip unknown maps
                if show or completed:
                    status = "Completed" if completed else "Not Completed"
                    PyImGui.text_colored(
                        f"MapID {map_id} - {self._get_map_name(map_id)} - {status}",
                        Utils.TrueFalseColor(completed)
                    )

            if PyImGui.button("copy to clipboard"):
                done = [mid for mid, flag in expanded if flag]
                PyImGui.set_clipboard_text(", ".join(map(str, done)))

        # ------------------------------------------------------------
        # MISSIONS BONUS COMPLETED
        # ------------------------------------------------------------
        if PyImGui.collapsing_header("Missions Bonus Completed", PyImGui.TreeNodeFlags.NoFlag):

            self.show_details["missions_bonus_not_completed"] = PyImGui.checkbox(
                "Show Not Completed Bonus",
                self.show_details.get("missions_bonus_not_completed", False)
            )

            expanded = self._expand_bit_array(
                self.missions_bonus,
                self._cache_expanded["missions_bonus"]
            )

            PyImGui.text(f"entries:{len(self.missions_bonus)} -{len(self.missions_bonus)*32} total missions tracked.")
            show = self.show_details["missions_bonus_not_completed"]

            for map_id, completed in expanded:
                if self._get_map_name(map_id) == "undefined":
                    continue  # skip unknown maps
                if show or completed:
                    status = "Completed" if completed else "Not Completed"
                    PyImGui.text_colored(
                        f"MapID {map_id} - {self._get_map_name(map_id)} - {status}",
                        Utils.TrueFalseColor(completed)
                    )

            if PyImGui.button("copy to clipboard##missions_bonus"):
                done = [mid for mid, flag in expanded if flag]
                PyImGui.set_clipboard_text(", ".join(map(str, done)))

        # ------------------------------------------------------------
        # HM COMPLETED
        # ------------------------------------------------------------
        if PyImGui.collapsing_header("Missions Completed HM", PyImGui.TreeNodeFlags.NoFlag):

            self.show_details["missions_hm_not_completed"] = PyImGui.checkbox(
                "Show Not Completed Missions (HM)",
                self.show_details.get("missions_hm_not_completed", False)
            )

            expanded = self._expand_bit_array(
                self.missions_completed_hm,
                self._cache_expanded["missions_completed_hm"]
            )

            PyImGui.text(f"entries:{len(self.missions_completed_hm)} -{len(self.missions_completed_hm)*32} total missions tracked.")
            show = self.show_details["missions_hm_not_completed"]

            for map_id, completed in expanded:
                if self._get_map_name(map_id) == "undefined":
                    continue  # skip unknown maps
                if show or completed:
                    status = "Completed" if completed else "Not Completed"
                    PyImGui.text_colored(
                        f"MapID {map_id} - {self._get_map_name(map_id)} - {status}",
                        Utils.TrueFalseColor(completed)
                    )

            if PyImGui.button("copy to clipboard##missions_completed_hm"):
                done = [mid for mid, flag in expanded if flag]
                PyImGui.set_clipboard_text(", ".join(map(str, done)))

        # ------------------------------------------------------------
        # HM BONUS COMPLETED
        # ------------------------------------------------------------
        if PyImGui.collapsing_header("Missions Bonus Completed HM", PyImGui.TreeNodeFlags.NoFlag):

            self.show_details["missions_bonus_hm_not_completed"] = PyImGui.checkbox(
                "Show Not Completed Bonus (HM)",
                self.show_details.get("missions_bonus_hm_not_completed", False)
            )

            expanded = self._expand_bit_array(
                self.missions_bonus_hm,
                self._cache_expanded["missions_bonus_hm"]
            )

            PyImGui.text(f"entries:{len(self.missions_bonus_hm)} -{len(self.missions_bonus_hm)*32} total missions tracked.")
            show = self.show_details["missions_bonus_hm_not_completed"]

            for map_id, completed in expanded:
                if self._get_map_name(map_id) == "undefined":
                    continue  # skip unknown maps
                if show or completed:
                    status = "Completed" if completed else "Not Completed"
                    PyImGui.text_colored(
                        f"MapID {map_id} - {self._get_map_name(map_id)} - {status}",
                        Utils.TrueFalseColor(completed)
                    )

            if PyImGui.button("copy to clipboard##missions_bonus_hm"):
                done = [mid for mid, flag in expanded if flag]
                PyImGui.set_clipboard_text(", ".join(map(str, done)))

        # ------------------------------------------------------------
        # UNLOCKED SKILLS
        # ------------------------------------------------------------
        if PyImGui.collapsing_header("Unlocked Character Skills", PyImGui.TreeNodeFlags.NoFlag):

            self.show_details["show_locked_skills"] = PyImGui.checkbox(
                "Show Locked Skills",
                self.show_details.get("show_locked_skills", False)
            )

            expanded = self._expand_bit_array(
                self.unlocked_character_skills,
                self._cache_expanded["unlocked_skills"]
            )

            PyImGui.text(f"entries:{len(self.unlocked_character_skills)} -{len(self.unlocked_character_skills)*32} total skills tracked.")
            show = self.show_details["show_locked_skills"]

            for skill_id, unlocked in expanded:
                if show or unlocked:
                    PyImGui.text_colored(
                        f"Skill ID {skill_id} - {self._get_skill_name(skill_id)}",
                        Utils.TrueFalseColor(unlocked)
                    )

            if PyImGui.button("copy to clipboard##unlocked_skills"):
                done = [sid for sid, flag in expanded if flag]
                PyImGui.set_clipboard_text(", ".join(map(str, done)))
                
#region Health Data
class HealthData:
    def __init__(self, player: AccountStruct):
        self.Health = player.AgentData.Health.Current    # 0.0 - 1.0
        self.MaxHealth = player.AgentData.Health.Max
        self.HealthPips = player.AgentData.Health.Pips
        self.player = player

    def draw_content(self):

        if PyImGui.begin_table("ExperienceOuter", 1, PyImGui.TableFlags.SizingStretchProp):
            PyImGui.table_next_row()
            PyImGui.table_next_column()

            # --- Compute current HP ---
            current_hp = int(self.Health * self.MaxHealth)

            # --- Build pips string ---
            if self.HealthPips > 0:
                pips_str = ">" * self.HealthPips
            elif self.HealthPips < 0:
                pips_str = "<" * abs(self.HealthPips)
            else:
                pips_str = ""

            # --- Caption ---
            caption = f"{current_hp} {pips_str}"

            # --- Draw progress bar using normalized health ---
            def _get_health_color():
                #default 
                color = ColorPalette.GetColor("firebrick").to_tuple_normalized()
                if self.player.AgentData.Is_DegenHexed:
                    color = ColorPalette.GetColor("dark_magenta").to_tuple_normalized()
            
                if self.player.AgentData.Is_Poisoned:
                      color = ColorPalette.GetColor("olive").to_tuple_normalized()
                      
                if self.player.AgentData.Is_Bleeding:
                      color = ColorPalette.GetColor("light_coral").to_tuple_normalized()
                    
                return color
            

            bar_start_pos = PyImGui.get_cursor_pos() 
            avail_width = PyImGui.get_content_region_avail()[0] 
            PyImGui.push_style_color( PyImGui.ImGuiCol.PlotHistogram, _get_health_color() ) 
            PyImGui.progress_bar(self.Health, avail_width, 0, caption)
            PyImGui.pop_style_color(1)
            bar_height = 20
            cur_x, cur_y = bar_start_pos
            icon_y = cur_y + (bar_height - 16) * 0.5

            # start drawing 4px inside the bar
            x = cur_x + 4

            # -----------------------------------------
            #  ICON: HEXED  (down arrow)
            # -----------------------------------------
            if self.player.AgentData.Is_Hexed:
                PyImGui.set_cursor_pos((x, icon_y))
                ImGui.DrawTextureExtended(
                    texture_path=GAME_UI_TEXTURE_BASE_PATH + "ui_skill_identifier.png",
                    size=(16, 16),
                    uv0=(0.125, 0.5),
                    uv1=(0.25, 0.75),
                    tint=(255,255,255,255),
                    border_color=(255,255,255,0)
                )
                x += 18   # spacing to next icon

            # -----------------------------------------
            #  ICON: CONDITIONED  (faded down arrow)
            # -----------------------------------------
            if self.player.AgentData.Is_Conditioned:
                PyImGui.set_cursor_pos((x, icon_y))
                ImGui.DrawTextureExtended(
                    texture_path=GAME_UI_TEXTURE_BASE_PATH + "ui_skill_identifier.png",
                    size=(16, 16),
                    uv0=(0.125, 0.5),
                    uv1=(0.25, 0.75),
                    tint=(255,255,255,125),
                    border_color=(255,255,255,0)
                )
                x += 18

            # -----------------------------------------
            #  ICON: ENCHANTED  (up arrow)
            # -----------------------------------------
            if self.player.AgentData.Is_Enchanted:
                PyImGui.set_cursor_pos((x, icon_y))
                ImGui.DrawTextureExtended(
                    texture_path=GAME_UI_TEXTURE_BASE_PATH + "ui_skill_identifier.png",
                    size=(16, 16),
                    uv0=(0.625, 0.0),
                    uv1=(0.75, 0.25),
                    tint=(255,255,255,255),
                    border_color=(255,255,255,0)
                )
                x += 18

            # -----------------------------------------
            #  ICON: WEAPON SPELLED  (weapon spell icon)
            # -----------------------------------------
            if self.player.AgentData.Is_WeaponSpelled:
                PyImGui.set_cursor_pos((x, icon_y - 2))
                ImGui.DrawTextureExtended(
                    texture_path=GAME_UI_TEXTURE_BASE_PATH + "ui_skill_identifier.png",
                    size=(20, 20),
                    uv0=(0.35, 0.5),
                    uv1=(0.5, 0.8),
                    tint=(255,255,255,255),
                    border_color=(255,255,255,0)
                )
                x += 22



            PyImGui.end_table()
 

#region Agent Data
class AgentData:
    def __init__(self, player: AccountStruct):
        agent_data = player.AgentData
        self.UUID: list[int] = list(agent_data.UUID)
        self.AgentID: int = agent_data.AgentID
        self.OwnerID: int = agent_data.OwnerAgentID
        self.TargetID: int = agent_data.TargetID
        self.ObservingID: int = agent_data.ObservingID
        self.PlayerNumber: int = agent_data.PlayerNumber
        self.Profession: list[int] = list(agent_data.Profession)
        self.Level: int = agent_data.Level
        self.Energy: float = agent_data.Energy.Current
        self.MaxEnergy: float = agent_data.Energy.Max
        self.EnergyPips: int = agent_data.Energy.Pips
        self.Health: float = agent_data.Health.Current
        self.MaxHealth: float = agent_data.Health.Max
        self.HealthPips: int = agent_data.Health.Pips
        self.LoginNumber: int = agent_data.LoginNumber
        self.DaggerStatus: int = agent_data.DaggerStatus
        self.WeaponType: int = agent_data.WeaponType
        self.WeaponItemType: int = agent_data.WeaponItemType
        self.OffhandItemType: int = agent_data.OffhandItemType
        self.Overcast: float = agent_data.Overcast
        self.WeaponAttackSpeed: float = agent_data.WeaponAttackSpeed
        self.AttackSpeedModifier: float = agent_data.AttackSpeedModifier
        self.VisualEffectsMask: int = agent_data.VisualEffectsMask
        self.ModelState: int = agent_data.ModelState
        self.AnimationSpeed: float = agent_data.AnimationSpeed
        self.AnimationCode: int = agent_data.AnimationCode
        self.AnimationID: int = agent_data.AnimationID
        self.XYZ: list[float] = agent_data.Pos.to_list()
        self.ZPlane: int = agent_data.ZPlane
        self.RotationAngle: float = agent_data.RotationAngle
        self.VelocityVector: list[float] = agent_data.Velocity.to_list()

#region main
def main():
    global active_players
    if not Routines.Checks.Map.MapValid():
        return
    
    active_players = GLOBAL_CACHE.ShMem.GetAllAccountData()
    
    if PyImGui.begin(f"{MODULE_NAME}"):
        if PyImGui.collapsing_header("Shared Memory Info"):
            PyImGui.text(f"Py4GW SMM - {SMM.shm_name}")       
            PyImGui.text(f"SMM Size: {Utils.format_bytes(SMM.size)}")
            PyImGui.text(f"Max Number of Players: {SMM.max_num_players}")
            PyImGui.text(f"Number of Active Players: {SMM.GetNumActivePlayers()}")
            PyImGui.text(f"Number of active Slots: {SMM.GetNumActiveSlots()}")
            ImGui.show_tooltip("\n".join([f"{i}. | Slot:{acc.SlotNumber} {acc.AccountEmail} | {acc.AgentData.CharacterName}" for i, acc in enumerate(SMM.GetAllAccounts().AccountData) if SMM.GetAllAccounts()._is_slot_active(i)]))                        
        
        MIN_WIDTH = 500
        MIN_HEIGHT = 700

        # Enforce minimum window size on this same window
        window_size = PyImGui.get_window_size()
        new_width = max(window_size[0], MIN_WIDTH)
        new_height = max(window_size[1], MIN_HEIGHT)

        # only update size if it changed
        if new_width != window_size[0] or new_height != window_size[1]:
            PyImGui.set_window_size(new_width, new_height, PyImGui.ImGuiCond.Always)

        # child region adjusts automatically
        if PyImGui.begin_child(
            "AccountsInfoChild",
            (new_width - 20, 0),
            True,
            PyImGui.WindowFlags.NoFlag
        ):
            for player in active_players:
                if PyImGui.begin_tab_bar("##Accounts"):
                    if PyImGui.begin_tab_item(f"{player.AgentData.CharacterName}"):
                        if PyImGui.begin_tab_bar("##AccountDetails"):
                            #Account Info Tab
                            if PyImGui.begin_tab_item("Account Info"):
                                draw_account_info(player)  # Draw Account Info
                                PyImGui.end_tab_item()                            
                            #Hero AI Tab
                            if PyImGui.begin_tab_item("Hero AI"):
                                if PyImGui.begin_child("HeroAIChild", (0, 0), False, PyImGui.WindowFlags.NoFlag):
                                    draw_heroai_info(player)
                                    PyImGui.end_child()
                                PyImGui.end_tab_item()                            
                            #Rank/Faction Info Tab
                            if PyImGui.begin_tab_item("Faction"):
                                if PyImGui.begin_child("FactionsChild", (0, 0), False, PyImGui.WindowFlags.NoFlag):
                                    draw_rank_info(player)
                                    AccountFactions(player).draw_content()
                                    PyImGui.end_child()
                                PyImGui.end_tab_item()
                            #Title Info Tab
                            if PyImGui.begin_tab_item("Titles"):
                                if PyImGui.begin_child("TitlesChild", (0, 0), False, PyImGui.WindowFlags.NoFlag):
                                    AccountTitles(player).draw_content()
                                    PyImGui.end_child()
                                PyImGui.end_tab_item()
                            #Available Characters Tab
                            if PyImGui.begin_tab_item("Available Characters"):
                                if PyImGui.begin_child("AvailableCharsChild", (0, 0), False, PyImGui.WindowFlags.NoFlag):
                                    draw_available_characters(player)
                                    PyImGui.end_child()
                                PyImGui.end_tab_item()
                            #Player Data Tab
                            if PyImGui.begin_tab_item("Player"):
                                if PyImGui.begin_child("PlayerDataChild", (0, 0), False, PyImGui.WindowFlags.NoFlag):
                                    PlayerData(player).draw_content()
                                    PyImGui.end_child()
                                PyImGui.end_tab_item()
                            #Experience Data Tab
                            if PyImGui.begin_tab_item("Agent"):
                                if PyImGui.begin_child("ExperienceDataChild", (0, 0), False, PyImGui.WindowFlags.NoFlag):
                                    AccountExperience(player).draw_content()
                                    HealthData(player).draw_content()
                                    PyImGui.end_child()
                                PyImGui.end_tab_item()
                            PyImGui.end_tab_bar()
                        PyImGui.end_tab_item()
                    PyImGui.end_tab_bar()
            PyImGui.end_child()

    PyImGui.end()



    
if __name__ == "__main__":
    main()
