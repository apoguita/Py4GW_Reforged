# Sadi's Benediction BT - Forum Highlands green staff farm (multibox).
#
# Kills Commander Sadi-Belai's group for a shot at Sadi's Benediction, the
# unique green staff. This is the SAME monk boss the elite-capture bot uses
# to cap Zealous Benediction, so the route below IS that proven capture path
# (EliteSkillsCapture.ZealousBenediction), walked in reverse intent:
#   Tihark Orchard (428) -> exit north -> Forum Highlands (399) ->
#   fight down to the boss group at the south choke -> loot -> resign -> loop.
# The wiki's own strategy note calls the south group near Commander
# Sadi-Belai a "Do Not Touch" pull - for everyone else. It is the farm.
#
# Normal Mode on purpose: green weapon farms run NM (see the sibling
# Green_Unique files, which are overwhelmingly SetHardMode(False)). Hard Mode
# is the Elite Tome farm family, not this one.
from __future__ import annotations

from collections.abc import Callable
import os

import PyImGui
import PySystem

from Py4GWCoreLib import ImGui, Listeners
from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Sources.ApoSource.ApoBottingLib import wrappers as BT
from Sources.ApoSource.ApoBottingLib.green_weapon_farm import (
    create_item_counter,
    draw_item_counts,
    prepare_multibox_party,
)

MODULE_NAME = "Sadi's Benediction BT"
MODULE_ICON = "Assets\\Textures\\Module_Icons\\Sadi's_Benediction.png"
ROUTINE_NAME = "SadisBenedictionSequence"

BOT_NAME = "Sadi's Benediction Farm"
BOT_TEXTURE = os.path.join(PySystem.Console.get_projects_path(), MODULE_ICON)

# Map id, not name: the catalog stores this as "Tihark Orchard outpost", so
# GetMapIDByName("Tihark Orchard") silently resolved to 0 - which made
# Resign's WaitForMapLoad wait for map 0 forever, fail, and re-fire resign
# in town. The id is stable; use it.
OUTPOST_TO_TRAVEL = 428  # Tihark Orchard outpost
FORUM_HIGHLANDS_MAP_ID = 399

# Inventory item model id for Sadi's Benediction (the green staff drop), as
# provided by the operator. Keys the same party-wide counter the Asterius
# Scythe BT uses for its scythe.
SADI_STAFF_ITEM_MODEL_ID = 19419
STAFF_COUNT_BLACKBOARD_KEY = "sadi_staff_count"
STAFF_PER_ACCOUNT_BLACKBOARD_KEY = "sadi_staff_per_account"

# Set to False to disable headless Hero AI and use the Hero AI widget directly.
# This makes manual operations like resigning easier since accounts won't fight
# for control. Set to True for full BottingTree automation.
USE_HEADLESS_HERO_AI = False

# Tihark Orchard -> Forum Highlands exit, same coords the capture bot uses.
EXIT_TO_FARM: tuple[float, float] = (-3.0, 12656.0)

# Forum Highlands killing route, lifted verbatim from the capture bot's walk.
# The last point IS Commander Sadi-Belai's group - VanquishNode's final clear
# happens right on top of the boss.
TRAVEL_PATH: list[tuple[float, float]] = [
    (-6079, 4930),
    (-7671, -3974),
    (-8311, -8169),
    (3971, -12376),
]

LOOT_SETTLE_MS = 10_000
POST_OUTPOST_SETTLE_MS = 10_000
MULTIBOX_PARTY_TIMEOUT_MS = 30_000
MULTIBOX_TRAVEL_TIMEOUT_MS = 60_000

botting_tree: BottingTree | None = None


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    return [
        ("Prepare For Farm", _step_prepare_for_farm),
        ("Prepare Multibox Party", _step_prepare_multibox_party),
        ("Exit To Farm", _step_exit_to_farm),
        ("Wait For Farm Map", _step_wait_for_farm_map),
        ("Kill Route", _step_kill_route),
        ("Resign", _step_resign),
        ("Back On Outpost", _step_back_on_outpost),
    ]


def ensure_botting_tree() -> BottingTree:
    global botting_tree

    if botting_tree is None:
        Listeners.AutoReturnOnDefeat.Enable()
        botting_tree = BottingTree.Create(
            f"{BOT_NAME} BT",
            main_routine=get_execution_steps(),
            routine_name=ROUTINE_NAME,
            repeat=True,
            pause_on_combat=True,
            multi_account=True,
            auto_loot=True,
            isolation_enabled=False,
            activate_widget_list=["HeroAI"] if not USE_HEADLESS_HERO_AI else None,
            configure_fn=lambda tree: (
                tree.Config.ConfigureUpkeep(
                    looting_enabled=True,
                    resurrection_scroll=True,
                    auto_inventory_handler_enabled=True,
                    consumable_upkeeps=(),
                    heroai_state_logging=False,
                    enable_party_wipe_recovery=True,
                ),
                tree.AddServiceTree(
                    "Staff Counter",
                    BehaviorTree(BehaviorTree.ActionNode(name="StaffCounter", action_fn=_staff_counter_tick)),
                ),
            ),
        )
        # Set headless Hero AI state after creation to avoid type stub issues
        # type: ignore[attr-defined] - Core library type stub mismatch: protocol uses literal types that don't match implementation
        botting_tree.SetHeadlessHeroAIEnabled(USE_HEADLESS_HERO_AI, reset_runtime=True)  # type: ignore[attr-defined]

    return botting_tree


_staff_counter_tick = create_item_counter(
    SADI_STAFF_ITEM_MODEL_ID, STAFF_COUNT_BLACKBOARD_KEY, STAFF_PER_ACCOUNT_BLACKBOARD_KEY, MODULE_NAME
)


def _prepare_standard_party() -> BehaviorTree:
    return prepare_multibox_party(ensure_botting_tree(), "sadi_party", USE_HEADLESS_HERO_AI)


# Each step below builds lazily at planner time so ``_aggressive``
# can reach the already-created tree. Building them eagerly inside the
# step list would recurse through ``ensure_botting_tree``.
def _step_prepare_for_farm() -> BehaviorTree:
    return BT.Sequence(
        "Prepare For Farm",
        map_id_or_name=OUTPOST_TO_TRAVEL,
        hard_mode=False,
        children=[
            BT.SetHardMode(False),
        ],
    )


def _step_prepare_multibox_party() -> BehaviorTree:
    return _prepare_standard_party()


def _step_exit_to_farm() -> BehaviorTree:
    return BT.MoveAndExitMap(EXIT_TO_FARM, target_map_id=FORUM_HIGHLANDS_MAP_ID)


def _step_wait_for_farm_map() -> BehaviorTree:
    return BT.Sequence(
        "Wait For Farm Map",
        children=[
            BT.WaitForMapLoad(FORUM_HIGHLANDS_MAP_ID, timeout_ms=30_000),
            BT.Wait(4000),
        ],
    )


def _step_kill_route() -> BehaviorTree:
    # Sadi is a stationary boss at a fixed position, unlike Asterius who walks
    # a patrol path. VanquishNode's final waypoint IS her group, so the route
    # clear kills her outright - no separate spot-and-wait confirmation needed
    # (that wait would poll for a live boss already dead and stall the run).
    return BT.Sequence(
        "Kill Route",
        children=[
            BT.VanquishNode(TRAVEL_PATH),
            BT.Wait(LOOT_SETTLE_MS),
        ],
    )


def _step_resign() -> BehaviorTree:
    return BT.Resign(wait_for_map_load=True, target_map_id=OUTPOST_TO_TRAVEL, multi_account=True)


def _step_back_on_outpost() -> BehaviorTree:
    return BT.Sequence(
        "Back On Outpost",
        children=[
            BT.WaitUntilOnOutpost(timeout_ms=30_000),
            BT.Wait(POST_OUTPOST_SETTLE_MS),
        ],
    )


def _get_tree() -> BottingTree:
    """Compatibility alias for the lazily built shared controller."""
    return ensure_botting_tree()


def configure() -> None:
    return None


def _draw_staff_stats_tab() -> None:
    """Draw staff collection statistics in a dedicated tab."""
    PyImGui.text_colored("Sadi's Benediction Farm Statistics", (1.0, 200 / 255, 100 / 255, 1.0))
    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.spacing()

    draw_item_counts(botting_tree, STAFF_COUNT_BLACKBOARD_KEY, STAFF_PER_ACCOUNT_BLACKBOARD_KEY, "Staves")

    PyImGui.text_colored("Configuration:", (200 / 255, 200 / 255, 200 / 255, 1.0))
    headless_status = "ENABLED" if USE_HEADLESS_HERO_AI else "DISABLED"
    PyImGui.bullet_text(f"Headless Hero AI: {headless_status}")
    if not USE_HEADLESS_HERO_AI:
        PyImGui.bullet_text("  - Uses Hero AI widget directly (easier manual control)")
        PyImGui.bullet_text("  - Edit USE_HEADLESS_HERO_AI at the top of the file to enable")

    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.text_colored("Requirements:", (200 / 255, 200 / 255, 200 / 255, 1.0))
    PyImGui.bullet_text("- 6-8 well-geared player accounts")
    PyImGui.bullet_text("- Launch the script on the party leader only")
    PyImGui.bullet_text("- No heroes or henchmen (lowers green drop rates)")
    PyImGui.bullet_text("- Normal Mode (better green drop rates)")

    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.text_colored("Credits:", (200 / 255, 200 / 255, 200 / 255, 1.0))
    PyImGui.bullet_text("Route from the Zealous Benediction capture bot")
    PyImGui.bullet_text("BT conversion and staff counter by Kendor")


def tooltip() -> None:
    PyImGui.begin_tooltip()

    title_color = (1.0, 200 / 255, 100 / 255, 1.0)
    ImGui.push_font("Regular", 20)
    PyImGui.text_colored("Sadi's Benediction Farmer BT", title_color)
    ImGui.pop_font()
    PyImGui.spacing()
    PyImGui.separator()

    PyImGui.text("multi-account bot to farm Sadi's Benediction (green staff)")
    PyImGui.spacing()
    PyImGui.bullet_text("See the 'Staff Stats' tab for collection statistics")
    PyImGui.bullet_text("Boss: Commander Sadi-Belai, Forum Highlands")
    PyImGui.bullet_text("Route shared with the Zealous Benediction capture bot")
    PyImGui.spacing()
    PyImGui.bullet_text("Requirements:")
    PyImGui.bullet_text("- 6-8 well-geared player accounts")
    PyImGui.bullet_text("- Launch the script on the party leader only")
    PyImGui.bullet_text("- No heroes or henchmen (lowers green drop rates)")
    PyImGui.bullet_text("- Normal Mode (better green drop rates)")

    PyImGui.end_tooltip()


def main() -> None:
    tree = _get_tree()
    tree.tick()
    tree.UI.draw_window(
        icon_path=BOT_TEXTURE,
        extra_tabs=[("Staff Stats", _draw_staff_stats_tab)],
    )


__all__ = ["main", "configure", "tooltip"]
