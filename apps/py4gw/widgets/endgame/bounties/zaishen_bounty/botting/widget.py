import os
import random
from typing import Any

import PyImGui
import PySystem

from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.FSM import FSM
from py4gw.engine.basics.load_file import load_file
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.region_enums import District
from py4gw.widgets.endgame.vanquishing._shared.route_run import RouteRun
from py4gw.widgets.endgame.vanquishing._shared.route_run import load_transits

projects_base_path = PySystem.Console.get_projects_path()
BOUNTIES_DIR = os.path.join(projects_base_path, "apps", "py4gw", "widgets", "endgame", "bounties", "_shared", "routes")

class BotSettings:
    BOT_NAME = "Zaishen Bounty"
    WIDGETS_TO_ENABLE: tuple[str, ...] = (
        "Titles",
    )

bot = Botting(BotSettings.BOT_NAME,
              upkeep_honeycomb_restock=25,
              upkeep_auto_loot_active=True,
              upkeep_honeycomb_active=True,
              config_draw_path=True)

_RANDOM_DISTRICTS = [
    District.EuropeItalian.value,
    District.EuropeSpanish.value,
    District.EuropePolish.value,
    District.EuropeRussian.value,
    District.AsiaKorean.value,
    District.AsiaChinese.value,
    District.AsiaJapanese.value,
]

# =============================================================================
# region BOUNTY QUEUE DATA
# =============================================================================
class QueuedBounty:
    """Stores all data needed to execute a single bounty."""
    def __init__(self, bounty_name, display,
                 outpost_id, explorable_id,
                 outpost_path, bounty_path,
                 transit_explorables, transit_paths):
        self.bounty_name = bounty_name
        self.display = display
        self.outpost_id = outpost_id
        self.explorable_id = explorable_id
        self.outpost_path = outpost_path
        self.bounty_path = bounty_path
        self.transit_explorables = transit_explorables
        self.transit_paths = transit_paths

_queued_bounties: list[QueuedBounty] = []
_queue_version: int = 0
_current_bounty_index: int = 0
_bounty_header_names: list[str] = []
_restock_res_scroll: bool = True
_loop_queue: bool = False
run = RouteRun(bot, restart_step=lambda: _bounty_header_names[_current_bounty_index])
_prev_build_settings: tuple = (True, True, True, True, False)  # (conset, pcons, honeycomb, res_scroll, loop)
# endregion

# =============================================================================
# region HELPERS
# =============================================================================
def _own_keyword(key: str, value: Any) -> bool:
    if key != "bless":
        return False
    run.log("Interacting with Blessing.")
    bot.Move.XY(*value)
    bot.Wait.ForTime(1500)
    bot.Move.XYAndInteractNPC(*value)
    bot.Multibox.SendDialogToTarget(0x84)  # Eye of the North
    bot.Multibox.SendDialogToTarget(0x85)  # Nightfall
    bot.Multibox.SendDialogToTarget(0x86)  # Factions
    return True


# endregion

# =============================================================================
# region BOT ROUTINE
# =============================================================================
def bot_routine(bot: Botting) -> None:
    global _current_bounty_index, _bounty_header_names

    bot.config.counters.clear_all()

    if not _queued_bounties:
        ConsoleLog(BotSettings.BOT_NAME, "No bounties queued!", PySystem.Console.MessageType.Error)
        return

    # Events
    bot.Events.OnPartyWipeCallback(run.on_party_wipe)
    bot.Events.ReturnToOutpostOnDefeat()

    # Main header
    bot.States.AddHeader(BotSettings.BOT_NAME)  # header counter = 1
    bot.Multibox.ApplyWidgetPolicy(enable_widgets=BotSettings.WIDGETS_TO_ENABLE)
    bot.Templates.Multibox_Aggressive()

    # Pre-calculate bounty header names for OnWipe outpost fallback.
    # Headers per bounty:
    #   1. Bounty_{idx}_{name}
    #   2. Prepare For Farm (inside PrepareForFarm)
    #   3. Transit_{idx}_0 (if transit exists)
    #   ... Transit_{idx}_N
    #   4. BountyPath_{idx}
    #   5. Bounty Completed_{idx}
    # Number of headers varies per bounty depending on transit count.
    _bounty_header_names = []
    _section_headers = {}  # b_idx → list of full header names for each section
    header_counter = 1  # starts at 1 (main header)
    for b_idx, bounty in enumerate(_queued_bounties):
        header_counter += 1  # Bounty_{idx}_{name}
        _bounty_header_names.append(f"[H]Bounty_{b_idx}_{bounty.bounty_name}_{header_counter}")
        header_counter += 1  # Prepare For Farm
        transit_count = len(bounty.transit_explorables)
        has_outpost_path = bool(bounty.outpost_path)
        has_explorable = bool(bounty.explorable_id)
        sections = []
        if transit_count > 0 and (has_outpost_path or not has_explorable):
            for t_i in range(transit_count):
                header_counter += 1
                sections.append(f"[H]Transit_{b_idx}_{t_i}_{header_counter}")
        header_counter += 1  # BountyPath_{idx}
        sections.append(f"[H]BountyPath_{b_idx}_{header_counter}")
        _section_headers[b_idx] = sections
        header_counter += 1  # Bounty Completed_{idx}

    # Pre-calculate the first bounty header name for looping.
    first_bounty_header = _bounty_header_names[0]

    # -------------------------------------------------------------------------
    # Build FSM states for each bounty
    # -------------------------------------------------------------------------

    for b_idx, bounty in enumerate(_queued_bounties):
        is_last = (b_idx == len(_queued_bounties) - 1)

        # -- Header for this bounty --
        bot.States.AddHeader(f"Bounty_{b_idx}_{bounty.bounty_name}")

        # -- Update current bounty index --
        def _set_current_index(idx=b_idx):
            global _current_bounty_index
            _current_bounty_index = idx
            bot.Events.OnPartyWipeCallback(run.on_party_wipe)
            yield
        bot.States.AddCustomState(lambda idx=b_idx: _set_current_index(idx),
                                  f"SetBountyIndex_{b_idx}")

        # -- Prepare for farm --
        bot.Templates.Routines.PrepareForFarm(map_id_to_travel=bounty.outpost_id)
        bot.Party.SetHardMode(True)
        bot.Items.Restock.Honeycomb()
        if run.use_conset:
            bot.Multibox.RestockConset(10)
        if run.use_pcons:
            bot.Multibox.RestockAllPcons(10)
        if _restock_res_scroll:
            bot.Multibox.RestockResurrectionScroll(25)

        # -- Travel to explorable --
        has_outpost_path = bool(bounty.outpost_path)
        has_explorable = bool(bounty.explorable_id)
        transit_count = len(bounty.transit_explorables)

        if has_outpost_path and has_explorable:
            if transit_count > 0:
                bot.Move.FollowPathAndExitMap(bounty.outpost_path, target_map_id=bounty.transit_explorables[0])
                for i in range(transit_count):
                    next_map = bounty.transit_explorables[i + 1] if i + 1 < transit_count else bounty.explorable_id
                    run.add_section(_section_headers[b_idx][i], bounty.transit_paths[i], f"SetSection_Transit_{b_idx}_{i}")
                    run.add_upkeep()
                    run.add_path(bounty.transit_paths[i], f"Transit_{b_idx}_{i}", _own_keyword)
                    bot.Wait.ForMapToChange(next_map)
            else:
                bot.Move.FollowPathAndExitMap(bounty.outpost_path, target_map_id=bounty.explorable_id)
        elif not has_outpost_path and not has_explorable:
            bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"No outpost exit path. Executing transit paths from outpost.")
            for i in range(transit_count):
                run.add_section(_section_headers[b_idx][i], bounty.transit_paths[i], f"SetSection_Transit_{b_idx}_{i}")
                run.add_path(bounty.transit_paths[i], f"Transit_{b_idx}_{i}", _own_keyword)
        elif has_outpost_path and not has_explorable:
            bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Following outpost path, then transit paths.")
            if transit_count > 0:
                run.add_path(bounty.outpost_path, own_keyword=_own_keyword)
                for i in range(transit_count):
                    run.add_path(bounty.transit_paths[i], f"Transit_{b_idx}_{i}", _own_keyword)
            else:
                run.add_path(bounty.outpost_path, own_keyword=_own_keyword)

        # -- Bounty Path --
        bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Starting Bounty: {bounty.display}")
        run.add_section(_section_headers[b_idx][-1], bounty.bounty_path, f"SetSection_BountyPath_{b_idx}")
        run.add_upkeep()
        run.add_path(bounty.bounty_path, f"BountyPath_{b_idx}", _own_keyword)
        bot.Wait.UntilOutOfCombat()

        # -- Bounty Completed --
        bot.States.AddHeader(f"Bounty Completed_{b_idx}")
        bot.States.AddCustomState(lambda: _disable_wipe_callback(), f"DisableWipeCallback_{b_idx}")
        bot.States.RemoveManagedCoroutine("ConsetUpkeep")
        bot.States.RemoveManagedCoroutine("PconsUpkeep")
        if is_last:
            bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Bounty SUCCESS: {bounty.display}.")
            if _loop_queue:
                bot.Multibox.ResignParty()
                bot.Wait.ForTime(1000)
                bot.Wait.UntilOnOutpost()
                run.add_loop_jump(first_bounty_header)
        else:
            bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Bounty SUCCESS: {bounty.display}. Moving to next Bounty.")
            bot.Multibox.ResignParty()
            bot.Wait.ForTime(1000)
            bot.Wait.UntilOnOutpost()

    # All bounties finished
    bot.States.AddHeader("All Bounties Finished")
    bot.States.AddCustomState(lambda: _stop_bot(), "StopBotFinal")

def _stop_bot():
    bot.Stop()
    yield

# endregion

# =============================================================================
# region EVENTS
# =============================================================================
def _disable_wipe_callback():
    bot.Events.OnPartyWipeCallback(None)
    yield


# endregion

# =============================================================================
# region DATA LOADING
# =============================================================================
def _load_bounty_data(bounty_name):
    """Load a bounty module and return a QueuedBounty with all its data."""
    mod = load_file(os.path.join(BOUNTIES_DIR, f"{bounty_name}.py"))

    ids = getattr(mod, f"{bounty_name}_ids", {})
    outpost_id = ids.get("outpost_id", 0)
    explorable_id = ids.get("map_id", 0)
    outpost_path = getattr(mod, f"{bounty_name}_outpost_path", [])
    bounty_path = getattr(mod, bounty_name, [])
    transit_explorables, transit_paths = load_transits(mod, bounty_name)

    display = bounty_name

    return QueuedBounty(
        bounty_name=bounty_name,
        display=display,
        outpost_id=outpost_id,
        explorable_id=explorable_id,
        outpost_path=outpost_path,
        bounty_path=bounty_path,
        transit_explorables=transit_explorables,
        transit_paths=transit_paths,
    )
# endregion

# =============================================================================
# region UI
# =============================================================================
bounty_index = 0
_prev_queue_version: int = -1

def _draw_settings():
    global bounty_index, _queue_version, _prev_queue_version

    # --- Bounty combo ---
    PyImGui.text("Bounty Selection")
    PyImGui.separator()
    bounties = sorted([
        f[:-3] for f in os.listdir(BOUNTIES_DIR)
        if f.endswith(".py")
    ])
    bounty_index = PyImGui.combo("##Bounty", bounty_index, bounties)
    if bounty_index >= len(bounties):
        bounty_index = 0

    # --- Add Bounty / Clear buttons ---
    if PyImGui.button("Add Bounty", 120, 25):
        qb = _load_bounty_data(bounties[bounty_index])
        _queued_bounties.append(qb)
        _queue_version += 1

    PyImGui.same_line(0, 10)
    if PyImGui.button("Clear Bounties", 120, 25):
        _queued_bounties.clear()
        _queue_version += 1

    # --- Queue display ---
    PyImGui.separator()
    PyImGui.text(f"Queued bounties: {len(_queued_bounties)}")
    to_remove = None
    for i, qb in enumerate(_queued_bounties):
        marker = " <-- CURRENT" if i == _current_bounty_index and bot.config.initialized else ""
        PyImGui.text(f"  {i + 1}. {qb.display}{marker}")
        PyImGui.same_line(0, 10)
        if PyImGui.button(f"X##{i}", 20, 20):
            to_remove = i
    if to_remove is not None:
        _queued_bounties.pop(to_remove)
        _queue_version += 1

    # --- Rebuild FSM when queue changes ---
    if _queue_version != _prev_queue_version:
        bot.Stop()
        bot.config.FSM = FSM(BotSettings.BOT_NAME)
        bot.config.counters.clear_all()
        bot.config.initialized = False
        bot.UI._FSM_FILTER_START = 0
        bot.UI._FSM_FILTER_END = 0
        _prev_queue_version = _queue_version

    PyImGui.separator()
    if Map.GetMapID() != 857:
        if PyImGui.button("Travel to Embark Beach", 250, 30):
            Map.TravelToDistrict(857, random.choice(_RANDOM_DISTRICTS))
    else:
        if PyImGui.button("Move to Bounty signpost", 250, 30):
            Player.Move(-557.00, -3333.00)

    _draw_settings_consumables()
    #_draw_settings_debug()

def _draw_settings_consumables():
    global _loop_queue, _restock_res_scroll
    global _queue_version, _prev_build_settings

    PyImGui.separator()
    PyImGui.text("Consumables Selection")
    PyImGui.separator()

    run.use_conset = PyImGui.checkbox("Restock & use Conset (Multibox)", run.use_conset)

    run.use_pcons = PyImGui.checkbox("Restock & use Pcons (Multibox)", run.use_pcons)

    use_honeycomb = bot.Properties.Get("honeycomb", "active")
    use_honeycomb = PyImGui.checkbox("Restock & use Honeycomb", use_honeycomb)
    bot.Properties.ApplyNow("honeycomb", "active", use_honeycomb)

    _restock_res_scroll = PyImGui.checkbox("Restock Resurrection Scroll (Multibox)", _restock_res_scroll)

    PyImGui.separator()
    _loop_queue = PyImGui.checkbox("Loop Queue", _loop_queue)
    if _loop_queue and run.loops > 0:
        PyImGui.same_line(0, 10)
        PyImGui.text(f"(loop #{run.loops})")

    # Rebuild FSM if any build-time setting changed
    current_build_settings = (run.use_conset, run.use_pcons, use_honeycomb, _restock_res_scroll, _loop_queue)
    if current_build_settings != _prev_build_settings:
        _prev_build_settings = current_build_settings
        _queue_version += 1

def _draw_settings_debug():
    PyImGui.separator()
    PyImGui.text("DEBUG DATA")
    PyImGui.separator()
    PyImGui.text(f"_queue_version: {_queue_version}")
    PyImGui.text(f"_current_bounty_index: {_current_bounty_index}")
    PyImGui.text(f"_queued_bounties: {len(_queued_bounties)}")
    PyImGui.text(f"_bounty_header_names: {_bounty_header_names}")
    PyImGui.text(f"_loop_queue: {_loop_queue}")
    PyImGui.text(f"_loop_count: {run.loops}")
    for i, qb in enumerate(_queued_bounties):
        marker = " <-- CURRENT" if i == _current_bounty_index else ""
        PyImGui.text(f"  {i+1}. {qb.display} (outpost={qb.outpost_id}, expl={qb.explorable_id}){marker}")

def _draw_help():
    PyImGui.text("Developed by: Aura")
    PyImGui.text("Bounties credits to: Simfoniya")
# endregion

# =============================================================================
# region MAIN
# =============================================================================
bot.SetMainRoutine(bot_routine)

TEXTURE = os.path.join(PySystem.Console.get_projects_path(), "apps", "py4gw", "engine", "basics", "assets", "textures", "Module_Icons", "ZaishenBounty.png")
bot.UI.override_draw_config(lambda: _draw_settings())
bot.UI.override_draw_help(lambda: _draw_help())

def main():
    if Map.IsMapLoading():
        return
    
    bot.UI.draw_window(icon_path=TEXTURE)

    if _queued_bounties:
        bot.Update()

if __name__ == "__main__":
    main()
# endregion
