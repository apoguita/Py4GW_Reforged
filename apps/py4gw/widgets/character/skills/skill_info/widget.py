from __future__ import annotations

import PyImGui
import PySkill
import PySystem

from py4gw.engine.basics.Color import ColorPalette
from py4gw.engine.basics.ui.imgui.wrapper import ImGui
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.character.skills._shared.skill_data import SkillData

MODULE_NAME = "Skill Atlas"
TEXTURE_FOLDER = "apps\\py4gw\\engine\\basics\\assets\\textures\\Game UI\\Skill Description\\"
PROFESSION_TEXTURE_FOLDER = "apps\\py4gw\\engine\\basics\\assets\\textures\\Profession_Icons\\"


def DrawCompareSkills():
    def compare_text(display_name, val_a, val_b):
        PyImGui.table_next_row()
        
        # Color by equality
        color = ColorPalette.GetColor("Green") if val_a == val_b else ColorPalette.GetColor("Red")
        normalized = color.to_tuple_normalized()

        # Skill A Column
        PyImGui.table_next_column()
        PyImGui.text_colored(f"{display_name}: {val_a}", normalized)

        # Skill B Column
        PyImGui.table_next_column()
        PyImGui.text_colored(f"{display_name}: {val_b}", normalized)

    global hovered_skill, askill_a, askill_b
    window_flags = PyImGui.WindowFlags.AlwaysAutoResize
    if PyImGui.begin("compare", window_flags):
        hs = GLOBAL_CACHE.SkillBar.GetHoveredSkillID()
        if hs != 0:
            hovered_skill = hs

        PyImGui.text(f"Hovered Skill ID: {hovered_skill}")
        askill_a = PyImGui.input_int("Skill A", askill_a)
        askill_b = PyImGui.input_int("Skill B", askill_b)

        if askill_a != 0 and askill_b != 0:
            if PyImGui.begin_table("Skills Comparison Table", 2, PyImGui.TableFlags.Borders | PyImGui.TableFlags.RowBg):
                PyImGui.table_setup_column("Skill A")
                PyImGui.table_setup_column("Skill B")
                PyImGui.table_headers_row()

                skill_a = PySkill.Skill(askill_a)
                skill_b = PySkill.Skill(askill_b)

                # Texture + Name
                PyImGui.table_next_row()
                PyImGui.table_next_column()
                ImGui.DrawTexture(GLOBAL_CACHE.Skill.ExtraData.GetTexturePath(askill_a), 96, 96)
                PyImGui.text(f"ID: {askill_a}")
                PyImGui.text(f"Name: {GLOBAL_CACHE.Skill.GetNameFromWiki(askill_a)}")

                PyImGui.table_next_column()
                ImGui.DrawTexture(GLOBAL_CACHE.Skill.ExtraData.GetTexturePath(askill_b), 96, 96)
                PyImGui.text(f"ID: {askill_b}")
                PyImGui.text(f"Name: {GLOBAL_CACHE.Skill.GetNameFromWiki(askill_b)}")

                # Field comparisons
                compare_text("special", skill_a.special, skill_b.special)
                compare_text("combo_req", skill_a.combo_req, skill_b.combo_req)
                compare_text("effect1", skill_a.effect1, skill_b.effect1)
                compare_text("condition", skill_a.condition, skill_b.condition)
                compare_text("effect2", skill_a.effect2, skill_b.effect2)
                compare_text("weapon_req", skill_a.weapon_req, skill_b.weapon_req)
                compare_text("title", skill_a.title, skill_b.title)
                compare_text("id_pvp", skill_a.id_pvp, skill_b.id_pvp)
                compare_text("combo", skill_a.combo, skill_b.combo)
                compare_text("target", skill_a.target, skill_b.target)
                compare_text("skill_equip_type", skill_a.skill_equip_type, skill_b.skill_equip_type)
                compare_text("overcast", skill_a.overcast, skill_b.overcast)
                compare_text("energy_cost", skill_a.energy_cost, skill_b.energy_cost)
                compare_text("health_cost", skill_a.health_cost, skill_b.health_cost)
                compare_text("adrenaline", skill_a.adrenaline, skill_b.adrenaline)
                compare_text("activation", skill_a.activation, skill_b.activation)
                compare_text("aftercast", skill_a.aftercast, skill_b.aftercast)
                compare_text("duration_0pts", skill_a.duration_0pts, skill_b.duration_0pts)
                compare_text("duration_15pts", skill_a.duration_15pts, skill_b.duration_15pts)
                compare_text("recharge", skill_a.recharge, skill_b.recharge)
                compare_text("skill_arguments", skill_a.skill_arguments, skill_b.skill_arguments)
                compare_text("scale_0pts", skill_a.scale_0pts, skill_b.scale_0pts)
                compare_text("scale_15pts", skill_a.scale_15pts, skill_b.scale_15pts)
                compare_text("bonus_scale_0pts", skill_a.bonus_scale_0pts, skill_b.bonus_scale_0pts)
                compare_text("bonus_scale_15pts", skill_a.bonus_scale_15pts, skill_b.bonus_scale_15pts)
                compare_text("aoe_range", skill_a.aoe_range, skill_b.aoe_range)
                compare_text("const_effect", skill_a.const_effect, skill_b.const_effect)
                compare_text("caster_overhead_animation_id", skill_a.caster_overhead_animation_id, skill_b.caster_overhead_animation_id)
                compare_text("caster_body_animation_id", skill_a.caster_body_animation_id, skill_b.caster_body_animation_id)
                compare_text("target_body_animation_id", skill_a.target_body_animation_id, skill_b.target_body_animation_id)
                compare_text("target_overhead_animation_id", skill_a.target_overhead_animation_id, skill_b.target_overhead_animation_id)
                compare_text("h0004", skill_a.h0004, skill_b.h0004)
                compare_text("h0032", skill_a.h0032, skill_b.h0032)
                compare_text("h0037", skill_a.h0037, skill_b.h0037)

                PyImGui.end_table()

    PyImGui.end()
    


selected_skill = 2235
compare_skills = False

table_start = (0.0, 0.0)
table_end = (0.0, 0.0)

hovered_skill = 0
askill_a = 0
askill_b = 0

    
 
class FilterButton:
    def __init__(self, profession: str, texture_path: str, width: int = 32, height: int = 32):
        self.profession_name = profession
        self.texture_path = texture_path
        self.active = False
        self.width = width
        self.height = height

    def draw(self):
        self.active = ImGui.image_toggle_button(
            f"##{self.profession_name}_button",
            self.texture_path,
            self.active,
            self.width,
            self.height
        )
             
             
ProfessionButtons = [
    FilterButton("Warrior", PROFESSION_TEXTURE_FOLDER + "[1] - Warrior.png"),
    FilterButton("Ranger", PROFESSION_TEXTURE_FOLDER + "[2] - Ranger.png"),
    FilterButton("Monk", PROFESSION_TEXTURE_FOLDER + "[3] - Monk.png"),
    FilterButton("Necromancer", PROFESSION_TEXTURE_FOLDER + "[4] - Necromancer.png"),
    FilterButton("Mesmer", PROFESSION_TEXTURE_FOLDER + "[5] - Mesmer.png"),
    FilterButton("Elementalist", PROFESSION_TEXTURE_FOLDER + "[6] - Elementalist.png"),
    FilterButton("Assassin", PROFESSION_TEXTURE_FOLDER + "[7] - Assassin.png"),
    FilterButton("Ritualist", PROFESSION_TEXTURE_FOLDER + "[8] - Ritualist.png"),
    FilterButton("Paragon", PROFESSION_TEXTURE_FOLDER + "[9] - Paragon.png"),
    FilterButton("Dervish", PROFESSION_TEXTURE_FOLDER + "[10] - Dervish.png")
]
    
def DrawMainWindow():
    expanded, _ = ImGui.begin_with_close(MODULE_NAME, None, PyImGui.WindowFlags(PyImGui.WindowFlags.AlwaysAutoResize))
    if expanded:
        
        window_size = PyImGui.get_window_size()
        PyImGui.text(f"window_width: {window_size[0]}")
        PyImGui.same_line(0,-1)
        PyImGui.text(f"window_height: {window_size[1]}")
        
        for index, button in enumerate(ProfessionButtons):
            button.draw()
            if index < len(ProfessionButtons) - 1:
                PyImGui.same_line(0, 5)


    ImGui.end()



def main():
    global selected_skill, compare_skills, table_start, table_end
    
    if not Routines.Checks.Map.MapValid():
        return
    
    try:
        DrawMainWindow()
        window_flags = PyImGui.WindowFlags.AlwaysAutoResize
        if PyImGui.begin("move", window_flags):
            hovered_skill = GLOBAL_CACHE.SkillBar.GetHoveredSkillID()
            PyImGui.text(f"Hovered Skill ID: {hovered_skill}")
            if hovered_skill != 0:
                selected_skill = hovered_skill

            selected_skill = PyImGui.input_int("Selected Skill ID", selected_skill)

            compare_skills = ImGui.toggle_button("Compare Skills", compare_skills)
            if compare_skills:
                DrawCompareSkills()

            if selected_skill != 0:
                skill = SkillData(selected_skill)
                skill.DrawSkillCard()
      
                
        PyImGui.end()
    except Exception as e:
        PySystem.Console.Log(MODULE_NAME, f"Error: {str(e)}", PySystem.Console.MessageType.Error)
        raise

if __name__ == "__main__":
    main()
    
