from Py4GWCoreLib import *
from Py4GWCoreLib.HeroesAndPets import HeroesAndPets, Heroes, set_hero_behaviour
import os

MODULE_NAME = "Hero Helper"
MODULE_ICON = "Assets/Textures/Module_Icons/Hero Helper.png"

root_directory = PySystem.Console.get_projects_path()

# The hero logic and its settings live in the library (Py4GWCoreLib.HeroesAndPets);
# this widget runs it each frame and is its settings window.
widget_config = HeroesAndPets.settings()
config_module = ImGui.WindowModule(f"Config {MODULE_NAME}", window_name="Hero Helper Configuration", window_size=(300, 175), window_flags=PyImGui.WindowFlags.NoFlag)

# Window geometry delegated to ImGui native persistence
config_module.window_size = (620, 460)


class Helper:
    """UI helpers for this window; the hero logic is Heroes in the library."""

    @staticmethod
    def log_event(message=None):
        Heroes.log_event(message=message)

    @staticmethod
    def format_spell_title_case(spell_name):
        return Heroes.format_spell_title_case(spell_name)

    @staticmethod
    def visible_checkbox(label, value):
        PyImGui.push_style_color(PyImGui.ImGuiCol.FrameBg, Utils.ColorToTuple(Utils.RGBToColor(80, 80, 80, 255)))
        PyImGui.push_style_color(PyImGui.ImGuiCol.FrameBgHovered, Utils.ColorToTuple(Utils.RGBToColor(105, 105, 105, 255)))
        PyImGui.push_style_color(PyImGui.ImGuiCol.FrameBgActive, Utils.ColorToTuple(Utils.RGBToColor(125, 125, 125, 255)))
        PyImGui.push_style_color(PyImGui.ImGuiCol.CheckMark, Utils.ColorToTuple(Utils.RGBToColor(80, 210, 255, 255)))
        PyImGui.push_style_color(PyImGui.ImGuiCol.Border, Utils.ColorToTuple(Utils.RGBToColor(170, 170, 170, 255)))
        result = PyImGui.checkbox(label, value)
        PyImGui.pop_style_color(5)
        return result

    @staticmethod
    def create_and_update_checkbox(label, config_attr, tooltip_text=None):
        prev = getattr(widget_config, config_attr)
        curr = Helper.visible_checkbox(label, prev)
        setattr(widget_config, config_attr, curr)

        if curr != prev:
            Helper.log_event(message=f"{label} {'Enabled' if curr else 'Disabled'}")

        if tooltip_text and PyImGui.is_item_hovered():
            PyImGui.set_tooltip(tooltip_text)

    _profession_icon_ids = {
        "Warrior": 1,
        "Ranger": 2,
        "Monk": 3,
        "Necromancer": 4,
        "Mesmer": 5,
        "Elementalist": 6,
        "Assassin": 7,
        "Ritualist": 8,
        "Paragon": 9,
        "Dervish": 10,
    }

    @staticmethod
    def get_profession_icon_path(profession_name: str) -> str:
        prof_id = Helper._profession_icon_ids.get(profession_name)
        if not prof_id:
            return ""
        return os.path.join(root_directory, f"Assets/Textures/Profession_Icons/[{prof_id}] - {profession_name}.png")

    @staticmethod
    def get_skill_icon_path(skill_name: str) -> str:
        skill_id = Skill.GetID(skill_name)
        if skill_id <= 0:
            return ""
        return GLOBAL_CACHE.Skill.ExtraData.GetTexturePath(skill_id)



def toggle_config_value(label: str, attr: str, width: int = 0, height: int = 25, tooltip: str = ""):
    curr = getattr(widget_config, attr)
    toggled = ImGui.toggle_button(label, curr, width, height)

    if toggled != curr:
        setattr(widget_config, attr, toggled)
        Helper.log_event(message=f"{label} {'Enabled' if toggled else 'Disabled'}")

    if tooltip and PyImGui.is_item_hovered():
        PyImGui.set_tooltip(tooltip)

def draw_feature_status(label: str, enabled: bool):
    status_icon = IconsFontAwesome5.ICON_CHECK if enabled else IconsFontAwesome5.ICON_TIMES
    status_text = "Enabled" if enabled else "Disabled"
    status_color = (
        Utils.ColorToTuple(Utils.RGBToColor(80, 200, 120, 255))
        if enabled else
        Utils.ColorToTuple(Utils.RGBToColor(220, 90, 90, 255))
    )
    PyImGui.text(f"{label} Status:")
    PyImGui.same_line(0, 6)
    PyImGui.text_colored(f"{status_icon} {status_text}", status_color)

def draw_tab_follow(config):
    PyImGui.text("Follow Delay (ms)")
    config.follow_delay = PyImGui.slider_int("##follow_delay_slider", config.follow_delay, 500, 2000)
    PyImGui.same_line(0, 5)
    config.follow_delay = PyImGui.input_int("##hidden_label", config.follow_delay)
    config.follow_delay = max(500, min(2000, config.follow_delay))
    
def draw_tab_smart_skills(config):
    PyImGui.text_disabled("Toggle automated hero support behaviors grouped by profession.")
    PyImGui.separator()
    skill_groups = [
        ("Mesmer", [
            ("Panic", "smart_panic_enabled", "Casts Panic on clustered enemy groups, preferring caster clumps.", "Panic"),
        ]),
        ("Monk", [
            ("Strength of Honor", "smart_honor_enabled", "[DISABLE HERO CASTING] Maintains Honor on melee party members; bows and spears are excluded.", "Strength_of_Honor"),
            ("Life Bond", "smart_life_bond_enabled", "[DISABLE HERO CASTING] Maintains Life Bond on melee party members other than the caster.", "Life_Bond"),
            ("Vigorous Spirit", "smart_vigorous_enabled", "Casts Vigorous Spirit on melee player in combat.", "Vigorous_Spirit"),
        ]),
        ("Necromancer", [
            ("Blood is Power", "smart_bip_enabled", "Automatically cast Blood is Power on player when needed.", "Blood_is_Power"),
            ("Dark Aura", "smart_dark_aura_enabled", "Hero maintains Masochism on itself, then Dark Aura on Necromancer player.", "Dark_Aura"),
        ]),
        ("Paragon", [
            ("Incoming!", "smart_incoming_fallback_enabled", "Hero uses Incoming! and Fall Back! even when Essence of Celerity is active.", "Incoming"),
            ("Fall Back!", "smart_incoming_fallback_enabled", "Hero uses Incoming! and Fall Back! even when Essence of Celerity is active.", "Fall_Back"),
        ]),
        ("Ritualist", [
            ("Signet of Spirits", "smart_sos_enabled", "Automatically casts Signet of Spirits when necessary.", "Signet_of_Spirits"),
            ("Soul Twisting", "smart_st_enabled", "Automatically casts Shelter and Union based on combat conditions.", "Soul_Twisting"),
            ("Splinter Weapon", "smart_splinter_enabled", "Casts Splinter on melee player in combat.", "Splinter_Weapon"),
            ("Xinrae's Weapon", "smart_xinrae_enabled", "Casts Xinrae's Weapon on the best nearby ally without an existing weapon spell, prioritizing pressure and low health.", "Xinraes_Weapon"),
        ]),
    ]

    icon_size = 30

    for profession_name, skills in skill_groups:
        profession_icon = Helper.get_profession_icon_path(profession_name)
        if profession_icon and os.path.exists(profession_icon):
            ImGui.DrawTexture(profession_icon, icon_size, icon_size)
            PyImGui.same_line(0, 8)

        if PyImGui.collapsing_header(f"{profession_name}##{profession_name}_group", PyImGui.TreeNodeFlags.DefaultOpen):
            for label, attr, tooltip, skill_name in skills:
                skill_icon = Helper.get_skill_icon_path(skill_name)
                if skill_icon and os.path.exists(skill_icon):
                    ImGui.DrawTexture(skill_icon, icon_size, icon_size)
                    PyImGui.same_line(0, 8)

                previous = getattr(config, attr)
                current = Helper.visible_checkbox(f"{label}##{attr}", previous)
                setattr(config, attr, current)
                if current != previous:
                    Helper.log_event(message=f"{label} {'Enabled' if current else 'Disabled'}")
                    config.save()
                if tooltip and PyImGui.is_item_hovered():
                    PyImGui.set_tooltip(tooltip)

            PyImGui.spacing()

def draw_tab_condition_cleanse(config):
    if not PyImGui.collapsing_header("Condition", PyImGui.TreeNodeFlags.DefaultOpen):
        return

    PyImGui.text_wrapped("Assign Prio Cleanse Conditions to Melee, Caster, or Both\n(Leave blank to keep default priority):")

    if PyImGui.begin_table("ConditionTable", 4, PyImGui.TableFlags.Borders | PyImGui.TableFlags.RowBg | PyImGui.TableFlags.SizingStretchSame):
        for header in ["Condition", "Melee", "Caster", "Both"]:
            PyImGui.table_setup_column(header)
        PyImGui.table_headers_row()

        changed = False
        for condition, data in config.conditions.items():
            PyImGui.table_next_row()

            PyImGui.table_next_column()
            PyImGui.text(condition.replace("_", " "))

            PyImGui.table_next_column()
            new_melee = Helper.visible_checkbox(f"##melee_{condition}", data["melee"])

            PyImGui.table_next_column()
            new_caster = Helper.visible_checkbox(f"##caster_{condition}", data["caster"])

            PyImGui.table_next_column()
            new_both = Helper.visible_checkbox(f"##both_{condition}", data["both"])

            prev = (data["melee"], data["caster"], data["both"])

            if new_melee and not data["melee"]:
                data.update(melee=True, caster=False, both=False)
            elif new_caster and not data["caster"]:
                data.update(melee=False, caster=True, both=False)
            elif new_both and not data["both"]:
                data.update(melee=False, caster=False, both=True)
            elif not new_melee and not new_caster and not new_both:
                data.update(melee=False, caster=False, both=False)

            changed |= (prev != (data["melee"], data["caster"], data["both"]))

        PyImGui.end_table()
        if changed:
            config.save()

    if PyImGui.button("Set Recommended Defaults", height=25):
        defaults = {
            "Blind": {"melee": True},
            "Weakness": {"melee": True},
            "Dazed": {"caster": True},
            "Crippled": {"both": True},
        }
        for cond, values in defaults.items():
            if cond in config.conditions:
                config.conditions[cond].update(melee=False, caster=False, both=False)
                config.conditions[cond].update(values)
        config.save()

    PyImGui.same_line(0.0, -1)
    button_width = int(PyImGui.get_content_region_avail()[0])
    toggle_config_value("Enable Condition", "smart_con_cleanse_toggled", button_width, 25, "Toggle automatic condition handling")
    draw_feature_status("Condition", config.smart_con_cleanse_toggled)



def render_hex_group(title, hex_list):
    if not hex_list:
        return

    if PyImGui.collapsing_header(f"Priority Hex for {title}", PyImGui.TreeNodeFlags.DefaultOpen):
        PyImGui.columns(2, f"{title}_hexes", False)
        midpoint = (len(hex_list) + 1) // 2
        for i, hex_name in enumerate(hex_list):
            PyImGui.text(f"- {hex_name.replace('_', ' ')}")
            if i == midpoint - 1:
                PyImGui.next_column()
        PyImGui.columns(1, "hex_columns", False)

def render_user_hex_editor(config):
    if not PyImGui.collapsing_header("Hex added by user", PyImGui.TreeNodeFlags.DefaultOpen):
        return

    PyImGui.set_tooltip("These are hexes you manually added. Red circle to remove")

    for hex_name in config.hexes_user:
        PyImGui.text(f"- {hex_name.replace('_', ' ')}")
        PyImGui.push_style_color(PyImGui.ImGuiCol.Button, (0.8, 0.0, 0.0, 1.0))
        PyImGui.push_style_color(PyImGui.ImGuiCol.ButtonHovered, (1.0, 0.2, 0.2, 1.0))
        PyImGui.push_style_color(PyImGui.ImGuiCol.Text, (1.0, 1.0, 1.0, 1.0))
        PyImGui.same_line(0, 5)
        if PyImGui.button(f"##{hex_name}", 10, 10):
            config.hexes_user.remove(hex_name.replace(" ", "_"))
            config.save_hexes()
            Helper.log_event(message=f"Removed {hex_name} from user hex list")
        PyImGui.pop_style_color(3)

    PyImGui.text("Add a hex spell:")
    config.user_hex_input = PyImGui.input_text("##user_hex_input", config.user_hex_input)
    PyImGui.same_line(0, 5)

    if PyImGui.button("Add Hex", int(PyImGui.get_content_region_avail()[0])):
        user_input = config.user_hex_input.strip()
        formatted = Helper.format_spell_title_case(user_input)

        if not formatted:
            Helper.log_event(message="Input was empty. Skipping.")
        elif formatted not in [h.lower() for h in config.hexes_user]:
            config.hexes_user.append(formatted)
            config.save_hexes()
            Helper.log_event(message=f"Added {formatted} to the user hex list.")
        else:
            Helper.log_event(message=f"{formatted} is already in the list. Skipping.")

        config.user_hex_input = ""

def draw_tab_hex_removal(config):
    if not PyImGui.collapsing_header("Hex", PyImGui.TreeNodeFlags.DefaultOpen):
        return

    PyImGui.text_wrapped("These hexes will be prioritized.")
    PyImGui.set_tooltip("Hex in each list will be removed automatically when detected.")

    render_hex_group("Melee", config.hexes_melee)
    render_hex_group("Casters", config.hexes_caster)
    render_hex_group("All", config.hexes_all)
    render_hex_group("Paragons", config.hexes_paragon)
    render_user_hex_editor(config)

    available_width = PyImGui.get_content_region_avail()[0]
    button_width = int(available_width)

    toggle_config_value("Enable Hex", "smart_hex_cleanse_toggled", button_width, 25, "Toggle automatic hex handling")
    draw_feature_status("Hex", config.smart_hex_cleanse_toggled)


def draw_tab_interrupt(config):
    PyImGui.text_wrapped("Manage skills that heroes will interrupt.")

    if PyImGui.collapsing_header("Skills To Interrupt", PyImGui.TreeNodeFlags.DefaultOpen):
        for skill in config.skills_to_rupt:
            skill_icon = Helper.get_skill_icon_path(skill)
            if skill_icon and os.path.exists(skill_icon):
                ImGui.DrawTexture(skill_icon, 24, 24)
                PyImGui.same_line(0, 8)

            PyImGui.text(f"{skill.replace('_', ' ')}")
            PyImGui.same_line(0, 8)
            if PyImGui.button(f"##Remove_{skill}", 20, 20):
                config.skills_to_rupt.remove(skill)
                config.save_skills_to_rupt()
                Helper.log_event(message=f"Removed {skill} from interrupt list")

    config.user_skill_input = PyImGui.input_text("##user_skill_input", config.user_skill_input)
    PyImGui.same_line(0, 5)

    button_width = int(PyImGui.get_content_region_avail()[0])
    if PyImGui.button("Add Skill", button_width):
        input_str = config.user_skill_input.strip()
        formatted = Helper.format_spell_title_case(input_str)

        if not formatted:
            Helper.log_event(message="Input was empty. Skipping.")
        elif formatted in config.skills_to_rupt:
            Helper.log_event(message=f"{formatted} is already in the interrupt list.")
        else:
            config.skills_to_rupt.append(formatted)
            config.save_skills_to_rupt()
            Helper.log_event(message=f"Added {formatted} to the interrupt list.")

        config.user_skill_input = ""

    button_width = int(PyImGui.get_content_region_avail()[0])
    toggle_config_value("Enable Hero Interrupt", "smart_interrupt_toggled", button_width, 34, "Toggle automatic hero interrupts")
    draw_feature_status("Interrupt", config.smart_interrupt_toggled)

def draw_config_tabs(widget_config):
    def responsive_tab_label(icon, full_text, short_text, unique_id, max_width):
        candidates = [
            f"{icon} {full_text}",
            f"{icon} {short_text}",
            f"{icon}",
        ]
        chosen = candidates[-1]
        for text in candidates:
            if PyImGui.calc_text_size(text)[0] <= max_width:
                chosen = text
                break
        return f"{chosen}##{unique_id}"

    available_width = max(1.0, PyImGui.get_content_region_avail()[0])
    per_tab_width = max(24.0, (available_width / 5.0) - 18.0)

    if not PyImGui.begin_tab_bar("Hero Helper Config Tabs"):
        return

    open_follow = PyImGui.begin_tab_item(
        responsive_tab_label(IconsFontAwesome5.ICON_USER, "Follow", "Follow", "follow_tab", per_tab_width)
    )
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip("Follow settings")
    if open_follow:
        draw_tab_follow(widget_config)
        PyImGui.end_tab_item()

    open_skills = PyImGui.begin_tab_item(
        responsive_tab_label(IconsFontAwesome5.ICON_MAGIC, "Smart Skills", "Skills", "skills_tab", per_tab_width)
    )
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip("Smart Skills")
    if open_skills:
        draw_tab_smart_skills(widget_config)
        PyImGui.end_tab_item()

    open_cond = PyImGui.begin_tab_item(
        responsive_tab_label(IconsFontAwesome5.ICON_HEART, "Condition", "Cond", "cond_tab", per_tab_width)
    )
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip("Condition")
    if open_cond:
        draw_tab_condition_cleanse(widget_config)
        PyImGui.end_tab_item()

    open_hex = PyImGui.begin_tab_item(
        responsive_tab_label(IconsFontAwesome5.ICON_SHIELD_ALT, "Hex", "Hex", "hex_tab", per_tab_width)
    )
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip("Hex")
    if open_hex:
        draw_tab_hex_removal(widget_config)
        PyImGui.end_tab_item()

    open_interrupt = PyImGui.begin_tab_item(
        responsive_tab_label(IconsFontAwesome5.ICON_BOLT, "Smart Interrupt", "Interrupt", "interrupt_tab", per_tab_width)
    )
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip("Smart Interrupt")
    if open_interrupt:
        draw_tab_interrupt(widget_config)
        PyImGui.end_tab_item()

    PyImGui.end_tab_bar()

def _render_behavior_buttons():
    total_width = PyImGui.get_content_region_avail()[0] - 10
    button_width = total_width / 3

    if PyImGui.button("Fight", width=button_width):
        widget_config.hero_behaviour = 0
        set_hero_behaviour(0)

    PyImGui.same_line(0.0, 5.0)

    if PyImGui.button("Guard", width=button_width):
        widget_config.hero_behaviour = 1
        set_hero_behaviour(1)

    PyImGui.same_line(0.0, 5.0)

    if PyImGui.button("Avoid", width=button_width):
        widget_config.hero_behaviour = 2
        set_hero_behaviour(2)


def draw_options_window():
    PyImGui.text_colored("Live Control Panel", Utils.ColorToTuple(Utils.RGBToColor(255, 210, 120, 255)))

    if not PyImGui.begin_child("Console", size=(0.0, 70.0), border=True, flags=0):
        return

    PyImGui.text_disabled("Event Log")
    for log in reversed(Heroes.console_logs):
        PyImGui.text(log)
    PyImGui.end_child()
    PyImGui.separator()

    _render_behavior_buttons()
    PyImGui.separator()

    available_width = PyImGui.get_content_region_avail()[0]
    button_width = int(available_width)

    new_state = ImGui.toggle_button("Follow", widget_config.smart_follow_toggled, button_width, 30)
    if new_state != widget_config.smart_follow_toggled:
        Helper.log_event(message=f"Hero Follow {'Enabled' if new_state else 'Disabled'}")
    widget_config.smart_follow_toggled = new_state

def draw_embedded_window():
    # Embedded sidebar/party-frame config UI intentionally disabled.
    # All configuration is now exposed through configure().
    return

def configure():
    global widget_config, config_module
       
    if config_module.first_run:
        PyImGui.set_next_window_size(config_module.window_size[0], config_module.window_size[1])
        # Window position delegated to ImGui native persistence
        config_module.first_run = False
        
    if PyImGui.begin(config_module.window_name, config_module.window_flags):
        PyImGui.text_colored(f"{IconsFontAwesome5.ICON_COG} Hero Helper", Utils.ColorToTuple(Utils.RGBToColor(255, 210, 120, 255)))
        PyImGui.same_line(0, 8)
        PyImGui.text_disabled("Configuration Center")
        PyImGui.separator()

        if PyImGui.begin_tab_bar("Hero Helper Root Tabs"):
            if PyImGui.begin_tab_item(f"{IconsFontAwesome5.ICON_SLIDERS_H} Controls"):
                if PyImGui.begin_child("##herohelper_controls_panel", size=(0, 0), border=True, flags=0):
                    draw_options_window()
                    PyImGui.end_child()
                PyImGui.end_tab_item()

            if PyImGui.begin_tab_item(f"{IconsFontAwesome5.ICON_TOOLS} Configuration"):
                if PyImGui.begin_child("##herohelper_config_panel", size=(0, 0), border=True, flags=0):
                    draw_config_tabs(widget_config)
                    PyImGui.end_child()
                PyImGui.end_tab_item()

            PyImGui.end_tab_bar()

        # Window geometry delegated to ImGui native persistence

    PyImGui.end()
    
def tooltip():
    PyImGui.begin_tooltip()

    # Title
    title_color = Color(255, 200, 100, 255)
    ImGui.push_font("Regular", 20)
    PyImGui.text_colored("HeroHelper", title_color.to_tuple_normalized())
    ImGui.pop_font()
    PyImGui.spacing()
    PyImGui.separator()

    # Description
    PyImGui.text("An advanced reactive combat assistant that enhances Guild Wars heroes")
    PyImGui.text("with high-level logic for interrupts, cleansing, and elite skill")
    PyImGui.text("management. It automates critical support roles for the party.")
    PyImGui.spacing()

    # Features
    PyImGui.text_colored("Features:", title_color.to_tuple_normalized())
    PyImGui.bullet_text("Smart Interrupt: High-speed automated interrupts on enemy casters")
    PyImGui.bullet_text("Condition/Hex: Priority-based cleansing of dangerous debuffs")
    PyImGui.bullet_text("Elite Management: Optimized logic for BiP, Soul Twisting, and SoS")
    PyImGui.bullet_text("Buff Maintenance: Automated upkeep of Splinter Weapon, Honor, and Life Bond")
    PyImGui.bullet_text("Smart Healing: Ally/Pet healing that excludes minions from targeting")
    PyImGui.bullet_text("Action Queue: Sequential skill execution to prevent animation canceling")
    PyImGui.bullet_text("Status HUD: Embedded window showing real-time hero state and toggles")

    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.spacing()

    # Credits
    PyImGui.text_colored("Credits:", title_color.to_tuple_normalized())
    PyImGui.bullet_text("Developed by Torx")
    PyImGui.bullet_text("Contributors: Apo, TyanNuttall, Wick-Divinus, Greg-76")

    PyImGui.end_tooltip()



def main():
    HeroesAndPets.update_heroes()
    return True

if __name__ == "__main__":
    main()
