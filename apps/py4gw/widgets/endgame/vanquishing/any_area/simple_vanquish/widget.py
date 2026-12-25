import os
import random
import time
from collections.abc import Generator
from collections.abc import Mapping
from typing import Any
from typing import cast

import PyImGui
import PySystem

from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.FSM import FSM
from py4gw.engine.basics.load_file import load_file
from py4gw.engine.basics.Timer import FormatTime
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.region_enums import District
from py4gw.widgets.endgame.vanquishing._shared.route_run import RouteRun
from py4gw.widgets.endgame.vanquishing._shared.route_run import load_transits

projects_base_path = PySystem.Console.get_projects_path()
MAPS_DIR = os.path.join(projects_base_path, "apps", "py4gw", "widgets", "endgame", "vanquishing", "_shared", "routes")

class BotSettings:
    BOT_NAME = "Simple Vanquish"
    WIDGETS_TO_ENABLE: tuple[str, ...] = (
        "Titles",
    )

bot = Botting(BotSettings.BOT_NAME,
              upkeep_honeycomb_restock=25,
              upkeep_auto_loot_active=True,
              upkeep_hero_ai_active=True,
              upkeep_honeycomb_active=True,
              config_draw_path=False)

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
# region VANQUISH QUEUE DATA
# =============================================================================
class QueuedVanquish:
    """Stores all data needed to execute a single vanquish."""
    def __init__(self, region: str, map_name: str, display: str,
                 outpost_id: int, explorable_id: int,
                 outpost_path: list[tuple[float, float]], vanquish_path: list[Any],
                 transit_explorables: list[int], transit_paths: list[list[Any]],
                 reverse_cleanup_passes: int = 2, outpost_exit_timeout_ms: int | None = None):
        self.region = region
        self.map_name = map_name
        self.display = display
        self.outpost_id = outpost_id
        self.explorable_id = explorable_id
        self.outpost_path = outpost_path
        self.vanquish_path = vanquish_path
        self.transit_explorables = transit_explorables
        self.transit_paths = transit_paths
        self.reverse_cleanup_passes = max(0, min(2, int(reverse_cleanup_passes)))
        self.outpost_exit_timeout_ms = outpost_exit_timeout_ms

_queued_vanquishes: list[QueuedVanquish] = []
_queue_version: int = 0
_current_vq_index: int = 0
_vq_header_names: list[str] = []
_section_headers: dict = {}
_restock_res_scroll: bool = True
_restock_use_summoning_stones: bool = True
_loop_queue: bool = False
_reverse_detections: dict = {}  # {map_name: {"reverse1": [(x,y)], "reverse2": [(x,y)]}}
_vq_timers: dict = {}        # {vq_idx: {"start": float, "elapsed": float, "done": bool}}
_bot_start_time: float = 0.0  # time.time() when first VQ starts
_bot_total_elapsed: float = 0.0  # frozen total when bot stops
run = RouteRun(bot, restart_step=lambda: _vq_header_names[_current_vq_index])
_prev_build_settings: tuple = (True, True, True, True, True, False, 2500, 3500, 5000)
_aggro_range_forward: int = 2500
_aggro_range_reverse1: int = 3500
_aggro_range_reverse2: int = 5000
# endregion

# =============================================================================
# region HELPERS


# =============================================================================
def _is_norn_blessing(key: str, value: Any) -> bool:
    return key in {"bless", "norn_blessing"} and isinstance(value, Mapping)


def _take_norn_blessing(bot: Botting, record: Mapping[str, Any]):
    """Run the library Norn-challenge blessing; a failed blessing stops the bot."""
    from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT

    mode = str(record.get("interaction_mode", "")).strip().lower()
    if mode != "norn_challenge":
        raise ValueError(f"Norn blessing: unsupported interaction_mode {mode!r}.")
    approach = record.get("player_approach_xy", record.get("target_xy"))
    target = record["target_xy"]
    model_id = record.get("model_id")
    effect_ids = record.get("effect_ids")
    succeeded = yield from Routines.Yield.RunBehaviorTree(
        BT.TakeBlessing(
            pos=(float(approach[0]), float(approach[1])),
            norn_challenge=True,
            target_xy=(float(target[0]), float(target[1])),
            encoded_name=str(record.get("encoded_name") or "") or None,
            model_id=model_id if isinstance(model_id, int) else None,
            effect_ids=tuple(int(e) for e in effect_ids) if effect_ids else BT.NORN_HUNTING_PARTY_EFFECT_IDS,
            log=True,
        )
    )
    if not succeeded:
        ConsoleLog(BotSettings.BOT_NAME, f"Norn blessing failed: {record.get('name', 'hunter')}.", PySystem.Console.MessageType.Error, True)
        bot.helpers.Events.on_unmanaged_fail()


def _take_blessing(bot: Botting, x: float, y: float):
    campaign_id = Map.GetCampaign()[0]
    dialog_id = {
        2: 0x86,  # Factions
        3: 0x85,  # Nightfall
        4: 0x84,  # Eye of the North
    }.get(campaign_id, 0x84)
    yield from bot.Move._coro_xy_and_dialog(x, y, dialog_id)
    yield from Routines.Yield.wait(500)


def _log_vanquish_status(label: Any) -> None:
    """Record live vanquish counters at a named route boundary."""
    foes_killed = int(Map.GetFoesKilled() or 0)
    foes_remaining = int(Map.GetFoesToKill() or 0)
    ConsoleLog(
        BotSettings.BOT_NAME,
        f"VQ_CLEANUP_CHECKPOINT label={str(label)!r}; "
        f"foes_killed={foes_killed}; foes_remaining={foes_remaining}",
        PySystem.Console.MessageType.Info,
        True,
    )


def _face_and_hold_location(bot: Botting, location_data: dict[str, Any]) -> Generator[None, None, bool]:
    from py4gw.engine.bot_building.steps.behaviour_trees.movement import BTMovement
    from py4gw.engine.game.native.internals.types import PointPath

    point_name = str(location_data.get("name", "Cartography hold"))
    if int(Player.GetAgentID() or 0) <= 0:
        _defer_bot_stop(f"{point_name}: player agent unavailable")
        return False
    if "facing_move_xy" in location_data:
        facing: dict[str, Any] = {"facing_move_position": PointPath.as_path(location_data["facing_move_xy"])[0]}
    else:
        facing = {"facing_angle": float(location_data["facing_angle"])}
    tree = BTMovement.FaceAndHold(
        PointPath.as_path(location_data["xy"])[0],
        **facing,
        hold_ms=int(location_data.get("hold_ms", 1000)),
        position_tolerance=float(location_data.get("position_tolerance", 25.0)),
        angle_tolerance=float(location_data.get("angle_tolerance", 0.08)),
    )
    hero_ai_status = bot.config.upkeep.hero_ai.is_active()
    hero_ai_pause_status = bool(hasattr(bot.config.upkeep, "hero_ai_paused") and bot.config.upkeep.hero_ai_paused.is_active())
    if hasattr(bot.config.upkeep, "hero_ai_paused"):
        bot.config.upkeep.hero_ai_paused.set_now("active", True)
    else:
        bot.config.upkeep.hero_ai.set_now("active", False)
    try:
        if not (yield from Routines.Yield.RunBehaviorTree(tree)):
            _defer_bot_stop(f"{point_name}: facing hold failed")
            return False
    finally:
        if hasattr(bot.config.upkeep, "hero_ai_paused"):
            bot.config.upkeep.hero_ai_paused.set_now("active", hero_ai_pause_status)
        bot.config.upkeep.hero_ai.set_now("active", hero_ai_status)
    ConsoleLog(BotSettings.BOT_NAME, f"[{point_name}] cartography hold completed", PySystem.Console.MessageType.Success, True)
    return True


def _own_keyword(key: str, value: Any) -> bool:
    if _is_norn_blessing(key, value):
        name = str(value.get("name", "Norn hunter"))
        run.log(f"Taking Norn blessing from {name}.")
        bot.States.AddCustomState(lambda: _take_norn_blessing(bot, value), f"Take Norn Blessing ({name})")
    elif key == "bless":
        run.log("Interacting with Blessing.")
        bot.States.AddCustomState(lambda: _take_blessing(bot, value[0], value[1]), f"Take Blessing ({value[0]}, {value[1]})")
    elif key == "vanquish_status":
        bot.States.AddCustomState(lambda: _log_vanquish_status(value), f"Check remaining foes ({value})")
    elif key == "boundary_face_hold":
        bot.Wait.UntilOutOfCombat()
        bot.States.AddCustomState(lambda: _face_and_hold_location(bot, value), f"Boundary Cartography Hold ({value.get('name', 'captured spot')})")
    elif key == "face_hold":
        bot.Wait.UntilOutOfCombat()
        bot.States.AddCustomState(lambda: _face_and_hold_location(bot, value), f"Cartography Hold ({value.get('name', 'captured spot')})")
    else:
        return False
    return True


def _register_aggro_path(path: Any, header_name: str, radius: float, on_enemy_detected=None) -> None:
    """Add a route that clears the enemies along it instead of only walking it."""
    def aggro_keyword(key: str, value: Any) -> bool:
        if key != "path":
            return _own_keyword(key, value)
        bot.Move.FollowAutoPathAggro(value, radius, radius, on_enemy_detected=on_enemy_detected)
        return True

    run.add_path(path, header_name, aggro_keyword)


def _build_reversed_path(vanquish_path) -> list[Any]:
    """Build a reversed version of vanquish_path, handling both simple and dict formats."""
    if not vanquish_path:
        return []
    first = vanquish_path[0]
    if isinstance(first, dict):
        reversed_list = []
        for entry in reversed(vanquish_path):
            reversed_keys = list(entry.keys())[::-1]
            reversed_entry = {}
            for key in reversed_keys:
                value = entry[key]
                if _is_norn_blessing(key, value):
                    continue
                if key in {"face_hold", "boundary_face_hold"} and isinstance(value, dict) and cast(dict[str, Any], value).get("forward_only", False):
                    continue
                if isinstance(value, list):
                    reversed_entry[key] = value[::-1]
                else:
                    reversed_entry[key] = value
            reversed_list.append(reversed_entry)
        return reversed_list
    elif isinstance(first, list):
        reversed_list = []
        for segment in reversed(vanquish_path):
            reversed_segment = []
            for key, value in reversed(segment):
                if _is_norn_blessing(key, value):
                    continue
                if key in {"face_hold", "boundary_face_hold"} and isinstance(value, dict) and cast(dict[str, Any], value).get("forward_only", False):
                    continue
                if isinstance(value, list):
                    reversed_segment.append((key, value[::-1]))
                else:
                    reversed_segment.append((key, value))
            reversed_list.append(reversed_segment)
        return reversed_list
    else:
        return list(reversed(vanquish_path))
# endregion

# =============================================================================
# region BOT ROUTINE


def VanquishWatchdog(bot: "Botting", completed_header_name: str):
    ConsoleLog("VanquishWatchdog", "Vanquish Watchdog Coroutine Started", PySystem.Console.MessageType.Debug, True)
    while True:
        if Map.IsVanquishCompleted():
            ConsoleLog("VanquishWatchdog", f"Vanquish trigger activated. Jumping to: {completed_header_name}", PySystem.Console.MessageType.Debug, True)
            bot.Events.OnPartyWipeCallback(None)
            # Freeze timer for completed vanquish
            if _current_vq_index in _vq_timers and not _vq_timers[_current_vq_index]["done"]:
                _vq_timers[_current_vq_index]["elapsed"] = time.time() - _vq_timers[_current_vq_index]["start"]
                _vq_timers[_current_vq_index]["done"] = True
            bot.config.FSM.pause()
            # Reset current state to detach any SelfManagedYieldState coroutine
            if bot.config.FSM.current_state:
                bot.config.FSM.current_state.reset()
            run.stop_upkeep()
            bot.config.FSM.jump_to_state_by_name(completed_header_name)
            bot.config.FSM.resume()
            return
        yield from Routines.Yield.wait(500)


def _register_outpost_exit(bot: Botting, path: list[tuple[float, float]], target_map_id: int, timeout_ms: int | None) -> None:
    if timeout_ms is None:
        bot.Move.FollowPathAndExitMap(path, target_map_id=target_map_id)
    else:
        if timeout_ms <= 0:
            raise ValueError("outpost_exit_timeout_ms must be positive")
        bot.Move.FollowPath(path)
        bot.Wait.ForMapLoad(target_map_id=target_map_id, timeout_ms=timeout_ms)


def bot_routine(bot: Botting) -> None:
    global _current_vq_index, _vq_header_names

    bot.config.counters.clear_all()

    if not _queued_vanquishes:
        ConsoleLog(BotSettings.BOT_NAME, "No vanquishes queued!", PySystem.Console.MessageType.Error)
        return

    # Events
    bot.Events.OnPartyWipeCallback(run.on_party_wipe)
    bot.Events.ReturnToOutpostOnDefeat()

    # Main header
    bot.States.AddHeader(BotSettings.BOT_NAME)  # header counter = 1
    bot.Templates.Aggressive()
    bot.Multibox.ApplyWidgetPolicy(enable_widgets=BotSettings.WIDGETS_TO_ENABLE)

    # -------------------------------------------------------------------------
    # Pre-calculate header names for OnWipe jumps.
    # Headers per VQ:
    #   1. VQ_{idx}_{name}
    #   2. Prepare For Farm (inside PrepareForFarm)
    #   N. Transit_{idx}_0 ... Transit_{idx}_N (if transits)
    #   M. VanquishPath_{idx}
    #   M+1. ReverseAggro1_{idx}
    #   M+2. ReverseAggro2_{idx}
    #   M+3. Vanquish Failed_{idx}
    #   M+4. Vanquish Completed_{idx}
    # -------------------------------------------------------------------------
    _vq_header_names = []
    _completed_header_names = []
    _section_headers.clear()
    header_counter = 1  # main header

    for vq_idx, vq in enumerate(_queued_vanquishes):
        header_counter += 1  # VQ_{idx}_{name}
        _vq_header_names.append(f"[H]VQ_{vq_idx}_{vq.map_name}_{header_counter}")
        header_counter += 1  # Prepare For Farm

        transit_count = len(vq.transit_explorables)
        sections = []

        # Transit headers
        if transit_count > 0:
            for t_i in range(transit_count):
                header_counter += 1
                sections.append(f"[H]Transit_{vq_idx}_{t_i}_{header_counter}")

        # VanquishPath header
        header_counter += 1
        sections.append(f"[H]VanquishPath_{vq_idx}_{header_counter}")

        # ReverseAggro1 header
        if vq.reverse_cleanup_passes >= 1:
            header_counter += 1
            sections.append(f"[H]ReverseAggro1_{vq_idx}_{header_counter}")

        # ReverseAggro2 header
        if vq.reverse_cleanup_passes >= 2:
            header_counter += 1
            sections.append(f"[H]ReverseAggro2_{vq_idx}_{header_counter}")

        _section_headers[vq_idx] = sections

        # Vanquish Failed
        header_counter += 1

        # Vanquish Completed
        header_counter += 1
        _completed_header_names.append(f"[H]Vanquish Completed_{vq_idx}_{header_counter}")

    # Pre-calculate first VQ header for looping
    first_vq_header = _vq_header_names[0]


    # -------------------------------------------------------------------------
    # Build FSM states for each vanquish
    # -------------------------------------------------------------------------
    for vq_idx, vq in enumerate(_queued_vanquishes):
        is_last = (vq_idx == len(_queued_vanquishes) - 1)

        # -- Header for this vanquish --
        bot.States.AddHeader(f"VQ_{vq_idx}_{vq.map_name}")

        # -- Update current vanquish index --
        def _set_current_index(idx=vq_idx):
            global _current_vq_index, _vq_timers, _bot_start_time, _bot_total_elapsed
            _current_vq_index = idx
            _vq_timers[idx] = {"start": time.time(), "elapsed": 0.0, "done": False}
            if _bot_start_time == 0.0:
                _bot_start_time = time.time()
                _bot_total_elapsed = 0.0
            bot.Events.OnPartyWipeCallback(run.on_party_wipe)
            yield
        bot.States.AddCustomState(lambda idx=vq_idx: _set_current_index(idx), f"SetVQIndex_{vq_idx}")

        # -- Prepare for farm --
        bot.Templates.Routines.PrepareForFarm(map_id_to_travel=vq.outpost_id)
        bot.Party.SetHardMode(True)
        bot.Items.Restock.Honeycomb()
        if run.use_conset:
            bot.Multibox.RestockConset(10)
        if run.use_pcons:
            bot.Multibox.RestockAllPcons(10)
        if _restock_res_scroll:
            bot.Multibox.RestockResurrectionScroll(25)
        if _restock_use_summoning_stones:
            bot.Multibox.RestockSummoningStones(10)
        bot.Multibox.WithdrawGold()

        # -- Travel to explorable --
        has_outpost_path = bool(vq.outpost_path)
        has_explorable = bool(vq.explorable_id)
        transit_count = len(vq.transit_explorables)
        section_idx = 0  # track position within _section_headers[vq_idx]

        if has_outpost_path and has_explorable:
            if transit_count > 0:
                _register_outpost_exit(bot, vq.outpost_path, vq.transit_explorables[0], vq.outpost_exit_timeout_ms)
                for i in range(transit_count):
                    next_map = vq.transit_explorables[i + 1] if i + 1 < transit_count else vq.explorable_id
                    run.add_section(_section_headers[vq_idx][section_idx], vq.transit_paths[i], f"SetSection_Transit_{vq_idx}_{i}")
                    bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Navigating Transit path.")
                    run.stop_upkeep()
                    run.add_upkeep()
                    run.add_path(vq.transit_paths[i], f"Transit_{vq_idx}_{i}", _own_keyword)
                    bot.Wait.ForMapToChange(next_map)
                    section_idx += 1
            else:
                _register_outpost_exit(bot, vq.outpost_path, vq.explorable_id, vq.outpost_exit_timeout_ms)
        elif not has_outpost_path and not has_explorable:
            bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"No outpost exit path. Starting Vanquish from outpost.")
            for i in range(transit_count):
                run.add_section(_section_headers[vq_idx][section_idx], vq.transit_paths[i], f"SetSection_Transit_{vq_idx}_{i}")
                run.add_path(vq.transit_paths[i], f"Transit_{vq_idx}_{i}", _own_keyword)
                section_idx += 1

        # -- Vanquish Path (Aggro: detect=2500, clear=2500) --
        bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Starting Vanquish (Aggro): {vq.display}")
        run.add_section(_section_headers[vq_idx][section_idx], vq.vanquish_path, f"SetSection_VanquishPath_{vq_idx}")
        run.stop_upkeep()
        run.add_upkeep()
        if _restock_use_summoning_stones:
            bot.Multibox.UseSummoningStone()
        target_header = _completed_header_names[vq_idx]  
        bot.States.AddManagedCoroutine("VanquishWatchdog", lambda h=target_header: VanquishWatchdog(bot, h))    
        _register_aggro_path(vq.vanquish_path, f"VanquishPath_{vq_idx}", float(_aggro_range_forward))
        bot.Wait.UntilOutOfCombat()
        section_idx += 1

        # -- Reverse Path (Aggro: ReverseAggro1) --
        if vq.reverse_cleanup_passes >= 1:
            bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Starting Reverse Aggro Path 1 (range={_aggro_range_reverse1}).")
            reversed_path = _build_reversed_path(vq.vanquish_path)
            run.add_section(_section_headers[vq_idx][section_idx], reversed_path, f"SetSection_ReverseAggro1_{vq_idx}")
            def _log_reverse1(x, y, mn=vq.map_name):
                _reverse_detections.setdefault(mn, {}).setdefault("reverse1", []).append((round(x), round(y)))
            _register_aggro_path(reversed_path, f"ReverseAggro1_{vq_idx}", float(_aggro_range_reverse1), _log_reverse1)
            bot.Wait.UntilOutOfCombat()
            section_idx += 1

        # -- Reverse Path (Aggro: ReverseAggro2) --
        if vq.reverse_cleanup_passes >= 2:
            bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Starting Reverse Aggro Path 2 (range={_aggro_range_reverse2}).")
            reversed_path = _build_reversed_path(vq.vanquish_path)
            run.add_section(_section_headers[vq_idx][section_idx], reversed_path, f"SetSection_ReverseAggro2_{vq_idx}")
            def _log_reverse2(x, y, mn=vq.map_name):
                _reverse_detections.setdefault(mn, {}).setdefault("reverse2", []).append((round(x), round(y)))
            _register_aggro_path(reversed_path, f"ReverseAggro2_{vq_idx}", float(_aggro_range_reverse2), _log_reverse2)
            bot.Wait.UntilOutOfCombat()
            section_idx += 1

        # -- Vanquish FAILED --
        bot.States.AddHeader(f"Vanquish Failed_{vq_idx}")
        bot.States.RemoveManagedCoroutine("VanquishWatchdog")
        bot.States.RemoveManagedCoroutine("ConsetUpkeep")
        bot.States.RemoveManagedCoroutine("PconsUpkeep")
        bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Vanquish FAILED. Stopping bot. Report on Discord.")
        bot.States.AddCustomState(lambda: _stop_bot(), f"StopBot_{vq_idx}")

        # -- Vanquish Completed --
        bot.States.AddHeader(f"Vanquish Completed_{vq_idx}")
        bot.States.RemoveManagedCoroutine("VanquishWatchdog")
        bot.States.RemoveManagedCoroutine("ConsetUpkeep")
        bot.States.RemoveManagedCoroutine("PconsUpkeep")
        if is_last:
            bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Vanquish queue SUCCESS: {vq.display}.")
            if _loop_queue:
                bot.Multibox.ResignParty()
                bot.Wait.ForTime(1000)
                bot.Wait.UntilOnOutpost()
                run.add_loop_jump(first_vq_header)
        else:
            bot.UI.PrintMessageToConsole(BotSettings.BOT_NAME, f"Vanquish SUCCESS: {vq.display}. Moving to next Vanquish.")
            bot.Multibox.ResignParty()
            bot.Wait.ForTime(1000)
            bot.Wait.UntilOnOutpost()

    # All vanquishes finished
    bot.States.AddHeader("All Vanquishes Finished")
    bot.States.AddCustomState(lambda: _stop_bot(), "StopBotFinal")


def _stop_bot():
    global _reverse_detections, _vq_timers, _bot_start_time, _bot_total_elapsed
    # Print reverse detection summary for source file improvements
    if _reverse_detections:
        ConsoleLog(BotSettings.BOT_NAME, "=" * 60, PySystem.Console.MessageType.Info, True)
        ConsoleLog(BotSettings.BOT_NAME, "REVERSE PASS ENEMY DETECTIONS (for source file updates):", PySystem.Console.MessageType.Info, True)
        ConsoleLog(BotSettings.BOT_NAME, "=" * 60, PySystem.Console.MessageType.Info, True)
        for map_name, phases in _reverse_detections.items():
            ConsoleLog(BotSettings.BOT_NAME, f"Map: {map_name}", PySystem.Console.MessageType.Info, True)
            for phase, coords in sorted(phases.items()):
                if coords:
                    ConsoleLog(BotSettings.BOT_NAME, f"  Reverse {phase}:", PySystem.Console.MessageType.Info, True)
                    # Deduplicate nearby coords (within 200 units)
                    unique = []
                    for cx, cy in coords:
                        is_dup = False
                        for ux, uy in unique:
                            if ((cx - ux)**2 + (cy - uy)**2) < 200**2:
                                is_dup = True
                                break
                        if not is_dup:
                            unique.append((cx, cy))
                    for cx, cy in unique:
                        ConsoleLog(BotSettings.BOT_NAME, f"    ({cx}, {cy})", PySystem.Console.MessageType.Info, True)
                    ConsoleLog(BotSettings.BOT_NAME, f"  Total: {len(coords)} detections, {len(unique)} unique positions", PySystem.Console.MessageType.Info, True)
        ConsoleLog(BotSettings.BOT_NAME, "=" * 60, PySystem.Console.MessageType.Info, True)
    # Freeze any running timer on bot stop
    for _ti_key, _ti_val in _vq_timers.items():
        if not _ti_val["done"] and _ti_val["start"] > 0:
            _ti_val["elapsed"] = time.time() - _ti_val["start"]
            _ti_val["start"] = 0
    # Freeze total timer
    if _bot_start_time > 0.0:
        _bot_total_elapsed = time.time() - _bot_start_time
        _bot_start_time = 0.0
    bot.Stop()
    yield

# endregion
# =============================================================================
# region EVENTS
# endregion

# =============================================================================
# region DATA LOADING
# =============================================================================
def _load_vanquish_data(region_dir, map_name):
    """Load a map module and return a QueuedVanquish with all its data."""
    mod = load_file(os.path.join(region_dir, f"{map_name}.py"))

    ids = getattr(mod, f"{map_name}_ids", {})
    outpost_id = ids.get("outpost_id", 0)
    explorable_id = ids.get("map_id", 0)
    reverse_cleanup_passes = ids.get("reverse_cleanup_passes", 2)
    outpost_path = getattr(mod, f"{map_name}_outpost_path", [])
    vanquish_path = getattr(mod, map_name, [])
    transit_explorables, transit_paths = load_transits(mod, map_name)

    region_name = os.path.basename(region_dir)
    display = f"[{region_name}] {map_name}"

    return QueuedVanquish(
        region=region_name,
        map_name=map_name,
        display=display,
        outpost_id=outpost_id,
        explorable_id=explorable_id,
        outpost_path=outpost_path,
        vanquish_path=vanquish_path,
        transit_explorables=transit_explorables,
        transit_paths=transit_paths,
        reverse_cleanup_passes=reverse_cleanup_passes,
        outpost_exit_timeout_ms=ids.get("outpost_exit_timeout_ms"),
    )
# endregion
# =============================================================================
# region UI
# =============================================================================
region_index = 0
map_index = 0
_prev_queue_version: int = -1

def _draw_settings():
    global region_index, map_index, _queue_version, _prev_queue_version, _vq_timers, _bot_start_time, _bot_total_elapsed

    # --- Region combo ---
    PyImGui.text("Region & Map Selection")
    PyImGui.separator()
    regions = sorted([d for d in os.listdir(MAPS_DIR) if os.path.isdir(os.path.join(MAPS_DIR, d))])
    region_index = PyImGui.combo("##Region", region_index, regions)
    REGION_DIR = os.path.join(MAPS_DIR, regions[region_index])

    # --- Map combo ---
    maps = sorted([
        f[:-3] for f in os.listdir(REGION_DIR)
        if f.endswith(".py")
    ])
    map_index = PyImGui.combo("##Map", map_index, maps)
    if map_index >= len(maps):
        map_index = 0

    # --- Add Region / Add Map / Clear buttons ---
    if PyImGui.button("Add Region", 120, 25):
        for mn in maps:
            qv = _load_vanquish_data(REGION_DIR, mn)
            _queued_vanquishes.append(qv)
        _queue_version += 1

    PyImGui.same_line(0, 10)
    if PyImGui.button("Add Map", 120, 25):
        qv = _load_vanquish_data(REGION_DIR, maps[map_index])
        _queued_vanquishes.append(qv)
        _queue_version += 1

    PyImGui.same_line(0, 10)
    if PyImGui.button("Clear Maps", 120, 25):
        _queued_vanquishes.clear()
        _queue_version += 1

    # --- Queue display ---
    PyImGui.separator()
    PyImGui.text(f"Queued vanquishes: {len(_queued_vanquishes)}")
    to_remove = None
    _bot_is_running = bot.config.fsm_running
    for qi, qv in enumerate(_queued_vanquishes):
        timer_info = _vq_timers.get(qi, None)
        if timer_info and timer_info["done"]:
            # Completed
            PyImGui.text_colored("[+]", (0.0, 1.0, 0.0, 1.0))
            PyImGui.same_line(0, 5)
            PyImGui.text(f"{qi + 1}. {qv.display}  {FormatTime(timer_info['elapsed'] * 1000, 'hh:mm:ss')}")
        elif timer_info and timer_info["start"] > 0 and _bot_is_running:
            # Running (live timer)
            elapsed = time.time() - timer_info["start"]
            PyImGui.text_colored("[>]", (0.3, 0.6, 1.0, 1.0))
            PyImGui.same_line(0, 5)
            PyImGui.text(f"{qi + 1}. {qv.display}  {FormatTime(elapsed * 1000, 'hh:mm:ss')}")
        elif timer_info and timer_info["start"] > 0 and not _bot_is_running:
            # Bot stopped but timer was never frozen — auto-freeze now
            timer_info["elapsed"] = time.time() - timer_info["start"]
            timer_info["start"] = 0
            PyImGui.text_colored("[>]", (0.3, 0.6, 1.0, 1.0))
            PyImGui.same_line(0, 5)
            PyImGui.text(f"{qi + 1}. {qv.display}  {FormatTime(timer_info['elapsed'] * 1000, 'hh:mm:ss')}")
        elif timer_info and timer_info["elapsed"] > 0:
            # Frozen timer (already frozen by _stop_bot or auto-freeze)
            PyImGui.text_colored("[>]", (0.3, 0.6, 1.0, 1.0))
            PyImGui.same_line(0, 5)
            PyImGui.text(f"{qi + 1}. {qv.display}  {FormatTime(timer_info['elapsed'] * 1000, 'hh:mm:ss')}")
        else:
            # Not started
            PyImGui.text_colored("[-]", (0.5, 0.5, 0.5, 1.0))
            PyImGui.same_line(0, 5)
            PyImGui.text(f"{qi + 1}. {qv.display}")
        PyImGui.same_line(0, 10)
        if PyImGui.button(f"X##{qi}", 20, 20):
            to_remove = qi
    if to_remove is not None:
        _queued_vanquishes.pop(to_remove)
        if to_remove in _vq_timers:
            del _vq_timers[to_remove]
        _queue_version += 1
    if _bot_start_time > 0.0 and _bot_is_running:
        total_secs = time.time() - _bot_start_time
        PyImGui.text(f"  Total timer: {FormatTime(total_secs * 1000, 'hh:mm:ss')}")
    elif _bot_start_time > 0.0 and not _bot_is_running:
        # Auto-freeze total timer
        _bot_total_elapsed = time.time() - _bot_start_time
        _bot_start_time = 0.0
        PyImGui.text(f"  Total timer: {FormatTime(_bot_total_elapsed * 1000, 'hh:mm:ss')}")
    elif _bot_total_elapsed > 0.0:
        PyImGui.text(f"  Total timer: {FormatTime(_bot_total_elapsed * 1000, 'hh:mm:ss')}")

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
        if PyImGui.button("Move to Vanquish signpost", 250, 30):
            Player.Move(-428.00, -3439.00)

    _draw_settings_consumables()
    #_draw_settings_debug()

def _draw_settings_consumables():
    global _loop_queue, _restock_res_scroll, _restock_use_summoning_stones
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
    _restock_use_summoning_stones = PyImGui.checkbox("Restock & use Summoning Stones (Multibox)", _restock_use_summoning_stones)

    PyImGui.separator()
    PyImGui.text("Aggro Range Settings")
    PyImGui.separator()
    global _aggro_range_forward, _aggro_range_reverse1, _aggro_range_reverse2
    _aggro_range_forward = PyImGui.input_int("Forward pass range", _aggro_range_forward)
    _aggro_range_forward = max(1200, min(5000, _aggro_range_forward))
    _aggro_range_reverse1 = PyImGui.input_int("Reverse pass 1 range", _aggro_range_reverse1)
    _aggro_range_reverse1 = max(1200, min(5000, _aggro_range_reverse1))
    _aggro_range_reverse2 = PyImGui.input_int("Reverse pass 2 range", _aggro_range_reverse2)
    _aggro_range_reverse2 = max(1200, min(5000, _aggro_range_reverse2))

    PyImGui.separator()
    _loop_queue = PyImGui.checkbox("Loop Queue", _loop_queue)
    if _loop_queue and run.loops > 0:
        PyImGui.same_line(0, 10)
        PyImGui.text(f"(loop #{run.loops})")

    # Rebuild FSM if any build-time setting changed
    current_build_settings = (run.use_conset, run.use_pcons, use_honeycomb, _restock_res_scroll, _restock_use_summoning_stones, _loop_queue, _aggro_range_forward, _aggro_range_reverse1, _aggro_range_reverse2)
    if current_build_settings != _prev_build_settings:
        _prev_build_settings = current_build_settings
        _queue_version += 1

def _draw_settings_debug():
    PyImGui.separator()
    PyImGui.text("DEBUG DATA")
    PyImGui.separator()
    PyImGui.text(f"_queue_version: {_queue_version}")
    PyImGui.text(f"_current_vq_index: {_current_vq_index}")
    PyImGui.text(f"_queued_vanquishes: {len(_queued_vanquishes)}")
    PyImGui.text(f"_vq_header_names: {_vq_header_names}")
    PyImGui.text(f"_section_headers: {_section_headers}")
    PyImGui.text(f"_current_section_header: {run.section}")
    PyImGui.text(f"_loop_queue: {_loop_queue}")
    PyImGui.text(f"_loop_count: {run.loops}")

def _draw_help():
    PyImGui.text("Developed by: Aura")
    PyImGui.text("Vanquish paths credits to: aC, Aura, AH & Simfoniya")
# endregion

# =============================================================================
# region MAIN
# =============================================================================
bot.SetMainRoutine(bot_routine)

TEXTURE = os.path.join(PySystem.Console.get_projects_path(), "apps", "py4gw", "engine", "basics", "assets", "textures", "hearts_of_the_north", "VQ_Helmet.png")
bot.UI.override_draw_config(lambda: _draw_settings())
bot.UI.override_draw_help(lambda: _draw_help())

_pending_bot_stop_reason: str = ""

def _defer_bot_stop(reason: str) -> None:
    """Stop after the current FSM update releases its managed coroutine."""
    global _pending_bot_stop_reason
    if not _pending_bot_stop_reason:
        _pending_bot_stop_reason = str(reason)


def main():
    global _pending_bot_stop_reason
    if Map.IsMapLoading():
        return
    
    bot.UI.draw_window(icon_path=TEXTURE)

    if _queued_vanquishes:
        bot.Update()

    if _pending_bot_stop_reason:
        reason = _pending_bot_stop_reason
        _pending_bot_stop_reason = ""
        ConsoleLog(BotSettings.BOT_NAME, reason, PySystem.Console.MessageType.Error, True)
        bot.Stop()

if __name__ == "__main__":
    main()
# endregion
