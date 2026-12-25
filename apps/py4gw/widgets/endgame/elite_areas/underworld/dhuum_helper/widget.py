import PyInventory

from py4gw.engine.basics.storage.JsonFactory import JsonFactory
from py4gw.engine.basics.Timer import ThrottledTimer
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game.UIManager import UIManager
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.widget_loader.widget_manager import get_widget_handler

MODULE_NAME = "Dhuum Helper"

# Keep this helper very cheap while idle.
_CHECK_TIMER = ThrottledTimer(750)
_CHECK_TIMER.Reset()

_DIALOG_COOLDOWN_TIMER = ThrottledTimer(2500)
_DIALOG_COOLDOWN_TIMER.Reset()

_armor_written_this_map: bool = False

# Shared, cross-account equipped-armor document (global scope so every multibox
# client reads/writes the same map keyed by account email). Underworld.py binds
# this same (name, scope) pair.
_armor_doc = JsonFactory("Widgets/EquippedArmor.json", "global")


def _write_equipped_armor_json() -> None:
	try:
		email = Player.GetAccountEmail()
		if not email:
			return

		_ARMOR_SLOTS = {2, 3, 4, 5, 6}  # Head, Chest, Hands, Legs, Feet
		bag = PyInventory.Bag(22, "Equipped_Items")
		slots: dict[str, int] = {}
		for item in bag.GetItems():
			item_id  = int(getattr(item, "item_id",  0) or 0)
			model_id = int(getattr(item, "model_id", 0) or 0)
			slot     = int(getattr(item, "slot",     0) or 0)
			if item_id == 0 or slot not in _ARMOR_SLOTS:
				continue
			slots[str(slot)] = model_id

		# Merge this account's entry into the shared armor document.
		existing = _armor_doc.get_json(email, {})
		if not isinstance(existing, dict) or "normal" not in existing:
			old_slots = (
				{k: v for k, v in existing.items() if isinstance(k, str) and k.isdigit()}
				if isinstance(existing, dict) else {}
			)
			existing = {"normal": old_slots, "sacrifice": {}}

		# Skip writing if sacrifice armor is currently equipped to avoid overwriting
		# the normal armor configuration with sacrifice model IDs.
		saved_sacrifice = existing.get("sacrifice") or {}
		sacrifice_model_ids = {v for v in saved_sacrifice.values() if v != 0}
		current_model_ids = set(slots.values())
		if sacrifice_model_ids and sacrifice_model_ids.issubset(current_model_ids):
			PySystem.Console.Log(MODULE_NAME, "Armor write skipped - sacrifice armor is equipped.", PySystem.Console.MessageType.Info)
			return

		existing["normal"] = slots
		_armor_doc.set_json(email, existing)
	except Exception as e:
		PySystem.Console.Log(MODULE_NAME, f"Armor write error: {e}", PySystem.Console.MessageType.Warning)

_TARGET_NPC_NAME = "Mayor Alegheri"
_TARGET_BUFF_NAME = "Curse of Dhuum"
_NEARBY_NPC_RADIUS = 2000.0
_HEROAI_WIDGET_NAME = "HeroAI"

_buff_skill_id = 0
_warned_missing_skill = False
_handled_current_buff = False
_interaction_running = False

_MAX_NPC_FIND_RETRIES = 10   # × 1 s  → up to 10 s waiting for NPC to appear
_MAX_MOVE_RETRIES     = 8    # × 1.5 s → up to 12 s to reach the NPC
_MAX_DIALOG_RETRIES   = 8    # × 2 s  → up to 16 s for dialog to open
_INTERACT_CLOSE_RANGE = 500.0


def _is_any_widget_enabled(*widget_names: str) -> bool:
	try:
		widget_handler = get_widget_handler()
		return any(bool(widget_handler.is_widget_enabled(name)) for name in widget_names)
	except Exception:
		return False


def _disable_combat_widgets_for_dialog() -> dict:
	"""Disable HeroAI widget while the local player takes the Dhuum dialog."""
	state = {
		"heroai_was_enabled": False,
		"custom_enabled_names": [],
	}

	try:
		widget_handler = get_widget_handler()

		heroai_enabled = bool(widget_handler.is_widget_enabled(_HEROAI_WIDGET_NAME))
		if heroai_enabled:
			widget_handler.disable_widget(_HEROAI_WIDGET_NAME)
			state["heroai_was_enabled"] = True
			PySystem.Console.Log(
				MODULE_NAME,
				"Temporarily disabled HeroAI widget for Dhuum dialog.",
				PySystem.Console.MessageType.Info,
			)
	except Exception as ex:
		PySystem.Console.Log(
			MODULE_NAME,
			f"Failed to disable HeroAI widget before dialog: {ex}",
			PySystem.Console.MessageType.Warning,
		)

	return state


def _restore_combat_widgets_after_dialog(state: dict) -> None:
	if not isinstance(state, dict):
		return

	try:
		widget_handler = get_widget_handler()

		if bool(state.get("heroai_was_enabled", False)) and not bool(widget_handler.is_widget_enabled(_HEROAI_WIDGET_NAME)):
			widget_handler.enable_widget(_HEROAI_WIDGET_NAME)
			PySystem.Console.Log(
				MODULE_NAME,
				"Restored HeroAI widget state after Dhuum dialog.",
				PySystem.Console.MessageType.Info,
			)
	except Exception as ex:
		PySystem.Console.Log(
			MODULE_NAME,
			f"Failed to restore HeroAI widget after dialog: {ex}",
			PySystem.Console.MessageType.Warning,
		)


def _toggle_local_cb_movement(enabled: bool) -> None:
	return
	"""Removed legacy movement hook.
	Kept as a no-op compatibility function for old call sites.
	the player.  Does NOT touch shared memory — only this account is affected."""
	try:
		RemovedBehaviorLoader = None
		behavior = RemovedBehaviorLoader().custom_combat_behavior
		if behavior is None:
			return
		_MOVEMENT_SKILL_NAMES = (
			"follow_party_leader",
			"follow_flag",
			"move_to_party_member_if_in_aggro",
			"move_to_enemy_if_close_enough",
			"move_to_party_member_if_dead",
			"wait_if_in_aggro",
			"move_to_distant_chest_if_path_exists",
		)
		_MOVEMENT_CLASS_NAMES = (
			"FollowPartyLeaderUtility",
			"FollowFlagUtility",
			"MoveToPartyMemberIfInAggroUtility",
			"MoveToEnemyIfCloseEnoughUtility",
			"MoveToPartyMemberIfDeadUtility",
			"WaitIfInAggroUtility",
			"MoveToDistantChestIfPathExistsUtility",
		)
		for utility in behavior.get_skills_final_list():
			skill_name = getattr(getattr(utility, "custom_skill", None), "skill_name", None)
			if skill_name in _MOVEMENT_SKILL_NAMES or utility.__class__.__name__ in _MOVEMENT_CLASS_NAMES:
				utility.is_enabled = enabled
		PySystem.Console.Log(
			MODULE_NAME,
			f"Local legacy movement {'enabled' if enabled else 'disabled'}.",
			PySystem.Console.MessageType.Info,
		)
	except Exception as ex:
		PySystem.Console.Log(
			MODULE_NAME,
			f"Failed to toggle local legacy movement: {ex}",
			PySystem.Console.MessageType.Warning,
		)


def _refresh_heroai_build_after_skillbar_change() -> None:
	try:
		widget = get_widget_handler().get_widget_info(_HEROAI_WIDGET_NAME)
		HeroAI_Widget = getattr(widget, "module", None)
		if HeroAI_Widget is None:
			return

		# Force HeroAI build contract to be re-evaluated after the dialog skillbar swap.
		HeroAI_Widget.heroai_build.ClearBuildContract()
		HeroAI_Widget.build_contract_map_signature = None

		try:
			HeroAI_Widget.heroai_build.EnsureBuildContract(HeroAI_Widget.cached_data)
		except Exception:
			# If the widget is not fully initialized yet, it will rebuild on next normal tick.
			pass

		contract = HeroAI_Widget.heroai_build.GetBuildContract()
		contract_name = contract.build_name if contract is not None else "None"
		PySystem.Console.Log(
			MODULE_NAME,
			f"HeroAI build refreshed after Dhuum dialog. Active build: {contract_name}",
			PySystem.Console.MessageType.Info,
		)
	except Exception as ex:
		PySystem.Console.Log(
			MODULE_NAME,
			f"HeroAI build refresh failed: {ex}",
			PySystem.Console.MessageType.Warning,
		)


def _refresh_active_combat_widget_after_skillbar_change() -> None:
	# Execute only the relevant refresh path for the currently active combat widget.
	heroai_enabled = _is_any_widget_enabled(_HEROAI_WIDGET_NAME)

	if heroai_enabled:
		_refresh_heroai_build_after_skillbar_change()
		return

	PySystem.Console.Log(
		MODULE_NAME,
		"No supported combat widget enabled (HeroAI). Skipping build refresh.",
		PySystem.Console.MessageType.Warning,
	)


def _resolve_buff_skill_id() -> int:
	global _warned_missing_skill

	candidates = (
		_TARGET_BUFF_NAME,
		_TARGET_BUFF_NAME.replace(" ", "_"),
	)

	for name in candidates:
		try:
			skill_id = int(GLOBAL_CACHE.Skill.GetID(name))
		except Exception:
			skill_id = 0
		if skill_id > 0:
			return skill_id

	if not _warned_missing_skill:
		_warned_missing_skill = True
		PySystem.Console.Log(
			MODULE_NAME,
			f"Could not resolve buff skill id for '{_TARGET_BUFF_NAME}'.",
			PySystem.Console.MessageType.Warning,
		)

	return 0


def _find_nearby_max() -> int:
	px, py = Player.GetXY()
	nearest_id = 0
	nearest_dist = 999999.0

	for agent_id in AgentArray.GetNPCMinipetArray():
		aid = int(agent_id)
		if not Agent.IsValid(aid):
			continue
		try:
			name = (Agent.GetNameByID(aid) or "").strip().lower()
		except Exception:
			continue
		if name != _TARGET_NPC_NAME.lower():
			continue

		ax, ay = Agent.GetXY(aid)
		dist = Utils.Distance((px, py), (ax, ay))
		if dist > _NEARBY_NPC_RADIUS:
			continue
		if dist < nearest_dist:
			nearest_id = aid
			nearest_dist = float(dist)

	return nearest_id


def _is_valid_target_npc(agent_id: int) -> bool:
	if int(agent_id) <= 0:
		return False

	try:
		npc_ids = AgentArray.GetNPCMinipetArray()
		if int(agent_id) not in {int(npc_id) for npc_id in npc_ids}:
			return False
		if not Agent.IsValid(int(agent_id)):
			return False
		name = (Agent.GetNameByID(int(agent_id)) or "").strip().lower()
		return name == _TARGET_NPC_NAME.lower()
	except Exception:
		return False


def _resolve_valid_target_npc(candidate_id: int) -> int:
	if _is_valid_target_npc(candidate_id):
		return int(candidate_id)
	return _find_nearby_max()


def _coro_interact_and_dialog(target_npc: int):
	global _interaction_running
	combat_widget_state = None
	widgets_temporarily_disabled = False

	try:
		# ── Step 1: Find NPC ────────────────────────────────────────────
		for attempt in range(_MAX_NPC_FIND_RETRIES):
			target_npc = _resolve_valid_target_npc(target_npc)
			if target_npc > 0:
				break
			PySystem.Console.Log(
				MODULE_NAME,
				f"NPC not found, retrying {attempt + 1}/{_MAX_NPC_FIND_RETRIES} ...",
				PySystem.Console.MessageType.Info,
			)
			yield from Routines.Yield.wait(1000)
			target_npc = _resolve_valid_target_npc(0)

		if target_npc <= 0:
			PySystem.Console.Log(
				MODULE_NAME,
				"NPC not found after all retries - aborting.",
				PySystem.Console.MessageType.Warning,
			)
			return

		# Disable HeroAI while approaching and interacting with the NPC so
		# movement commands don't pull us away.
		combat_widget_state = _disable_combat_widgets_for_dialog()
		widgets_temporarily_disabled = True
		_toggle_local_cb_movement(False)

		# ── Step 2: Move to NPC ─────────────────────────────────────────
		target_npc = _resolve_valid_target_npc(target_npc)
		if target_npc <= 0:
			PySystem.Console.Log(
				MODULE_NAME,
				"NPC disappeared before targeting - aborting.",
				PySystem.Console.MessageType.Warning,
			)
			Player.ChangeTarget(0)
			return

		Player.ChangeTarget(target_npc)
		yield from Routines.Yield.wait(100)

		for attempt in range(_MAX_MOVE_RETRIES):
			target_npc = _resolve_valid_target_npc(target_npc)
			if target_npc <= 0:
				PySystem.Console.Log(
					MODULE_NAME,
					"NPC disappeared while moving - aborting.",
					PySystem.Console.MessageType.Warning,
				)
				Player.ChangeTarget(0)
				return

			try:
				ax, ay = Agent.GetXY(target_npc)
			except Exception:
				PySystem.Console.Log(
					MODULE_NAME,
					"Failed to get NPC position - retrying.",
					PySystem.Console.MessageType.Warning,
				)
				yield from Routines.Yield.wait(300)
				continue

			px, py = Player.GetXY()
			if Utils.Distance((px, py), (ax, ay)) <= _INTERACT_CLOSE_RANGE:
				break
			PySystem.Console.Log(
				MODULE_NAME,
				f"Moving to NPC, attempt {attempt + 1}/{_MAX_MOVE_RETRIES} ...",
				PySystem.Console.MessageType.Info,
			)
			Player.Move(ax, ay)
			yield from Routines.Yield.wait(1500)
			# Re-resolve NPC id in case the agent slot changed after moving
			new_id = _resolve_valid_target_npc(target_npc)
			if new_id > 0:
				target_npc = new_id
				Player.ChangeTarget(target_npc)

		# ── Step 3: Interact and send dialog ────────────────────────────
		dialog_sent = False
		for attempt in range(_MAX_DIALOG_RETRIES):
			target_npc = _resolve_valid_target_npc(target_npc)
			if target_npc <= 0:
				PySystem.Console.Log(
					MODULE_NAME,
					"NPC disappeared before interaction - aborting.",
					PySystem.Console.MessageType.Warning,
				)
				Player.ChangeTarget(0)
				return

			PySystem.Console.Log(
				MODULE_NAME,
				f"Interacting with NPC, attempt {attempt + 1}/{_MAX_DIALOG_RETRIES} ...",
				PySystem.Console.MessageType.Info,
			)
			Player.ChangeTarget(target_npc)
			yield from Routines.Yield.wait(100)
			Player.Interact(target_npc)
			yield from Routines.Yield.wait(2000)

			if not UIManager.IsNPCDialogVisible():
				continue

			# Primary send path
			Player.SendDialog(0x84)
			yield from Routines.Yield.wait(150)

			# Fallback path
			if UIManager.IsNPCDialogVisible():
				UIManager.ClickDialogButton(0x84)
				yield from Routines.Yield.wait(150)

			dialog_sent = True
			break

		if not dialog_sent:
			PySystem.Console.Log(
				MODULE_NAME,
				"Failed to send dialog 0x84: NPC dialog did not open in time.",
				PySystem.Console.MessageType.Warning,
			)
			return

		# Skillbar may change after this dialog - refresh HeroAI below.
		yield from Routines.Yield.wait(800)
		

		# Clear target before Mayor Alegheri despawns to prevent AvSelect.cpp(780) crash.
		# The assertion fires when manualAgentId is set but the agent is no longer
		# in the AgentManager (despawning NPC after resurrection event completes).
		Player.ChangeTarget(0)

		# Move to safe position after resurrection
		yield from Routines.Yield.wait(2000)
		Player.Move(-14374, 17261)

		if widgets_temporarily_disabled and combat_widget_state is not None:
			_restore_combat_widgets_after_dialog(combat_widget_state)
			_toggle_local_cb_movement(True)
			widgets_temporarily_disabled = False

		_refresh_active_combat_widget_after_skillbar_change()
		_DIALOG_COOLDOWN_TIMER.Reset()
	finally:
		if widgets_temporarily_disabled and combat_widget_state is not None:
			_restore_combat_widgets_after_dialog(combat_widget_state)
			_toggle_local_cb_movement(True)
		Player.ChangeTarget(0)
		_interaction_running = False


def main():
	global _buff_skill_id, _handled_current_buff, _interaction_running, _armor_written_this_map

	if not Routines.Checks.Map.MapValid() or Map.IsMapLoading():
		_handled_current_buff = False
		_armor_written_this_map = False
		return

	if not _armor_written_this_map:
		_write_equipped_armor_json()
		_armor_written_this_map = True

	if not _CHECK_TIMER.IsExpired():
		return
	_CHECK_TIMER.Reset()

	if _buff_skill_id <= 0:
		_buff_skill_id = _resolve_buff_skill_id()
		if _buff_skill_id <= 0:
			return

	player_id = Player.GetAgentID()
	has_target_buff = bool(GLOBAL_CACHE.Effects.HasEffect(player_id, _buff_skill_id))

	if not has_target_buff:
		_handled_current_buff = False
		return

	if _handled_current_buff or _interaction_running:
		return

	if not _DIALOG_COOLDOWN_TIMER.IsExpired():
		return

	max_id = _find_nearby_max()
	if max_id <= 0:
		return

	_interaction_running = True
	_handled_current_buff = True
	GLOBAL_CACHE.Coroutines.append(_coro_interact_and_dialog(max_id))


if __name__ == "__main__":
	main()
