# Asterius Scythe BT - Varajar Fells green weapon farm (multibox).
#
# Behaviour Tree conversion of "Asterius Scythe.py" by Kendor. The legacy Botting/FSM
# version remains alongside this file during migration; behavior is intended to
# match it:
#   Olafstead -> Varajar Fells -> kill route -> wait for Asterius -> loot ->
#   resign -> back to outpost -> loop.
#
# Normal Mode on purpose: green weapon farms run NM (see the sibling
# Green_Unique files, which are overwhelmingly SetHardMode(False)). Hard Mode
# is the Elite Tome farm family, not this one.
from __future__ import annotations

from collections.abc import Callable
import os
import time
from typing import cast

import PyImGui
import PySystem

from Py4GWCoreLib import Agent, AgentArray, ImGui, Listeners, Map, Player
from Py4GWCoreLib.BottingTree import BottingTree
from Py4GWCoreLib.enums_src.GameData_enums import Range
from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
from Sources.ApoSource.ApoBottingLib import wrappers as BT
from Sources.ApoSource.ApoBottingLib.green_weapon_farm import (
    BlackboardOwner,
    create_item_counter,
    draw_item_counts,
    prepare_multibox_party,
)

MODULE_NAME = "Asterius Scythe BT (Kendor)"
MODULE_ICON = "Assets\\Textures\\Module_Icons\\Asterius' Scythe.png"
ROUTINE_NAME = "AsteriusScytheSequence"

BOT_NAME = "Asterius Scythe Farm"
TEXTURE = os.path.join(
    PySystem.Console.get_projects_path(), "Bots", "marks_coding_corner", "textures", "asterius_scythe.png"
)

OUTPOST_TO_TRAVEL = Map.GetMapIDByName("Olafstead")
VARAJAR_FELLS_MAP_ID = 553
ASTERIUS_MODEL_ID = 6509  # Enemy/boss model id (Asterius the Mighty) for Agent.GetModelID checks
ASTERIUS_SCYTHE_ITEM_MODEL_ID = 26956  # Inventory item model id for Asterius' Scythe (the drop)
SCYTHE_COUNT_BLACKBOARD_KEY = "asterius_scythe_count"
SCYTHE_PER_ACCOUNT_BLACKBOARD_KEY = "asterius_scythe_per_account"

# Set to False to disable headless Hero AI and use the Hero AI widget directly.
# This makes manual operations like resigning easier since accounts won't fight
# for control. Set to True for full BottingTree automation.
USE_HEADLESS_HERO_AI = False

# Exit coords in Olafstead -> Varajar Fells.
EXIT_TO_FARM: tuple[float, float] = (-2166.0, 861.0)

TRAVEL_PATH: list[tuple[float, float]] = [
    (-3357, -741),
    (-2572, -3393),
    (-5767, -4300),
    (-8149, -2815),
    (-9563, -2276),
    (-12105, -868),
    (-15445, -4605),
]

# Legacy bot polled a 1s condition and bailed after 180 polls (~3 min) waiting
# for Asterius to show. Keep that budget explicit here.
ASTERIUS_WAIT_TIMEOUT_MS = 180_000
LOOT_SETTLE_MS = 10_000
POST_OUTPOST_SETTLE_MS = 10_000
MULTIBOX_PARTY_TIMEOUT_MS = 30_000
MULTIBOX_TRAVEL_TIMEOUT_MS = 60_000
_ASTERIUS_RADIUS = Range.SafeCompass.value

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


def _find_asterius() -> int:
    """Find the boss in compass range using typed agent queries."""
    try:
        px, py = Player.GetXY()
        for agent_id in AgentArray.GetEnemyArray():
            if agent_id == Player.GetAgentID():
                continue
            ax, ay = Agent.GetXY(agent_id)
            if (ax - px) ** 2 + (ay - py) ** 2 <= _ASTERIUS_RADIUS**2:
                if Agent.GetModelID(agent_id) == ASTERIUS_MODEL_ID:
                    return agent_id
    except Exception as exc:
        PySystem.Console.Log(MODULE_NAME, f"Boss lookup failed: {exc}", PySystem.Console.MessageType.Warning)
    return 0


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
                    "Scythe Counter",
                    BehaviorTree(BehaviorTree.ActionNode(name="ScytheCounter", action_fn=_scythe_counter_tick)),
                ),
            ),
        )
        # Set headless Hero AI state after creation to avoid type stub issues
        # type: ignore[attr-defined] - Core library type stub mismatch: protocol uses literal types that don't match implementation
        botting_tree.SetHeadlessHeroAIEnabled(USE_HEADLESS_HERO_AI, reset_runtime=True)  # type: ignore[attr-defined]

    return botting_tree


_scythe_counter_tick = create_item_counter(
    ASTERIUS_SCYTHE_ITEM_MODEL_ID, SCYTHE_COUNT_BLACKBOARD_KEY, SCYTHE_PER_ACCOUNT_BLACKBOARD_KEY, MODULE_NAME
)


def _asterius_wait_tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
    board = cast(BlackboardOwner, node).blackboard
    now_ms = int(time.monotonic() * 1000.0)
    started_ms = int(board.get("asterius_wait_started_ms", 0) or 0)
    if not started_ms:
        started_ms = now_ms
        board["asterius_wait_started_ms"] = started_ms
    if now_ms - started_ms >= ASTERIUS_WAIT_TIMEOUT_MS:
        PySystem.Console.Log(
            MODULE_NAME, "Asterius wait timed out; continuing to resign.", PySystem.Console.MessageType.Warning
        )
        board.pop("asterius_agent_id", None)
        board.pop("asterius_wait_started_ms", None)
        return BehaviorTree.NodeState.SUCCESS

    seen_agent = int(board.get("asterius_agent_id", 0) or 0)
    if not seen_agent:
        found = _find_asterius()
        if found:
            board["asterius_agent_id"] = found
            PySystem.Console.Log(MODULE_NAME, f"Asterius spotted (agent {found}).", PySystem.Console.MessageType.Info)
        return BehaviorTree.NodeState.RUNNING

    if not Agent.IsValid(seen_agent):
        board.pop("asterius_agent_id", None)
        return BehaviorTree.NodeState.RUNNING
    if Agent.IsDead(seen_agent):
        PySystem.Console.Log(MODULE_NAME, "Asterius killed.", PySystem.Console.MessageType.Info)
        board.pop("asterius_agent_id", None)
        board.pop("asterius_wait_started_ms", None)
        return BehaviorTree.NodeState.SUCCESS
    return BehaviorTree.NodeState.RUNNING


def _prepare_standard_party() -> BehaviorTree:
    return prepare_multibox_party(ensure_botting_tree(), "asterius_party", USE_HEADLESS_HERO_AI)


def _wait_for_asterius_dead() -> BehaviorTree:
    """Succeed once Asterius has been seen and dies, or on timeout."""
    return BehaviorTree(BehaviorTree.ActionNode(name="WaitForAsterius", action_fn=_asterius_wait_tick))


# Each step below builds lazily at planner time so ``_pacifist`` /
# ``_aggressive`` can reach the already-created tree. Building them eagerly
# inside the step list would recurse through ``ensure_botting_tree``.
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
    return BT.MoveAndExitMap(EXIT_TO_FARM, target_map_id=VARAJAR_FELLS_MAP_ID)


def _step_wait_for_farm_map() -> BehaviorTree:
    return BT.Sequence(
        "Wait For Farm Map",
        children=[
            BT.WaitForMapLoad(VARAJAR_FELLS_MAP_ID, timeout_ms=30_000),
            BT.Wait(4000),
        ],
    )


def _step_kill_route() -> BehaviorTree:
    return BT.Sequence(
        "Kill Route",
        children=[
            BT.VanquishNode(TRAVEL_PATH),
            _wait_for_asterius_dead(),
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


def _draw_scythe_stats_tab() -> None:
    """Draw scythe collection statistics in a dedicated tab."""
    PyImGui.text_colored("Asterius's Scythe Farm Statistics", (1.0, 200 / 255, 100 / 255, 1.0))
    PyImGui.spacing()
    PyImGui.separator()
    PyImGui.spacing()

    draw_item_counts(botting_tree, SCYTHE_COUNT_BLACKBOARD_KEY, SCYTHE_PER_ACCOUNT_BLACKBOARD_KEY, "Scythes")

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
    PyImGui.bullet_text("Developed by Mark")
    PyImGui.bullet_text("BT conversion by Kendor")


def tooltip() -> None:
    PyImGui.begin_tooltip()

    title_color = (1.0, 200 / 255, 100 / 255, 1.0)
    ImGui.push_font("Regular", 20)
    PyImGui.text_colored("Asterius Scythe Farmer BT", title_color)
    ImGui.pop_font()
    PyImGui.spacing()
    PyImGui.separator()

    PyImGui.text("multi-account bot to farm Asterius Scythe")
    PyImGui.spacing()
    PyImGui.bullet_text("See the 'Scythe Stats' tab for collection statistics")

    PyImGui.end_tooltip()


def main() -> None:
    tree = _get_tree()
    tree.tick()
    tree.UI.draw_window(
        icon_path=os.path.join(PySystem.Console.get_projects_path(), MODULE_ICON),
        extra_tabs=[("Scythe Stats", _draw_scythe_stats_tab)],
    )


__all__ = ["main", "configure", "tooltip"]
