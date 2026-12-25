import math
import time
import traceback
from collections import deque
from typing import Deque

import PyImGui
import PySkill
import PySkillbar

import py4gw.engine.basics.ui.node_editor.dNodes as dNodes
from py4gw.engine.basics.Color import Color
from py4gw.engine.basics.Console import Console
from py4gw.engine.basics.Keystroke import Keystroke
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.basics.Timer import Timer
from py4gw.engine.basics.ui.imgui.wrapper import ImGui
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.Effect import Effects
from py4gw.engine.game.native.context.AgentContext import AgentLivingStruct
from py4gw.engine.game.Player import Player
from py4gw.engine.game.Skill import Skill
from py4gw.engine.game.Skillbar import SkillBar
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.hero_ai.cache_data import CacheData
from py4gw.widgets.character.skills._shared.skill_data import SkillData as SkillDataOG

# import node_editor as ed

"""Module by Dharmanatrix for autocasting spells for ease of play."""


first_run = True


cached_data = CacheData()

# ——— Window Persistence Setup ———
ini_window = Settings("Widgets/Config/ezcast_settings.ini", "global")
save_window_timer = Timer()
save_window_timer.Start()

# String consts
MODULE_NAME = "EZ Cast"  # Change this Module name
COLLAPSED = "collapsed"
X_POS = "x"
Y_POS = "y"

# load last‐saved window state (fallback to 100,100 / un-collapsed)
window_x = ini_window.get_int(MODULE_NAME, X_POS, 100)
window_y = ini_window.get_int(MODULE_NAME, Y_POS, 100)
window_collapsed = ini_window.get_bool(MODULE_NAME, COLLAPSED, False)


# "Triggers", "Flow", "Logic/Math", "Data", "Output"
TRIGGER_COLOR: Color = Color.from_tuple((0.50, 0.2, 0.2, 1.0)) # RED
LOGIC_COLOR: Color = Color.from_tuple((0.2, 0.5, 0.2, 1.0)) #GREEN
GAME_COLOR: Color = Color.from_tuple((0.5, 0.35, 0.05, 1.0)) #YELLOW
DATA_COLOR: Color = Color.from_tuple((0, 0.3, 0.8, 1.0)) #LIGHT BLUE
OUTPUT_COLOR: Color = Color.from_tuple((0.8, 0, 0.8, 1.0)) #PINK


class Cache:
    def __init__(self):
        self.busy_timer = 0
        self.previous_time = 0
        self.ping_buffer = 0.05 #delay added after a cast should complete to avoid actions queueing when not ready
        self.ezcast_cast_minimum_timer = 0.1 #minimum delay between cast attempts, used for instant speed skills
        self.dev_mode = False
        #General
        self.e_percent = 1
        self.energy = 0
        self.max_energy = 25
        self.player_id = 0
        self.target_id = 0
        #Generic
        self.generic_skill_use_checkbox = False
        self.reset_generic_skill_on_mapload = False
        self.generic_energy_buffer = 5
        self.drop_skill = [False] * 8
        self.maintain_skill = [False] * 8
        self.spam_skill = [False] * 8
        self.combat_skill = [False] * 8
        self.combat_ranges = [144, 166, 240, 322, 1000, 1248, 1498, 2000]
        self.combat_range_index = 0
        self.combat_range_names = ["Melee", "Adjacent", "Nearby", "Area", "Earshot", "Cast", "Longbow", "Prep"]
        self.combat_ranges_checkboxes = [False] * len(self.combat_ranges)
        self.combat_range_slider = 1000
        self.skill_array = [self.drop_skill, self.maintain_skill, self.spam_skill, self.combat_skill]

        self.generic_skill_use_buffer = 0.25
        self.combat = False
        #Refrainer
        self.refrainer_use_checkbox = False
        self.refrain_buffer = 1.25
        self.refrain_delay = 0.2
        #Aota
        self.aota_checkbox = False
        self.aota_threshold = 20
        #Quick attack
        self.qa_checkbox = False
        self.qa_attack_time = 1
        self.qa_percent_cancel = 0.5
        self.qa_attack_detect = False
        #smartcast
        self.sc_checkbox = False
        self.node_space = dNodes.NodeSpace("SmartCastSpace")
        self.smart_cast_triggered = False


cache = Cache()


class PinTypes(dNodes.PinType):
    BOOL = 1
    FLOAT = 2


class PinBool(dNodes.Pin):
    def __init__(self, is_in: bool, parent_id):
        super().__init__(is_in, PinTypes.BOOL, parent_id)
        self.value = False


class PinFloat(dNodes.Pin):
    def __init__(self, is_in: bool, parent_id):
        super().__init__(is_in, PinTypes.FLOAT, parent_id)
        self.value = False
        self.radius = 10
        self.thickness = 4

    def draw_override(self):
        rgba = LOGIC_COLOR.to_rgba()
        PyImGui.draw_list_add_circle(self.location[0] + self.radius - self.thickness + 2, self.location[1] + self.radius - self.thickness + 2, self.radius - self.thickness,
                                     Color._pack_rgba(180, 20, 20, 255), 3, self.thickness)


class NodeOnFrame(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "On Frame"
        self.index = 0
        self.height = 20
        self.width = 70
        self.side_padding = 20
        self.output_pin = PinBool(False, self.id)
        self.pins.append(self.output_pin)
        self.header_color = TRIGGER_COLOR.to_tuple_normalized()

    def draw_body(self):
        PyImGui.text("Start Here")

    def execute(self):
        global cache
        self.output_pin.value = True
        cache.node_space.propagate_pin(self.output_pin)


class NodeLogicAnd(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "And"
        self.height = 60
        self.output_pin = PinBool(False, self.id)
        self.input_pins = PinBool(True, self.id), PinBool(True, self.id)
        self.inputs_updated = [False, False]
        self.pins.append(self.output_pin)
        self.pins.extend(self.input_pins)
        self.header_color = LOGIC_COLOR.to_tuple_normalized()

    def execute(self):
        self.output_pin.value = self.input_pins[0].value and self.input_pins[1].value
        global cache
        cache.node_space.propagate_pin(self.output_pin)

    def pre_execute(self):
        self.inputs_updated = [False, False]

    def inform_update(self, pin: dNodes.Pin):
        if pin is self.input_pins[0]:
            self.inputs_updated[0] = True
        else:
            self.inputs_updated[1] = True
        if self.inputs_updated[0] and self.inputs_updated[1]:
            self.execute()


class NodeLogicOr(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Or"
        self.height = 60
        self.output_pin = PinBool(False, self.id)
        self.input_pins = PinBool(True, self.id), PinBool(True, self.id)
        self.inputs_updated = [False, False]
        self.pins.append(self.output_pin)
        self.pins.extend(self.input_pins)
        self.header_color = LOGIC_COLOR.to_tuple_normalized()

    def execute(self):
        self.output_pin.value = self.input_pins[0].value or self.input_pins[1].value
        global cache
        cache.node_space.propagate_pin(self.output_pin)

    def pre_execute(self):
        self.inputs_updated = [False, False]

    def inform_update(self, pin: dNodes.Pin):
        if pin is self.input_pins[0]:
            self.inputs_updated[0] = True
        else:
            self.inputs_updated[1] = True
        if self.inputs_updated[0] and self.inputs_updated[1]:
            self.execute()


class NodeLogicNot(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Not"
        self.height = 20
        self.width = 40
        self.output_pin = PinBool(False, self.id)
        self.input_pin = PinBool(True, self.id)
        self.pins.append(self.output_pin)
        self.pins.append(self.input_pin)
        self.header_color = LOGIC_COLOR.to_tuple_normalized()

    def execute(self):
        self.output_pin.value = not self.input_pin.value
        global cache
        cache.node_space.propagate_pin(self.output_pin)

    def inform_update(self, pin: dNodes.Pin):
        self.execute()


class NodeLogicGreaterThan(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Greater Than"
        self.height = 45
        self.width = 90
        self.output_pin = PinBool(False, self.id)
        self.input_pins = PinFloat(True, self.id), PinFloat(True, self.id)
        self.side_padding = self.input_pins[0].radius * 2
        self.inputs_updated = [False, False]
        self.pins.append(self.output_pin)
        self.pins.extend(self.input_pins)
        self.header_color = LOGIC_COLOR.to_tuple_normalized()

    def execute(self):
        self.output_pin.value = self.input_pins[0].value > self.input_pins[1].value
        global cache
        if self.output_pin.value:
            cache.node_space.propagate_pin(self.output_pin)

    def draw_body(self):
        PyImGui.text(f"{self.input_pins[0].value : .2f}")
        PyImGui.text(f"{self.input_pins[1].value : .2f}")

    def pre_execute(self):
        self.inputs_updated = [False, False]

    def inform_update(self, pin: dNodes.Pin):
        if pin is self.input_pins[0]:
            self.inputs_updated[0] = True
        else:
            self.inputs_updated[1] = True
        if self.inputs_updated[0] and self.inputs_updated[1]:
            self.execute()

class SkillData(SkillDataOG):
    def draw_skill_icon_small(self):
        # Texture column
        PyImGui.begin_group()
        texture_path = GLOBAL_CACHE.Skill.ExtraData.GetTexturePath(self.skill_id)
        pos = PyImGui.get_cursor_pos()
        ImGui.DrawTexture(texture_path, 24, 24)
        PyImGui.set_cursor_pos((pos[0], pos[1]))
        PyImGui.dummy((24, 24))


class NodeEffect(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Effect"
        self.height = 45
        self.width = 160
        self.output_pin = PinFloat(False, self.id)
        self.input_pin = PinBool(True, self.id)
        self.pins.append(self.output_pin)
        self.pins.append(self.input_pin)
        self.header_color = GAME_COLOR.to_tuple_normalized()
        self.skill_id = -1
        self.scroll_mod = 0
        self.search = ""
        self.skills: Deque[int] = deque(range(1, 10))
        self.limit = 0

    def populate_skills(self, fill_count):
        skill_id = 1
        direction = 0
        if fill_count > 0 and len(self.skills) > 0:
            skill_id = self.skills[-1]
            direction = 1
        elif len(self.skills) > 0:
            skill_id = self.skills[0]
            direction = -1
        else:
            skill_id = 1
            direction = 1
        terms = self.search.lower().split(",")
        while len(self.skills) < 10:
            skill_id += direction
            self.limit = 0
            if skill_id > 3500:
                self.limit = 1
                break
            if skill_id < 0:
                self.limit = -1
                break
            name = Skill.GetName(skill_id)
            if len(name) < 3:
                continue
            if not all(term in name.lower() for term in terms):
                continue
            self.skills.append(skill_id) if direction == 1 else self.skills.appendleft(skill_id)

    def draw_body(self):
        self.output_pin.value = GLOBAL_CACHE.Effects.GetEffectTimeRemaining(Player.GetAgentID(), self.skill_id) / 1000
        if PyImGui.begin_popup(f"{self.id}selector"):
            old = self.search
            self.search = PyImGui.input_text("Search", self.search)
            changed = old != self.search
            terms = self.search.lower().split(",")
            PyImGui.begin_child(f"{self.id}selectorlistchild", (260, 300), False, PyImGui.WindowFlags.NoScrollbar)
            scroll = PyImGui.get_io().mouse_wheel
            scroll *= -1
            scroll_save = scroll
            # PyImGui.text(f"scroll {scroll} changed {changed}")
            while scroll > 0 and self.limit <= 0:
                scroll -= 1
                self.skills.popleft()
            while scroll < 0 and self.limit >= 0:
                scroll += 1
                self.skills.pop()
            if scroll_save != 0:
                self.populate_skills(scroll_save)
            if changed:
                self.skills.clear()
                self.populate_skills(10)
            for id in self.skills:
                name = Skill.GetName(id)
                sd = SkillData(id)
                sd.draw_skill_icon_small()
                PyImGui.same_line(0, 0)
                if PyImGui.button(name):
                    PyImGui.close_current_popup()
                    self.skill_id = id
                    self.search = ""
            PyImGui.end_child()
            PyImGui.end_popup()
        else:
            if self.skill_id == -1:
                if PyImGui.button("Select Skill"):
                    PyImGui.open_popup(f"{self.id}selector")
                    self.skills.clear()
                    self.populate_skills(1)
            else:
                sd = SkillData(self.skill_id)
                sd.draw_skill_icon_small()
                PyImGui.same_line(0, 0)
                if PyImGui.button(f"{Skill.GetName(self.skill_id)}"):
                    PyImGui.open_popup(f"{self.id}selector")
                    self.skills.clear()
                    self.populate_skills(1)
                PyImGui.text(f"{self.output_pin.value: .2f}")

    def draw_body__(self):
        PyImGui.set_next_window_size(260, 300)
        if PyImGui.begin_popup(f"{self.id}selector"):
            old = self.search
            self.search = PyImGui.input_text("Search", self.search)
            changed = old == self.search
            terms = self.search.lower().split(",")
            PyImGui.begin_child(f"{self.id}selectorlistchild")
            PyImGui.text("Skill list")
            sy = PyImGui.get_scroll_y()
            sy = round(sy / 24)
            if self.scroll_mod > 12:
                PyImGui.set_scroll_y(24*12)
            self.scroll_mod += sy - 12
            if self.scroll_mod < 0:
                self.scroll_mod = 0
            i = self.scroll_mod
            limit = 24
            while i < limit + self.scroll_mod:
                i += 1
                if i > 3500:
                    self.skills.append(-1)
                    break
                name = Skill.GetName(i)
                if len(name) < 3:
                    limit += 1
                    continue
                if not all(term in name.lower() for term in terms):
                    limit += 1
                    continue
                sd = SkillData(i)
                sd.draw_skill_icon_small()
                PyImGui.same_line(0, 0)
                if PyImGui.button(name):
                    PyImGui.close_current_popup()
                    self.skill_id = i
                    self.search = ""
            PyImGui.end_child()
            PyImGui.end_popup()
        else:
            if self.skill_id == -1:
                if PyImGui.button("Select Skill"):
                    PyImGui.open_popup(f"{self.id}selector")
            else:
                sd = SkillData(self.skill_id)
                sd.draw_skill_icon_small()
                PyImGui.same_line(0, 0)
                if PyImGui.button(f"{Skill.GetName(self.skill_id)}"):
                    PyImGui.open_popup(f"{self.id}selector")

    def execute(self):
        global cache
        cache.node_space.propagate_pin(self.output_pin)

    def inform_update(self, pin: dNodes.Pin):
        if pin.value:
            self.execute()


class NodeEnergy(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Energy"
        self.height = 25
        self.width = 100
        self.output_pin = PinFloat(False, self.id)
        self.input_pin = PinBool(True, self.id)
        self.pins.append(self.output_pin)
        self.pins.append(self.input_pin)
        self.header_color = GAME_COLOR.to_tuple_normalized()

    def draw_body(self):
        global cache
        PyImGui.progress_bar(cache.e_percent, -1, 0, f"energy {cache.energy: .1f}")

    def execute(self):
        global cache
        self.output_pin.value = cache.energy
        cache.node_space.propagate_pin(self.output_pin)

    def inform_update(self, pin: dNodes.Pin):
        if pin.value:
            self.execute()


class NodeFrameDelta(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Time Delta"
        self.height = 40
        self.width = 80
        self.output_pin = PinFloat(False, self.id)
        self.input_pins = [PinBool(True, self.id), PinBool(True, self.id)]
        self.pins.append(self.output_pin)
        for pin in self.input_pins:
            self.pins.append(pin)
        self.header_color = GAME_COLOR.to_tuple_normalized()
        self.timer = time.time()
        self.tooltip = "Returns the time since this node was last called."

    def draw_body(self):
        self.output_pin.value = time.time() - self.timer
        PyImGui.text(f"{self.output_pin.value: .2f}")
        PyImGui.text("<-Reset")

    def execute(self):
        global cache
        cache.node_space.propagate_pin(self.output_pin)

    def inform_update(self, pin: dNodes.Pin):
        if pin is self.input_pins[0]:
            self.execute()
        elif pin is self.input_pins[1]:
            self.timer = time.time()



class NodeUseSkill(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Use Skill"
        self.height = 25
        self.width = 60
        self.input_pin = PinBool(True, self.id)
        self.pins.append(self.input_pin)
        self.header_color = OUTPUT_COLOR.to_tuple_normalized()
        self.skill_slot = 1

    def draw_body(self):
        PyImGui.push_item_width(PyImGui.get_content_region_avail()[0])
        self.skill_slot = PyImGui.combo(f"##useskillcombo{self.id}", self.skill_slot, ["", "1", "2", "3", "4", "5", "6", "7", "8"])
        PyImGui.pop_item_width()

    def execute(self):
        global cache
        cache.smart_cast_triggered = True
        cache.node_space.block_propagation = True
        SkillBar.UseSkill(self.skill_slot, Player.GetTargetID())

    def inform_update(self, pin: dNodes.Pin):
        if pin.value:
            self.execute()


class NodeTargetData(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Target"
        self.height = 60
        self.width = 100
        self.output_pin = PinFloat(False, self.id)
        self.input_pin = PinBool(True, self.id)
        self.pins.append(self.output_pin)
        self.pins.append(self.input_pin)
        self.header_color = GAME_COLOR.to_tuple_normalized()
        self.index = 0

    def draw_body(self):
        global cache
        self.index = PyImGui.combo(f"##TargetDataSelector{self.id}", self.index,
                                               ["HP", "Distance", "Allegiance"])
        PyImGui.text(f"{self.output_pin.value: .2f}")

    def execute(self):
        global cache
        if cache.target_id == 0:
            return
        match self.index:
            case 0:
                self.output_pin.value = Agent.GetHealth(cache.target_id)
            case 1:
                foe_x, foe_y = Agent.GetXY(cache.target_id)
                player_x, player_y = Agent.GetXY(cache.player_id)
                distance = math.sqrt((player_x - foe_x) ** 2 + (player_y - foe_y) ** 2)
                self.output_pin.value = distance
        if self.output_pin.value != 0:
            cache.node_space.propagate_pin(self.output_pin)

    def inform_update(self, pin: dNodes.Pin):
        if pin.value:
            self.execute()


class NodePlayerFree(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Player Free"
        self.height = 25
        self.width = 100
        self.output_pin = PinBool(False, self.id)
        self.input_pin = PinBool(True, self.id)
        self.pins.append(self.output_pin)
        self.pins.append(self.input_pin)
        self.header_color = GAME_COLOR.to_tuple_normalized()

    def draw_body(self):
        PyImGui.text(f"{self.output_pin.value}")

    def pre_execute(self):
        global cache
        ag = Agent.GetAgentByID(cache.player_id)
        if ag is None: return
        pl: AgentLivingStruct = ag.GetAsAgentLiving()
        if pl is None: return
        self.output_pin.value = not pl.is_casting and not pl.is_attacking

    def execute(self):
        global cache
        cache.node_space.propagate_pin(self.output_pin)

    def inform_update(self, pin: dNodes.Pin):
        if pin.value:
            self.execute()


class NodeInputFloat(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Number Input"
        self.height = 60
        self.width = 100
        self.output_pin = PinFloat(False, self.id)
        self.input_pins = PinBool(True, self.id), PinFloat(True, self.id), PinBool(True, self.id)
        self.pins.append(self.output_pin)
        self.pins.extend(self.input_pins)
        self.header_color = DATA_COLOR.to_tuple_normalized()
        self.value = 0.0

    def draw_body(self):
        self.value = PyImGui.input_float(f"##inputfloat{self.id}", self.value)
        PyImGui.dummy((0, 0))
        PyImGui.text("< Clear")

    def execute(self):
        global cache
        self.output_pin.value = self.value
        cache.node_space.propagate_pin(self.output_pin)

    def inform_update(self, pin: dNodes.Pin):
        if pin == self.input_pins[0]:
            self.execute()
        elif pin == self.input_pins[1]:
            self.value = pin.value
        elif pin == self.input_pins[2]:
            self.value = 0


class NodeMathOperation(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Math Op"
        self.height = 60
        self.width = 100
        self.output_pin = PinFloat(False, self.id)
        self.input_pins = PinFloat(True, self.id), PinFloat(True, self.id)
        self.inputs_updated = [False, False]
        self.pins.append(self.output_pin)
        self.pins.extend(self.input_pins)
        self.header_color = LOGIC_COLOR.to_tuple_normalized()
        self.value = 0.0
        self.index = 0

    def draw_body(self):
        PyImGui.push_item_width(self.width)
        self.index = PyImGui.combo(f"##operation{self.id}", self.index, ["Add", "Subtract", "Multiply", "Divide"])
        PyImGui.pop_item_width()

    def execute(self):
        global cache
        match self.index:
            case 0:
                self.output_pin.value = self.input_pins[0].value + self.input_pins[1].value
            case 1:
                self.output_pin.value = self.input_pins[0].value - self.input_pins[1].value
            case 2:
                self.output_pin.value = self.input_pins[0].value * self.input_pins[1].value
            case 3:
                self.output_pin.value = self.input_pins[0].value / self.input_pins[1].value
        cache.node_space.propagate_pin(self.output_pin)

    def inform_update(self, pin: dNodes.Pin):
        if pin is self.input_pins[0]:
            self.inputs_updated[0] = True
        else:
            self.inputs_updated[1] = True
        if self.inputs_updated[0] and self.inputs_updated[1]:
            self.execute()


class NodeSelector(dNodes.Node):
    def __init__(self, x=100, y=100):
        super().__init__(x, y)
        self.type = "Selector"
        self.index = 0
        self.sub_index = 0
        self.height = 60
        self.width = 100
        self.side_padding = 0

    def draw_body(self):
        PyImGui.push_item_width(PyImGui.get_content_region_avail()[0])
        self.index = PyImGui.combo(f"##NodeSelector{self.id}", self.index, ["Selector", "Triggers", "Game State", "Logic/Math", "Data", "Output"])
        PyImGui.pop_item_width()
        match self.index:
            case 1:
                self.sub_index = PyImGui.combo(f"##TriggerSelector{self.id}", self.sub_index, ["Select Below", "On Frame"])
            case 2:
                self.sub_index = PyImGui.combo(f"##TriggerGameState{self.id}", self.sub_index, ["Select Below", "Effect", "Energy", "Player Free", "Time Delta", "Target Info"])
            case 3:
                self.sub_index = PyImGui.combo(f"##LogicSelector{self.id}", self.sub_index, ["Select Below", "And", "Or", "Not", "Greater Than", "Operation"])
            case 4:
                self.sub_index = PyImGui.combo(f"##DataSelector{self.id}", self.sub_index,
                                               ["Select Below", "Number"])
            case 5:
                self.sub_index = PyImGui.combo(f"##DataSelector{self.id}", self.sub_index,
                                       ["Select Below", "UseSkill"])
            case _:
                pass

    def execute(self):
        match self.index:
            case 1:
                match self.sub_index:
                    case 1:
                        self.delete_me = True
                        n = NodeOnFrame(self.x, self.y)
                        cache.node_space.add_node(n)
                    case 3:
                        self.delete_me = True
                        n = NodeLogicAnd(self.x, self.y)
                        cache.node_space.add_node(n)
                    case _:
                        pass
            case 2:
                match self.sub_index:
                    case 1:
                        self.delete_me = True
                        n = NodeEffect(self.x, self.y)
                        cache.node_space.add_node(n)
                    case 2:
                        self.delete_me = True
                        n = NodeEnergy(self.x, self.y)
                        cache.node_space.add_node(n)
                    case 3:
                        self.delete_me = True
                        n = NodePlayerFree(self.x, self.y)
                        cache.node_space.add_node(n)
                    case 4:
                        self.delete_me = True
                        n = NodeFrameDelta(self.x, self.y)
                        cache.node_space.add_node(n)
                    case 5:
                        self.delete_me = True
                        n = NodeTargetData(self.x, self.y)
                        cache.node_space.add_node(n)
                    case _:
                        pass
            case 3:
                match self.sub_index:
                    case 1:
                        self.delete_me = True
                        n = NodeLogicAnd(self.x, self.y)
                        cache.node_space.add_node(n)
                    case 2:
                        self.delete_me = True
                        n = NodeLogicOr(self.x, self.y)
                        cache.node_space.add_node(n)
                    case 3:
                        self.delete_me = True
                        n = NodeLogicNot(self.x, self.y)
                        cache.node_space.add_node(n)
                    case 4:
                        self.delete_me = True
                        n = NodeLogicGreaterThan(self.x, self.y)
                        cache.node_space.add_node(n)
                    case 5:
                        self.delete_me = True
                        n = NodeMathOperation(self.x, self.y)
                        cache.node_space.add_node(n)
                    case _:
                        pass
            case 4:
                match self.sub_index:
                    case 1:
                        self.delete_me = True
                        n = NodeInputFloat(self.x, self.y)
                        cache.node_space.add_node(n)
                    case _:
                        pass
            case 5:
                match self.sub_index:
                    case 1:
                        self.delete_me = True
                        n = NodeUseSkill(self.x, self.y)
                        cache.node_space.add_node(n)
                    case _:
                        pass
            case _:
                pass
        return False

    def can_execute(self) -> bool:
        return True


cache.node_space.new_node_class = NodeSelector


def DrawGenericSkills():
    generic_skill_collapse = PyImGui.collapsing_header("GenericSkillUse", 4)
    PyImGui.same_line(PyImGui.get_content_region_avail()[0] - 20, -1)
    cache.generic_skill_use_checkbox = PyImGui.checkbox("##GenericSkillUseCheckbox", cache.generic_skill_use_checkbox)
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip("Disable" if cache.generic_skill_use_checkbox else "Enable")

    if generic_skill_collapse:
        cache.reset_generic_skill_on_mapload = PyImGui.checkbox("Reset on map load",
                                                                cache.reset_generic_skill_on_mapload)
        PyImGui.push_item_width(PyImGui.get_window_width() / 6)
        cache.generic_energy_buffer = PyImGui.slider_int("##genericenergybuffer", cache.generic_energy_buffer, 0, 50)
        PyImGui.pop_item_width()
        PyImGui.same_line(0, -1)
        PyImGui.text("Minimum energy left after a skill is used")

        box_spacing = 6
        PyImGui.push_style_color(PyImGui.ImGuiCol.CheckMark, (1, 1, 0.2, 1))
        for n in range(0, 4):
            hovertip = "Nulltip"
            label_text = "NullLabel"
            match n:
                case 0:
                    label_text = " Drop Skills"
                    hovertip = "Use these skills immediately after their effect ends"
                case 1:
                    label_text = " Maintain Skills"
                    hovertip = "Attempt to maintain these skills without allowing the effect to end"
                case 2:
                    label_text = " Spam Skills"
                    hovertip = "Use these skills whenever possible"
                case 3:
                    label_text = " Combat Toggle"
                    hovertip = "The skill use options will only trigger when near foes"

            for i in range(0, 8):
                curser_pos = PyImGui.get_cursor_pos()
                color_flip = False
                if cache.skill_array[n][i]:
                    color_flip = True
                    PyImGui.push_style_color(PyImGui.ImGuiCol.FrameBg, (0.1, 0.1, 0.8, 0.8))
                cache.skill_array[n][i] = PyImGui.checkbox(f"##genericskillusebox{n}_{i}", cache.skill_array[n][i])
                if color_flip:
                    PyImGui.pop_style_color(1)
                PyImGui.set_cursor_pos((curser_pos[0], curser_pos[1]))
                PyImGui.text(f" {i + 1} ")
                PyImGui.same_line(0, -1)
            else:
                PyImGui.text(label_text)
                if PyImGui.is_item_hovered():
                    PyImGui.set_tooltip(hovertip)
            PyImGui.set_cursor_pos((PyImGui.get_cursor_pos_x(), PyImGui.get_cursor_pos_y() + box_spacing))
        PyImGui.pop_style_color(2)
        for i in range(0, len(cache.combat_ranges)):
            if cache.combat_range_slider < cache.combat_ranges[i]:
                cache.combat_ranges_checkboxes[i] = False
            elif cache.combat_range_slider >= cache.combat_ranges[i]:
                cache.combat_ranges_checkboxes[i] = True
            temp = cache.combat_ranges_checkboxes[i]
            cache.combat_ranges_checkboxes[i] = PyImGui.checkbox(f"##combatrange{i}", cache.combat_ranges_checkboxes[i])
            if temp != cache.combat_ranges_checkboxes[i]:
                if temp:  # Checkbox turned off
                    for j in range(i, len(cache.combat_ranges_checkboxes)):
                        cache.combat_ranges_checkboxes[j] = False
                    cache.combat_range_slider = cache.combat_ranges[i]
                    cache.combat_range_index = i
                else:  # checkbox turned on
                    for j in range(0, i):
                        cache.combat_ranges_checkboxes[j] = True
                    cache.combat_range_slider = cache.combat_ranges[i]
            PyImGui.same_line(0, -1)
            PyImGui.text(f"{cache.combat_range_names[i]}")
            if i != 3:
                PyImGui.same_line(0, -1)
        else:
            PyImGui.text("")
            PyImGui.text(" Combat Ranges")
            if PyImGui.is_item_hovered():
                PyImGui.set_tooltip("Dictates how close foes must be to trigger combat skills")
            PyImGui.same_line(0, -1)
            if cache.combat:
                PyImGui.push_style_color(PyImGui.ImGuiCol.SliderGrab, (
                1, 0.5, 0.5, 1))  # ImGui::PushStyleColor(ImGuiCol_Text, sf::Color(255, 255, 255, 255));)
            else :
                PyImGui.push_style_color(PyImGui.ImGuiCol.SliderGrab, (
                    0, 0.5, 0.5, 1))  # ImGui::PushStyleColor(ImGuiCol_Text, sf::Color(255, 255, 255, 255));)
            cache.combat_range_slider = PyImGui.slider_int("##combatsliderRange", cache.combat_range_slider, 0,
                                                           cache.combat_ranges[len(cache.combat_ranges) - 1])
            PyImGui.pop_style_color(1)


def DrawRefrainMaintainer():
    section_header = PyImGui.collapsing_header("Refrain Maintainer", 4)
    PyImGui.same_line(PyImGui.get_content_region_avail()[0] - 20, -1)
    cache.refrainer_use_checkbox = PyImGui.checkbox("##RefrainerCheckbox", cache.refrainer_use_checkbox)
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip("Disable" if cache.refrainer_use_checkbox else "Enable")

    if section_header:
        PyImGui.text_wrapped("""This function will use "Help Me!" to maintain refrains intelligently. It will alternatively use "Dont Trip!" and "I am Unstoppable!" if both are present. If only "Don't Trip!" is available, it will require a recharge reduction such as an Essence of Celerity to work.""")
        cache.refrain_buffer = PyImGui.slider_float("Grace buffer", cache.refrain_buffer, 0, 2)
        if PyImGui.is_item_hovered():
            PyImGui.set_tooltip("The time in seconds that a refrain should have remaining when the shout ends.\nValues lower than ping will result in dropped refrains.")


def DrawAuraOfTheAssassin():
    section_header = PyImGui.collapsing_header("Aura of the Assassin", 4)
    PyImGui.same_line(PyImGui.get_content_region_avail()[0] - 20, -1)
    cache.aota_checkbox = PyImGui.checkbox("##AotaCheckbox", cache.aota_checkbox)
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip("Disable" if cache.aota_checkbox else "Enable")

    if section_header:
        PyImGui.text("NOT COMPLETE: IN DEV") #todo get rid of this
        PyImGui.text_wrapped(
            """This function will use Assassin's Promise and "Finish Him!" at the set health threshold to instantly kill any target within earshot that drops to low enough health.""")
        PyImGui.slider_int("Health Percent", cache.aota_threshold, 0, 100)
        if PyImGui.is_item_hovered():
            PyImGui.set_tooltip(
                "The health percent that Aota will scan for enemies to reach before casting AP.")


def DrawQuickAttack():
    section_header = PyImGui.collapsing_header("Quick Attack", 4)
    PyImGui.same_line(PyImGui.get_content_region_avail()[0] - 20, -1)
    cache.qa_checkbox = PyImGui.checkbox("##QACheckbox", cache.qa_checkbox)
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip("Disable" if cache.qa_checkbox else "Enable")

    if section_header:
        PyImGui.text("NOT COMPLETE: IN DEV") #todo get rid of this
        PyImGui.text_wrapped(
            """This function will cancel attacks as soon as they complete the damage phase and queue follow up attack skills to increase effective attack speed.""")


def DrawSmartCast():
    global cache

    section_header = PyImGui.collapsing_header("SmartCast", 4)
    PyImGui.same_line(PyImGui.get_content_region_avail()[0] - 20, -1)
    cache.sc_checkbox = PyImGui.checkbox("##SCCheckbox", cache.sc_checkbox)
    if PyImGui.is_item_hovered():
        PyImGui.set_tooltip("Disable" if cache.sc_checkbox else "Enable")

    if section_header:
        PyImGui.text("NOT COMPLETE: IN DEV")  # todo get rid of this
        cache.node_space.draw_space()


def use_smartcast(now):
    cache.node_space.execute_graph()


def draw_widget(cached_data):
    global window_x, window_y, window_collapsed, first_run

    # Window geometry delegated to ImGui native persistence

    is_window_opened = PyImGui.begin(MODULE_NAME, 0)

    if is_window_opened:
        global cache

        # Styles for the Headers
        PyImGui.push_style_color(PyImGui.ImGuiCol.Header, (
        1, 0.1, 0.1, 0.5))  # ImGui::PushStyleColor(ImGuiCol_Header, sf::Color(0, 0, 0, 0));
        PyImGui.push_style_color(PyImGui.ImGuiCol.Border, (
        0.1, 0.1, 0.2, 1))  # ImGui::PushStyleColor(ImGuiCol_Border, sf::Color(255, 255, 255, 255));
        PyImGui.push_style_color(PyImGui.ImGuiCol.Text, (
        1, 1, 1, 1))  # ImGui::PushStyleColor(ImGuiCol_Text, sf::Color(255, 255, 255, 255));
        # ImGui::PushStyleVar(ImGuiStyleVar_FrameBorderSize, 1);
        DrawGenericSkills()
        DrawRefrainMaintainer()
        DrawSmartCast()
        if cache.dev_mode:
            DrawAuraOfTheAssassin()
            DrawQuickAttack()
        PyImGui.pop_style_color(3)  # ImGui::PopStyleColor(3);
        # PyImGui.pop_style_var() # ImGui::PopStyleVar();

    PyImGui.end()
    # Window geometry delegated to ImGui native persistence


def UseGenericSkills(energy, player_id, now):
    global cache
    player_x, player_y = Agent.GetXY(player_id)
    nearest_foe_id = Routines.Agents.GetNearestEnemy()
    nearest_distance = 5000 * 5000
    square_dis = cache.combat_range_slider * cache.combat_range_slider
    if nearest_foe_id:
        foe_x, foe_y = Agent.GetXY(nearest_foe_id)
        nearest_distance = (player_x - foe_x) ** 2 + (player_y - foe_y) ** 2
    cache.combat = (nearest_distance < square_dis)
    # Console.Log("",f"{cache.combat} cache result")
    for n in range(0, 3):
        for i in range(1, 9):
            if not cache.skill_array[n][i - 1]: continue
            if cache.combat_skill[i - 1] and not cache.combat: continue
            if not Routines.Checks.Skills.IsSkillSlotReady(i): continue
            skill_id = SkillBar.GetSkillData(i).id.id
            skill_data : PySkill.Skill = PySkill.Skill(skill_id)
            skill_instance: PySkillbar.SkillbarSkill = SkillBar.GetSkillData(i)
            if Skill.Data.GetEnergyCost(skill_id) + cache.generic_energy_buffer > energy: continue
            # Console.Log("", f"Skill adr {skill_instance.adrenaline}, adr_a {skill_instance.adrenaline_b}")
            if skill_instance.adrenaline_a < skill_data.adrenaline != 0: continue

            effect = Effects.GetEffectTimeRemaining(player_id, skill_id)
            effect_valid = False
            if n == 0 and effect == 0: effect_valid = True
            if n == 1 and effect / 1000.0 < skill_data.activation + cache.generic_skill_use_buffer: effect_valid = True
            if n == 2: effect_valid = True
            if effect_valid:
                cast_delay = skill_data.activation + skill_data.aftercast
                if cast_delay > 0:
                    cache.busy_timer = cast_delay + cache.ping_buffer
                else:
                    cache.busy_timer = cache.ezcast_cast_minimum_timer
                SkillBar.UseSkill(i, Player.GetTargetID())
                return True
    return False


def MaintainRefrains(player_id, now):
    # 1. Create a map of Skill ID -> Effect Object
    # This replaces the linear search loop and all the 'next()' calls
    effects = Effects.GetEffects(player_id)
    effect_map = {eff.skill_id: eff for eff in effects}

    # 2. Define the IDs we care about (Best practice: cache these constants elsewhere)
    HELP_ME_ID = Skill.GetID("Help_Me")
    R_HEROIC = Skill.GetID("Heroic_Refrain")
    R_BLADETURN = Skill.GetID("Bladeturn_Refrain")
    R_AGGRESSIVE = Skill.GetID("Aggressive_Refrain")
    R_BURNING = Skill.GetID("Burning_Refrain")
    R_HASTY = Skill.GetID("Hasty_Refrain")
    R_MENDING = Skill.GetID("Mending_Refrain")

    DT_ID = Skill.GetID("Dont_Trip")
    IAU_ID = Skill.GetID("I_Am_Unstoppable")

    # Check if "Help Me!" is already active to prevent over-casting
    if HELP_ME_ID in effect_map:
        return False

    # 3. Collect active refrains using the map
    refrain_ids = [R_HEROIC, R_BLADETURN, R_AGGRESSIVE, R_BURNING, R_HASTY, R_MENDING]
    active_refrains = [effect_map[rid] for rid in refrain_ids if rid in effect_map]

    if not active_refrains:
        return False

    # 4. Calculate the most urgent refrain (lowest time remaining)
    lowest_dura = min(active_refrains, key=lambda eff: eff.time_remaining)
    lowest_dur_sec = lowest_dura.time_remaining / 1000.0

    # 5. Logic for "Help Me!" (The primary maintainer)
    help_me_slot = SkillBar.GetSlotBySkillID(HELP_ME_ID)
    if help_me_slot != 0 and Routines.Checks.Skills.IsSkillSlotReady(help_me_slot):
        # Dynamic duration calculation based on Command attribute
        help_me_skill = PySkill.Skill(HELP_ME_ID)
        attributes = Agent.GetAttributes(player_id)
        command_attr = next((attr for attr in attributes if attr.name == "Command"), None)

        if command_attr:
            # Scaled duration: base + (growth * level)
            h_dur = help_me_skill.duration_0pts + ((help_me_skill.duration_15pts - help_me_skill.duration_0pts) / 15) * command_attr.level
        else:
            h_dur = help_me_skill.duration_0pts

        if lowest_dur_sec > h_dur > (lowest_dur_sec - cache.refrain_buffer):
            cache.busy_timer = cache.ezcast_cast_minimum_timer
            SkillBar.UseSkill(help_me_slot, 0)
            return True

    # 6. Logic for "Don't Trip!" and "I Am Unstoppable!"
    dt_slot = SkillBar.GetSlotBySkillID(DT_ID)
    iau_slot = SkillBar.GetSlotBySkillID(IAU_ID)

    # Determine Don't Trip duration based on Deldrimor title
    deld = Player.GetTitle(TitleID.Deldrimor)
    dt_dur = {0:3, 1:3, 2:4, 3:4}.get(deld.current_title_tier_index if deld else -1, 5)

    # Determine IAU duration based on Norn title
    norn = Player.GetTitle(TitleID.Norn)
    iau_dur = {0:16, 1:17, 2:18, 3:18, 4:19}.get(norn.current_title_tier_index if norn else -1, 20)

    if dt_slot != 0 and DT_ID not in effect_map and Routines.Checks.Skills.IsSkillSlotReady(dt_slot):
        if lowest_dur_sec > dt_dur > (lowest_dur_sec - cache.refrain_buffer):
            cache.busy_timer = cache.ezcast_cast_minimum_timer
            SkillBar.UseSkill(dt_slot, 0)
            return True

    if iau_slot != 0 and IAU_ID not in effect_map and Routines.Checks.Skills.IsSkillSlotReady(iau_slot):
        # IAU logic depends on Don't Trip being active
        dt_effect = effect_map.get(DT_ID)
        if dt_effect:
            # Base duration of shortest refrain + remaining time of Don't Trip
            # Note: Original code uses base_durations[0]. We use lowest_dura.duration
            combined_dur = lowest_dura.duration + (dt_effect.time_remaining / 1000.0)
            if combined_dur > iau_dur > (combined_dur - cache.refrain_buffer):
                cache.busy_timer = cache.ezcast_cast_minimum_timer
                SkillBar.UseSkill(iau_slot, 0)
                return True

    return False


def AuraOfTheAssassin(energy, player_id, now):
    player_x, player_y = Agent.GetXY(player_id)
    foes = Routines.Agents.GetFilteredEnemyArray(player_x, player_y, 1000)
    found = False
    for agent_id in foes:
        agent_hp = Agent.GetHealth(agent_id)
        if agent_hp < cache.aota_threshold / 100.0:
            found = True
            break
    if found:
        ap_slot = SkillBar.GetSlotBySkillID(Skill.GetID("Assassins_Promise"))
        fh_slot = SkillBar.GetSlotBySkillID(Skill.GetID("Finish_Him"))
        if ap_slot != 0 and fh_slot != 0 and energy > 15:
            # SkillBar.UseSkill(, agent.id)
            #TODO finish this
            Console.Log("","Found a target to finish. This function is incomplete")
            cache.busy_timer = 1
            return True
    return False

def QuickAttack(energy, player_id, now, delta):
    global cache
    if Agent.IsAttacking(player_id):
        if not cache.qa_attack_detect:
            cache.qa_attack_detect = True
            weapon_speed = Agent.GetWeaponAttackSpeed(player_id)
            speed_mod = Agent.GetAttackSpeedModifier(player_id)
            cache.qa_attack_time = weapon_speed * speed_mod * cache.qa_percent_cancel
        else:
            cache.qa_attack_time -= delta
            if cache.qa_attack_time < 0:
                cache.qa_attack_detect = False
                Keystroke.PressAndRelease(27)
                Keystroke.PressAndRelease(83)
                # Routines.Yield.Keybinds.CancelAction()
                Console.Log("",f"Tried to cancel {cache.qa_attack_time}")

def Update():
    global cache
    now = time.time()
    delta = now - cache.previous_time
    cache.previous_time = now
    cache.busy_timer -= delta
    if cache.busy_timer > 0:
        return
    cache.player_id = Player.GetAgentID()
    # player_ag : AgentStruct = Agent.GetAgentByID(player_id)
    cache.e_percent = Agent.GetEnergy(cache.player_id)
    cache.energy = cache.e_percent * Agent.GetMaxEnergy(cache.player_id)
    cache.max_energy = Agent.GetMaxEnergy(cache.player_id)
    cache.target_id = Player.GetTargetID()
    if cache.generic_skill_use_checkbox:
        if UseGenericSkills(cache.energy, cache.player_id, now): return
    # TODO autoritlord
    if cache.qa_checkbox:
        if QuickAttack(cache.energy, cache.player_id, now, delta): return
    if cache.refrainer_use_checkbox:
        if MaintainRefrains(cache.player_id, now): return
    if cache.aota_checkbox:
        if AuraOfTheAssassin(cache.energy, cache.player_id, now): return
    if cache.sc_checkbox:
        use_smartcast(now)
    # TODO AutoFinishHim


def main():
    global cached_data
    try:
        if not Routines.Checks.Map.MapValid():
            return

        cached_data.Update()
        if Routines.Checks.Map.IsMapReady() and Routines.Checks.Party.IsPartyLoaded():
            draw_widget(cached_data)
            Update()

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


if __name__ == "__main__":
    main()
