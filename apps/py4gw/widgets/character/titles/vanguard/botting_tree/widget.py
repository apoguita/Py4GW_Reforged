from __future__ import annotations

import os
import time
from collections.abc import Callable
from collections.abc import Sequence

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.consumables import BTConsumables
from py4gw.engine.bot_building.steps.behaviour_trees.shared import BTShared
from py4gw.engine.bot_building.team.hero_team import HeroTeam
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.consumables import CONSET
from py4gw.engine.game_data.consumables import PCONS
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.game_data.title_enums import TITLE_TIERS
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.character.titles.vanguard._shared.dalada_uplands_route import DALADA_SEGMENT_1_PATH
from py4gw.widgets.character.titles.vanguard._shared.dalada_uplands_route import DALADA_SEGMENT_2_PATH
from py4gw.widgets.character.titles.vanguard._shared.dalada_uplands_route import DALADA_SEGMENT_3_PATH
from py4gw.widgets.character.titles.vanguard._shared.dalada_uplands_route import DALADA_SEGMENT_4_PATH
from py4gw.widgets.character.titles.vanguard._shared.dalada_uplands_route import DALADA_UPLANDS_OUTPOST_PATH

# region Metadata / maps

BOT_NAME = "Vanguard Title Farm BT"
MODULE_NAME = BOT_NAME

REFORGED_TEXTURE = os.path.join(
    PySystem.Console.get_projects_path(),
    "apps", "py4gw", "engine", "basics", "assets", "textures", "Skill_Icons",
    "[2233] - Ebon Battle Standard of Honor.jpg",
)

DALADA_UPLANDS_OUTPOST_ID = 648
DALADA_UPLANDS_MAP_ID = 647

DALADA_SEGMENT_1_BLESS = (-14971.00, 11013.00)

DALADA_SEGMENT_2_BLESS = (-2641.00, 449.00)

DALADA_SEGMENT_3_BLESS = (-3954.00, -11426.00)

DALADA_SEGMENT_4_BLESS = (5884.00, 11749.00)


# endregion


# region Settings

INI_PATH = "Widgets/Automation/Bots/Farmers/Titles/Vanguard Title Farm BT"
INI_FILENAME = "Vanguard_Title_Farm_BT.ini"
_SETTINGS_SECTION = "TitleBotSettings"

_USE_MULTIBOX_KEY = "use_multibox_alts"
_USE_CONSET_KEY = "use_conset"
_USE_PCONS_KEY = "use_pcons"
_CONSET_RESTOCK_TARGET_KEY = "conset_restock_target"
_PCON_RESTOCK_TARGET_KEY = "pcon_restock_target"

_DEFAULT_CONSET_RESTOCK_TARGET = 250
_DEFAULT_PCON_RESTOCK_TARGET = 250
_MAX_CONSUMABLE_RESTOCK_TARGET = 999

_settings = Settings(f"{INI_PATH}/{INI_FILENAME}", "account")

_party_mode = 0  # 0 = Single Account with Heroes, 1 = Multiboxing
_use_conset = False
_use_pcons = False
_conset_restock_target = _DEFAULT_CONSET_RESTOCK_TARGET
_pcon_restock_target = _DEFAULT_PCON_RESTOCK_TARGET
_settings_loaded = False

initialized = False
botting_tree: BottingTree | None = None
_tree_party_mode: int | None = None


def _is_multibox() -> bool:
    return _party_mode == 1


def _load_settings() -> None:
    global _settings_loaded
    global _party_mode, _use_conset, _use_pcons
    global _conset_restock_target, _pcon_restock_target

    if _settings_loaded:
        return

    _party_mode = 1 if _settings.get_bool(_SETTINGS_SECTION, _USE_MULTIBOX_KEY, False) else 0
    _use_conset = _settings.get_bool(_SETTINGS_SECTION, _USE_CONSET_KEY, False)
    _use_pcons = _settings.get_bool(_SETTINGS_SECTION, _USE_PCONS_KEY, False)

    _conset_restock_target = max(
        0,
        min(
            _MAX_CONSUMABLE_RESTOCK_TARGET,
            int(
                _settings.get_int(
                    _SETTINGS_SECTION,
                    _CONSET_RESTOCK_TARGET_KEY,
                    _DEFAULT_CONSET_RESTOCK_TARGET,
                )
            ),
        ),
    )
    _pcon_restock_target = max(
        0,
        min(
            _MAX_CONSUMABLE_RESTOCK_TARGET,
            int(
                _settings.get_int(
                    _SETTINGS_SECTION,
                    _PCON_RESTOCK_TARGET_KEY,
                    _DEFAULT_PCON_RESTOCK_TARGET,
                )
            ),
        ),
    )

    _settings_loaded = True


def _save_settings() -> None:
    _settings.set(_SETTINGS_SECTION, _USE_MULTIBOX_KEY, _is_multibox())
    _settings.set(_SETTINGS_SECTION, _USE_CONSET_KEY, bool(_use_conset))
    _settings.set(_SETTINGS_SECTION, _USE_PCONS_KEY, bool(_use_pcons))
    _settings.set(
        _SETTINGS_SECTION,
        _CONSET_RESTOCK_TARGET_KEY,
        int(_conset_restock_target),
    )
    _settings.set(
        _SETTINGS_SECTION,
        _PCON_RESTOCK_TARGET_KEY,
        int(_pcon_restock_target),
    )


# endregion


# region Hero configuration

# Keep the original hero config path so the legacy bot's saved party can be reused.
_hero_team = HeroTeam(document="Widgets/Bots/Vanguard Title Farm/Heroes.json")  # Saved per account.


def _resolved_hero_party() -> tuple[list[int], list[str]]:
    team = _hero_team.chosen()
    return [slot.hero_id for slot in team], [slot.template for slot in team]


# endregion


# region Consumables

CONSET_ITEMS: list[tuple[int, str]] = [(item.model_id, item.effect_name) for item in CONSET]

PCON_ITEMS: list[tuple[int, str]] = [(item.model_id, item.effect_name) for item in PCONS]

HONEYCOMB_MODEL_ID = int(ModelID.Honeycomb.value)
RESURRECTION_SCROLL_MODEL_ID = int(ModelID.Scroll_Of_Resurrection.value)


def _enabled_consumable_upkeeps() -> tuple[int, ...]:
    model_ids: list[int] = []
    if _use_conset:
        model_ids.extend(model_id for model_id, _effect in CONSET_ITEMS)
    if _use_pcons:
        model_ids.extend(model_id for model_id, _effect in PCON_ITEMS)
        model_ids.append(HONEYCOMB_MODEL_ID)
    return tuple(dict.fromkeys(int(model_id) for model_id in model_ids))


def _local_restock_tree() -> BehaviorTree:
    items: list[tuple[int, int]] = []

    if _use_conset:
        items.extend(
            (model_id, int(_conset_restock_target))
            for model_id, _effect in CONSET_ITEMS
        )

    if _use_pcons:
        items.extend(
            (model_id, int(_pcon_restock_target))
            for model_id, _effect in PCON_ITEMS
        )
        items.append((HONEYCOMB_MODEL_ID, int(_pcon_restock_target)))
        items.append((RESURRECTION_SCROLL_MODEL_ID, int(_pcon_restock_target)))

    if not items:
        return BT.Succeeder("Consumable Restock Disabled")

    return BT.RestockItemsFromList(
        items,
        allow_missing=True,
    )


def _multibox_restock_tree() -> BehaviorTree:
    children: list[BehaviorTree] = []

    if _use_conset:
        children.append(
            BTShared.SendAndWait(
                command=SharedCommandType.RestockConset,
                params=(float(_conset_restock_target), 0.0, 0.0, 0.0),
                include_self=True,
                refs_blackboard_key="vanguard_restock_conset_refs",
                timeout_ms=30_000,
                poll_interval_ms=100,
                log=True,
            )
        )

    if _use_pcons:
        children.append(
            BTShared.SendAndWait(
                command=SharedCommandType.RestockAllPcons,
                params=(float(_pcon_restock_target), 0.0, 0.0, 0.0),
                include_self=True,
                refs_blackboard_key="vanguard_restock_pcons_refs",
                timeout_ms=30_000,
                poll_interval_ms=100,
                log=True,
            )
        )

    if not children:
        return BT.Succeeder("Multibox Consumable Restock Disabled")

    return BT.Sequence(
        name="Multibox Restock Consumables",
        children=children,
    )


def RestockConsumables() -> BehaviorTree:
    return BT.Subtree(
        name="Restock Consumables If Enabled",
        subtree_fn=lambda _node: (
            _multibox_restock_tree()
            if _is_multibox()
            else _local_restock_tree()
        ),
    )


def _local_use_consumables_tree() -> BehaviorTree:
    consumables: list[tuple[int, str]] = []
    if _use_conset:
        consumables.extend(CONSET_ITEMS)
    if _use_pcons:
        consumables.extend(PCON_ITEMS)
        consumables.append((HONEYCOMB_MODEL_ID, ""))

    if not consumables:
        return BT.Succeeder("Consumable Use Disabled")

    return BTConsumables.UseList(
        consumables,
        aftercast_ms=100,
    )


def _multibox_use_consumables_tree() -> BehaviorTree:
    consumables: list[tuple[int, str]] = []
    if _use_conset:
        consumables.extend(CONSET_ITEMS)
    if _use_pcons:
        consumables.extend(PCON_ITEMS)
        consumables.append((HONEYCOMB_MODEL_ID, ""))

    children: list[BehaviorTree] = []
    for index, (model_id, effect_name) in enumerate(consumables, start=1):
        effect_id = (
            int(GLOBAL_CACHE.Skill.GetID(effect_name) or 0)
            if effect_name
            else 0
        )
        children.append(
            BTShared.SendAndWait(
                command=SharedCommandType.PCon,
                params=(
                    float(model_id),
                    float(effect_id),
                    0.0,
                    0.0,
                ),
                include_self=True,
                refs_blackboard_key=f"vanguard_use_pcon_{index}_refs",
                timeout_ms=10_000,
                poll_interval_ms=100,
                log=False,
                aftercast_ms=100,
            )
        )

    if not children:
        return BT.Succeeder("Multibox Consumable Use Disabled")

    return BT.Sequence(
        name="Use Multibox Consumables",
        children=children,
    )


def UseConsumablesAtRunStart() -> BehaviorTree:
    return BT.Subtree(
        name="Use Consumables If Enabled",
        subtree_fn=lambda _node: (
            _multibox_use_consumables_tree()
            if _is_multibox()
            else _local_use_consumables_tree()
        ),
    )


# endregion


# region BottingTree setup


def _configure_tree_upkeep(tree: BottingTree) -> BottingTree:
    return tree.Config.ConfigureUpkeep(
        looting_enabled=True,
        resurrection_scroll=True,
        auto_inventory_handler_enabled=True,
        consumable_upkeeps=_enabled_consumable_upkeeps(),
        enable_party_wipe_recovery=True,
        party_wipe_default_step_name="Enter Dalada Uplands",
        heroai_state_logging=False,
    )


def _refresh_tree_upkeep() -> None:
    if botting_tree is not None:
        _configure_tree_upkeep(botting_tree)


def _rebuild_tree_for_party_mode() -> None:
    global botting_tree, _tree_party_mode

    if botting_tree is not None:
        try:
            if bool(getattr(botting_tree, "started", False)):
                botting_tree.Stop()
        except Exception:
            pass

    botting_tree = None
    _tree_party_mode = None


def ensure_botting_tree() -> BottingTree:
    global botting_tree, _tree_party_mode

    _load_settings()

    if botting_tree is not None and _tree_party_mode != _party_mode:
        _rebuild_tree_for_party_mode()

    if botting_tree is None:
        multi_account = _is_multibox()

        botting_tree = BottingTree.Create(
            MODULE_NAME,
            main_routine=get_execution_steps(),
            routine_name=(
                "MultiAccountSequence"
                if multi_account
                else "SingleAccountSequence"
            ),
            repeat=True,
            multi_account=multi_account,
            isolation_enabled=not multi_account,
            configure_fn=_configure_tree_upkeep,
        )
        _tree_party_mode = _party_mode

    return botting_tree


# endregion


# region Planner helpers


def _map_guarded_point(
    name: str,
    child: BehaviorTree,
) -> BehaviorTree:
    return BT.Sequence(
        name=name,
        children=[
            BT.IsCurrentMap(
                map_id=DALADA_UPLANDS_MAP_ID,
                log=False,
            ),
            child,
        ],
    )


def _movement_point_steps(
    prefix: str,
    points: Sequence[tuple[float, float]],
    *,
    move_tolerance: float = 250.0,
) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = []

    for index, point in enumerate(points, start=1):
        name = f"{prefix} - Point {index:02d}"
        steps.append(
            (
                name,
                lambda point=point, name=name: _map_guarded_point(
                    name,
                    BT.Move(
                        point,
                        pause_on_combat=True,
                        tolerance=move_tolerance,
                        flag_heroes_to_waypoint=False,
                        log=False,
                    ),
                ),
            )
        )

    return steps


# endregion


# region Main routine


def InitializeBot() -> BehaviorTree:
    bot = ensure_botting_tree()

    return BT.Sequence(
        name="Initialize Vanguard Title Farm BT",
        children=[
            bot.Config.Aggressive(
                multi_account=_is_multibox(),
                account_isolation=not _is_multibox(),
                auto_loot=True,
                resurrection_scroll=True,
            ),
            BT.LogMessage(
                message=(
                    "Vanguard Title Farm BT initialized in "
                    + ("Multiboxing" if _is_multibox() else "Single Account + Heroes")
                    + " mode."
                ),
                module_name=MODULE_NAME,
            ),
        ],
    )


def _party_setup_tree() -> BehaviorTree:
    if _is_multibox():
        return BT.CreateParty(
            multibox_invite=True,
            log=True,
        )

    hero_ids, templates = _resolved_hero_party()
    children: list[BehaviorTree] = [
        BT.CreateParty(
            hero_ids=hero_ids,
            multibox_invite=False,
            log=True,
        )
    ]

    for hero_position, template in enumerate(templates, start=1):
        if not template.strip():
            continue
        children.append(
            BT.LoadHeroSkillbar(
                hero_position,
                template,
                log=True,
            )
        )

    return BT.Sequence(
        name="Setup Hero Party",
        children=children,
    )


def PreparePartyAndSupplies() -> BehaviorTree:
    already_in_dalada = BT.Sequence(
        name="Skip Outpost Preparation - Already In Dalada",
        children=[
            BT.IsCurrentMap(
                map_id=DALADA_UPLANDS_MAP_ID,
                log=False,
            ),
            BT.Succeeder("Already In Dalada Uplands"),
        ],
    )

    prepare_from_outpost = BT.Sequence(
        name="Prepare Vanguard Party And Supplies",
        children=[
            BT.Travel(
                target_map_id=DALADA_UPLANDS_OUTPOST_ID,
                hard_mode=True,
                log=True,
            ),
            BT.Subtree(
                name="Setup Party",
                subtree_fn=lambda _node: _party_setup_tree(),
            ),
            RestockConsumables(),
            BT.SetHardMode(
                hard_mode=True,
                log=True,
            ),
        ],
    )

    return BT.Selector(
        name="Prepare Party And Supplies",
        children=[
            already_in_dalada,
            prepare_from_outpost,
        ],
    )


def EnterDaladaUplands() -> BehaviorTree:
    return BT.Selector(
        name="Enter Dalada Uplands",
        children=[
            BT.Sequence(
                name="Already In Dalada Uplands",
                children=[
                    BT.IsCurrentMap(
                        map_id=DALADA_UPLANDS_MAP_ID,
                        log=False,
                    ),
                    BT.Succeeder("Skip Dalada Entry"),
                ],
            ),
            BT.Sequence(
                name="Leave Dalada Outpost",
                children=[
                    BT.IsCurrentMap(
                        map_id=DALADA_UPLANDS_OUTPOST_ID,
                        log=False,
                    ),
                    BT.MoveAndExitMap(
                        DALADA_UPLANDS_OUTPOST_PATH,
                        target_map_id=DALADA_UPLANDS_MAP_ID,
                        flag_heroes_to_waypoint=False,
                        timeout_ms=60_000,
                        log=True,
                    ),
                    BT.Wait(4_000),
                    ensure_botting_tree().Config.Aggressive(
                        multi_account=_is_multibox(),
                        account_isolation=not _is_multibox(),
                        auto_loot=True,
                        resurrection_scroll=True,
                    ),
                    UseConsumablesAtRunStart(),
                ],
            ),
        ],
    )


def _take_vanguard_blessing(
    name: str,
    bless_xy: tuple[float, float],
) -> BehaviorTree:
    x, y = float(bless_xy[0]), float(bless_xy[1])

    return _map_guarded_point(
        name,
        BT.Sequence(
            name=name,
            children=[
                BT.Wait(1_500),
                BT.MoveAndDialog(bless_xy,
                    dialog_id=0x84,
                    multi_account=_is_multibox(),
                    log=True,
                ),
                BT.Wait(250),
            ],
        ),
    )


def Segment1Blessing() -> BehaviorTree:
    return _take_vanguard_blessing(
        "Segment 1 Vanguard Blessing",
        DALADA_SEGMENT_1_BLESS,
    )


def Segment2Blessing() -> BehaviorTree:
    return _take_vanguard_blessing(
        "Segment 2 Vanguard Blessing",
        DALADA_SEGMENT_2_BLESS,
    )


def Segment3Blessing() -> BehaviorTree:
    return _take_vanguard_blessing(
        "Segment 3 Vanguard Blessing",
        DALADA_SEGMENT_3_BLESS,
    )


def Segment4Blessing() -> BehaviorTree:
    return _take_vanguard_blessing(
        "Segment 4 Vanguard Blessing",
        DALADA_SEGMENT_4_BLESS,
    )


def FinishRun() -> BehaviorTree:
    return BT.Sequence(
        name="Finish Vanguard Run",
        children=[
            BT.Resign(
                wait_for_map_load=True,
                target_map_id=DALADA_UPLANDS_OUTPOST_ID,
                multi_account=_is_multibox(),
                timeout_ms=60_000,
                log=True,
            ),
            BT.Wait(5_000),
        ],
    )


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    return [
        ("Initialize Bot", InitializeBot),
        ("Prepare Party And Supplies", PreparePartyAndSupplies),
        ("Enter Dalada Uplands", EnterDaladaUplands),

        ("Segment 1 Blessing", Segment1Blessing),
        *_movement_point_steps(
            "Segment 1 Route",
            DALADA_SEGMENT_1_PATH,
        ),

        ("Segment 2 Blessing", Segment2Blessing),
        *_movement_point_steps(
            "Segment 2 Route",
            DALADA_SEGMENT_2_PATH,
        ),

        ("Segment 3 Blessing", Segment3Blessing),
        *_movement_point_steps(
            "Segment 3 Route",
            DALADA_SEGMENT_3_PATH,
        ),

        ("Segment 4 Blessing", Segment4Blessing),
        *_movement_point_steps(
            "Segment 4 Route",
            DALADA_SEGMENT_4_PATH,
        ),

        ("Finish Run", FinishRun),
    ]


# endregion


# region GUI - Heroes


_EXPANDED_TAB_CHILD_SIZE = (500, 620)


def _draw_heroes_tab() -> None:
    _hero_team.draw_tab("VanguardHeroesTabChild", _EXPANDED_TAB_CHILD_SIZE)


# endregion


# region GUI - Config


def _draw_config_tab() -> None:
    import PyImGui

    global _party_mode, _use_conset, _use_pcons
    global _conset_restock_target, _pcon_restock_target

    PyImGui.text("Vanguard Title Farm BT")
    PyImGui.separator()

    PyImGui.text("Party Mode")
    new_mode = PyImGui.radio_button(
        "Single Account with Heroes",
        _party_mode,
        0,
    )
    PyImGui.same_line(0, 16)
    new_mode = PyImGui.radio_button(
        "Multiboxing",
        new_mode,
        1,
    )

    if new_mode != _party_mode:
        _party_mode = int(new_mode)
        _save_settings()
        _rebuild_tree_for_party_mode()

    if _is_multibox():
        PyImGui.text_colored(
            "Multibox: accounts are summoned/invited automatically.",
            (0.6, 0.9, 1.0, 1.0),
        )
    else:
        PyImGui.text_colored(
            "Single account: configured heroes are loaded automatically.",
            (0.7, 1.0, 0.7, 1.0),
        )

    PyImGui.separator()
    PyImGui.text("Consumables")

    new_use_conset = PyImGui.checkbox(
        "Restock & use Conset",
        _use_conset,
    )
    if new_use_conset != _use_conset:
        _use_conset = bool(new_use_conset)
        _save_settings()
        _refresh_tree_upkeep()

    new_use_pcons = PyImGui.checkbox(
        "Restock & use Pcons",
        _use_pcons,
    )
    if new_use_pcons != _use_pcons:
        _use_pcons = bool(new_use_pcons)
        _save_settings()
        _refresh_tree_upkeep()

    new_conset_target = PyImGui.input_int(
        "Conset restock target",
        int(_conset_restock_target),
    )
    if new_conset_target != _conset_restock_target:
        _conset_restock_target = max(
            0,
            min(
                _MAX_CONSUMABLE_RESTOCK_TARGET,
                int(new_conset_target),
            ),
        )
        _save_settings()

    new_pcon_target = PyImGui.input_int(
        "Pcons restock target",
        int(_pcon_restock_target),
    )
    if new_pcon_target != _pcon_restock_target:
        _pcon_restock_target = max(
            0,
            min(
                _MAX_CONSUMABLE_RESTOCK_TARGET,
                int(new_pcon_target),
            ),
        )
        _save_settings()

    PyImGui.separator()
    PyImGui.text_wrapped(
        "BT conversion: every Dalada route waypoint is an individual planner step. "
        "A shrine revive can therefore restart the current waypoint instead of "
        "jumping back to the start of the full route."
    )


# endregion


# region Statistics

_session_baselines: dict[str, int] = {}
_session_start_times: dict[str, float] = {}


def _get_title_track_accounts():
    accounts = list(
        GLOBAL_CACHE.ShMem.GetAllAccountData()
        or []
    )

    if _is_multibox():
        return accounts

    own_email = str(Player.GetAccountEmail() or "")
    filtered = [
        account
        for account in accounts
        if str(getattr(account, "AccountEmail", "") or "") == own_email
    ]
    if filtered:
        return filtered

    own_name = str(Player.GetName() or "")
    filtered = [
        account
        for account in accounts
        if str(
            getattr(
                getattr(account, "AgentData", None),
                "CharacterName",
                "",
            )
            or ""
        )
        == own_name
    ]
    if filtered:
        return filtered

    return accounts[:1] if len(accounts) == 1 else []


def _draw_statistics_contents() -> None:
    global _session_baselines, _session_start_times
    import PyImGui

    title_idx = int(TitleID.Ebon_Vanguard)
    tiers = TITLE_TIERS.get(TitleID.Ebon_Vanguard, [])
    now = time.time()
    accounts = _get_title_track_accounts()

    if not accounts:
        PyImGui.text(
            "No local account statistics available yet."
        )
        return

    for account in accounts:
        agent_data = getattr(account, "AgentData", None)
        titles_data = getattr(account, "TitlesData", None)

        name = str(
            getattr(agent_data, "CharacterName", "")
            or getattr(account, "AccountEmail", "")
            or "Unknown"
        )

        try:
            pts = int(
                titles_data.Titles[title_idx].CurrentPoints
            )
        except Exception:
            PyImGui.text(f"{name}: title data unavailable.")
            continue

        if name not in _session_baselines:
            _session_baselines[name] = pts
            _session_start_times[name] = now

        tier_name = "Unranked"
        tier_rank = 0
        next_required = tiers[0].required if tiers else 0

        for index, tier in enumerate(tiers):
            if pts >= tier.required:
                tier_name = tier.name
                tier_rank = index + 1
                next_required = (
                    tiers[index + 1].required
                    if index + 1 < len(tiers)
                    else tier.required
                )
            else:
                next_required = tier.required
                break

        is_maxed = bool(
            tiers and pts >= tiers[-1].required
        )
        gained = pts - _session_baselines[name]
        elapsed = now - _session_start_times[name]
        pts_hr = (
            int(gained / elapsed * 3600)
            if elapsed > 0
            else 0
        )

        tier_missing = max(next_required - pts, 0)
        progress_current = max(pts, 0)
        progress_total = max(next_required, 1)

        PyImGui.separator()
        PyImGui.text(
            f"{name}  [{tier_name} (Rank {tier_rank})]"
        )
        PyImGui.text(f"Total Points: {pts:,}")

        if is_maxed:
            PyImGui.text("Next Rank: Maxed")
            PyImGui.text("Points To Go: 0")
            PyImGui.progress_bar(
                1.0,
                -1,
                0,
                "Complete",
            )
            PyImGui.text_colored(
                "Maximum rank achieved. Title complete.",
                (0.4, 1.0, 0.4, 1.0),
            )
        else:
            PyImGui.text(
                f"Next Rank: {next_required:,}"
            )
            PyImGui.text(
                f"Points To Go: {tier_missing:,}"
            )
            fraction = min(
                progress_current / progress_total,
                1.0,
            )
            PyImGui.progress_bar(
                fraction,
                -1,
                0,
                f"{progress_current:,} / {progress_total:,}",
            )

        PyImGui.text(
            f"+{gained:,}  ({pts_hr:,}/hr)"
        )


def _draw_statistics_tab() -> None:
    import PyImGui

    if PyImGui.begin_child(
        "VanguardStatisticsTabChild",
        _EXPANDED_TAB_CHILD_SIZE,
        False,
    ):
        _draw_statistics_contents()
    PyImGui.end_child()


# endregion


# region Entry point


def main() -> None:
    global initialized

    if not initialized:
        _load_settings()

        _hero_team.load_once()

        ensure_botting_tree()
        initialized = True

    if Map.IsMapLoading():
        return

    tree = ensure_botting_tree()
    tree.tick()

    tree.UI.draw_window(
        icon_path=REFORGED_TEXTURE,
        iconwidth=96,
        main_child_dimensions=(500, 420),
        extra_tabs=[
            ("Config", _draw_config_tab),
            ("Statistics", _draw_statistics_tab),
            ("Heroes", _draw_heroes_tab),
        ],
    )


if __name__ == "__main__":
    main()

# endregion