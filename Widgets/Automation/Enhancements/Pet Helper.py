from Py4GWCoreLib import Color
from Py4GWCoreLib import ImGui
from Py4GWCoreLib import Map
from Py4GWCoreLib import PetBehavior
from Py4GWCoreLib import Routines
from Py4GWCoreLib.FrameTree import Frame, FrameId
from Py4GWCoreLib.HeroesAndPets import HeroesAndPets, Pets
import PyImGui

MODULE_NAME = "Pet Helper"
MODULE_ICON = "Assets\\Textures\\Module_Icons\\Pet Helper.png"

# The pet logic and its on/off setting live in the library (Py4GWCoreLib.HeroesAndPets);
# this widget runs it each frame and draws the on/off button on the game's pet window.


def DrawWindow(left: float, top: float) -> None:
    settings = HeroesAndPets.settings()
    active = settings.pet_target_sync_enabled
    caption = "Helper ON" if active else "Helper OFF"
    caption_color = Color(0, 255, 0, 255) if active and Pets.pet_behavior != PetBehavior.Heel else Color(243, 230, 0, 255) if active and Pets.pet_behavior == PetBehavior.Heel else Color(255, 0, 0, 255)
    if ImGui.floating_button(caption=caption, x=left+75, y=top+3, width=90, height=30, color=caption_color):
        settings.pet_target_sync_enabled = not active
        settings.save_if_changed()


def tooltip():
    PyImGui.begin_tooltip()

    # Title
    title_color = Color(255, 200, 100, 255)
    ImGui.push_font("Regular", 20)
    PyImGui.text_colored("Pet Helper", title_color.to_tuple_normalized())
    ImGui.pop_font()
    PyImGui.spacing()
    PyImGui.separator()

    # Description
    PyImGui.text("An automation utility for Ranger pets that synchronizes")
    PyImGui.text("pet behaviors with the player or party leader's actions.")
    PyImGui.text("Ensures pets are always engaging the correct tactical targets.")
    PyImGui.spacing()

    # Features
    PyImGui.text_colored("Features:", title_color.to_tuple_normalized())
    PyImGui.bullet_text("Auto-Targeting: Automatically commands pets to attack the party's current target")
    PyImGui.bullet_text("Behavior Sync: Switches pet states between 'Guard' and 'Fight' dynamically")
    PyImGui.bullet_text("UI Integration: Monitors the game's internal Pet Window for real-time status")
    PyImGui.bullet_text("Throttled Execution: Prevents command spamming through smart update timers")

    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.spacing()

    # Credits
    PyImGui.text_colored("Credits:", title_color.to_tuple_normalized())
    PyImGui.bullet_text("Developed by Zilvereyes")
    PyImGui.bullet_text("Contributors: Apo")

    PyImGui.end_tooltip()
    


def draw():
    HeroesAndPets.update_pets()

    if not Routines.Checks.Map.MapValid() or not Map.IsExplorable():
        return
    if Pets.pet_id == 0:
        return

    title_frame = Frame(FrameId.PartyFormation.Explorable.C0.C0.PetsHeader.Title)
    if title_frame.exists and title_frame.is_usable:
        left, top, _right, _bottom = title_frame.coords()
        DrawWindow(left, top)


if __name__ == "__main__":
    draw()
