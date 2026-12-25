"""The pet helper's ON/OFF button over the game's pet window, as Pet Helper drew it."""

from py4gw.engine.basics.Color import Color
from py4gw.engine.basics.ui.imgui.wrapper import ImGui
from py4gw.engine.game.frame_tree.frame import Frame
from py4gw.engine.game.frame_tree.frame_ids import FrameId
from py4gw.engine.game.Map import Map
from py4gw.engine.game_data.hero_enums import PetBehavior
from py4gw.engine.systems.game_checks.Checks import Checks
from py4gw.engine.systems.system_settings.heroes_and_pets.heroes_and_pets import HeroesAndPets
from py4gw.engine.systems.system_settings.heroes_and_pets.pets import Pets


def _draw_button(left: float, top: float) -> None:
    settings = HeroesAndPets.settings()
    active = settings.pet_target_sync_enabled
    caption = "Helper ON" if active else "Helper OFF"
    caption_color = Color(0, 255, 0, 255) if active and Pets.pet_behavior != PetBehavior.Heel else Color(243, 230, 0, 255) if active and Pets.pet_behavior == PetBehavior.Heel else Color(255, 0, 0, 255)
    if ImGui.floating_button(caption=caption, x=left+75, y=top+3, width=90, height=30, color=caption_color):
        settings.pet_target_sync_enabled = not active
        settings.save_if_changed()


def draw_pet_button() -> None:
    if not Checks.Map.MapValid() or not Map.IsExplorable():
        return
    if Pets.pet_id == 0:
        return

    title_frame = Frame(FrameId.PartyFormation.Explorable.C0.C0.PetsHeader.Title)
    if title_frame.exists and title_frame.is_usable:
        left, top, _right, _bottom = title_frame.coords()
        _draw_button(left, top)
