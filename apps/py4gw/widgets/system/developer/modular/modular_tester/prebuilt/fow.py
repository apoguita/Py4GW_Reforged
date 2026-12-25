"""BT-native FoW prebuilt runner."""
from __future__ import annotations

from py4gw.engine.bot_building.modular import BTRecipeRunner
from py4gw.engine.bot_building.modular import RecipeSpec

FOW_QUEST_ORDER: list[tuple[str, str]] = [
    ("tower_of_courage", "Tower Of Courage"),
    ("eternal_forgemaster", "Eternal Forgemaster"),
    ("defend_the_temple", "Defend The Temple"),
    ("restore_the_temple", "Restore The Temple"),
    ("khobay", "Khobay"),
    ("tower_of_strength", "Tower Of Strength"),
    ("slaves_of_menzies", "Slaves Of Menzies"),
    ("army_of_darkness", "Army Of Darkness"),
    ("wailing_lord", "Wailing Lord"),
    ("gift_of_griffons", "Gift Of Griffons"),
    ("reward_time", "Reward Time"),
]

def build_fow_specs() -> list[RecipeSpec]:
    """The FoW quest chain as runner specs, in order."""
    return [RecipeSpec(kind="quest", key=f"FoW/{key}", title=title) for key, title in FOW_QUEST_ORDER]


def create_modular_fow_bot(*, debug_hook=None) -> BTRecipeRunner:
    if debug_hook is not None:
        debug_hook("FoW BT runner initialized.")
    return BTRecipeRunner(
        name="ModularFow",
        specs=build_fow_specs(),
        loop=True,
        debug_hook=debug_hook,
    )
