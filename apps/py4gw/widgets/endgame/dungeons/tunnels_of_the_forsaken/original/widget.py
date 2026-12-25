import os
from typing import Callable

import PyImGui
import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import PathPoint
from py4gw.engine.bot_building.botting_tree.steps.route_points import clear_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import map_guarded_point
from py4gw.engine.bot_building.botting_tree.steps.route_points import point_steps
from py4gw.engine.bot_building.steps.behaviour_trees.constants.lists import CONSET_UPKEEPS
from py4gw.engine.bot_building.steps.behaviour_trees.constants.lists import CONSUMABLE_UPKEEPS
from py4gw.engine.bot_building.steps.behaviour_trees.consumables import BTConsumables
from py4gw.engine.bot_building.steps.behaviour_trees.items import BTItems
from py4gw.engine.bot_building.supplies.bag_check import ANY_ID_KITS
from py4gw.engine.bot_building.supplies.bag_check import BagCheck
from py4gw.engine.bot_building.supplies.bag_check import BagLimits
from py4gw.engine.bot_building.team.accounts import wait_for_all_accounts_on_map
from py4gw.engine.bot_building.team.hero_team import HeroTeam
from py4gw.engine.bot_building.team.party_mode import PartyMode
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

MODULE_NAME = 'Tunnels of the Forsaken Farm'
INI_PATH = 'Widgets/Automation/Bots/Missions/Dungeons/Tunnels of the Forsaken Farm'
INI_FILENAME = 'Tunnels_of_the_Forsaken_Farm.ini'
TEXTURE = os.path.join(PySystem.Console.get_projects_path(), 'apps', 'py4gw', 'engine', 'basics', 'assets', 'textures', 'Module_Icons', 'Tunnels of the Forsaken.png')

# ── Map IDs ──────────────────────────────────────────────────────────────────
PIKEN_SQUARE = 40
THE_BREACH   = 102
TUNNELS_LVL_1 = 880
TUNNELS_LVL_2 = 881
TUNNELS_LVL_3 = 882

# ── Quest / Dialog IDs ────────────────────────────────────────────────────────
DREAMER_AND_ZEALOT_QUEST_ID = 1461
QUEST_ACCEPT_DIALOG         = 0x85B501
QUEST_REWARD_DIALOG         = 0x85B507

# ── Important interaction positions ─────────────────────────────────────────
QUEST_NPC_POS               = (-7400., -9462.)
QUEST_REWARD_NPC_POS        = (-16098., -8626.)
DUNGEON_CHEST_POS           = (-16066., -8370.)

# ── Aggro range ($RANGE_SPELLCAST + 100 from AutoIt) ─────────────────────────
TUNNELS_AGGRO_RANGE = Range.Spellcast.value + 100.0
CROWDED_ROOMS = {(-16466.0, 15466.0), (-7110.0, 18292.0), (-6065.0, 14829.0)}

# ── Consumables ──────────────────────────────────────────────────────────────
# Same generic, non-content-locked stones Shards Of Orr's own
# UseAvailableSummoningStone() offers -- carry over only if these are actually
# in the loadout; harmless (no-op) if not carried.
SUMMON_MODEL_IDS = (30209, 37810, 31155)  # Tengu Summon, Legionnaire Summoning Crystal, Mysterious Summon
PCON_UPKEEPS = tuple((int(model_id) for model_id in CONSUMABLE_UPKEEPS if int(model_id) not in CONSET_UPKEEPS))
CONSET_RESTOCK_ITEMS: tuple[tuple[int, int], ...] = tuple(((int(model_id), 10) for model_id in CONSET_UPKEEPS))
PCON_RESTOCK_ITEMS: tuple[tuple[int, int], ...] = tuple(((int(model_id), 10) for model_id in PCON_UPKEEPS))
SUMMON_RESTOCK_ITEMS: tuple[tuple[int, int], ...] = tuple(((model_id, 10) for model_id in SUMMON_MODEL_IDS))


initialized = False
botting_tree: BottingTree | None = None

# ── Bot settings (persisted to INI) ──────────────────────────────────────────
_settings_ini = Settings(f'{INI_PATH}/{INI_FILENAME}', 'account')
_SETTINGS_SECTION = 'Settings'
_HARD_MODE_KEY = 'use_hard_mode'
_RESTOCK_CONSET_KEY = 'restock_conset'
_ACTIVATE_CONSET_KEY = 'activate_conset'
_RESTOCK_PCONS_KEY = 'restock_pcons'
_ACTIVATE_PCONS_KEY = 'activate_pcons'
_USE_SUMMONING_STONE_KEY = 'use_summoning_stone'

_use_hard_mode: bool = True
_restock_conset: bool = True
_activate_conset: bool = True
_restock_pcons: bool = True
_activate_pcons: bool = True
_use_summoning_stone: bool = True


_BOT_SCRIPT_DIR = os.path.join(PySystem.Console.get_projects_path(), "Widgets", "Automation", "Bots", "Missions", "Dungeons")  # Kept from before this was a widget, so saved files are still found.
_hero_team = HeroTeam(file=os.path.join(_BOT_SCRIPT_DIR, f"{MODULE_NAME} Heroes.json"), default_templates={})

_party_mode = PartyMode(_settings_ini, _hero_team)
_bag_limits = BagLimits(
    _settings_ini,
    kits=ANY_ID_KITS,
    keys=(
        'inventory_maintenance_enabled',
        'inventory_min_free_slots',
        'inventory_min_id_kits',
        'inventory_min_salvage_kits',
    ),
)


def _load_settings() -> None:
    global _use_hard_mode, _restock_conset, _activate_conset, _restock_pcons, _activate_pcons
    global _use_summoning_stone

    _party_mode.load_once()
    _bag_limits.load()
    _use_hard_mode = _settings_ini.get_bool(_SETTINGS_SECTION, _HARD_MODE_KEY, True)
    _restock_conset = _settings_ini.get_bool(_SETTINGS_SECTION, _RESTOCK_CONSET_KEY, True)
    _activate_conset = _settings_ini.get_bool(_SETTINGS_SECTION, _ACTIVATE_CONSET_KEY, True)
    _restock_pcons = _settings_ini.get_bool(_SETTINGS_SECTION, _RESTOCK_PCONS_KEY, True)
    _activate_pcons = _settings_ini.get_bool(_SETTINGS_SECTION, _ACTIVATE_PCONS_KEY, True)
    _use_summoning_stone = _settings_ini.get_bool(_SETTINGS_SECTION, _USE_SUMMONING_STONE_KEY, True)


def _save_settings() -> None:
    _settings_ini.set(_SETTINGS_SECTION, _HARD_MODE_KEY, _use_hard_mode)
    _settings_ini.set(_SETTINGS_SECTION, _RESTOCK_CONSET_KEY, _restock_conset)
    _settings_ini.set(_SETTINGS_SECTION, _ACTIVATE_CONSET_KEY, _activate_conset)
    _settings_ini.set(_SETTINGS_SECTION, _RESTOCK_PCONS_KEY, _restock_pcons)
    _settings_ini.set(_SETTINGS_SECTION, _ACTIVATE_PCONS_KEY, _activate_pcons)
    _settings_ini.set(_SETTINGS_SECTION, _USE_SUMMONING_STONE_KEY, _use_summoning_stone)


def _enabled_consumable_upkeeps() -> tuple[int, ...]:
    """Consumables that must be continuously maintained. Summoning stones are
    excluded -- they're one-shot items, handled separately by
    UseAvailableSummoningStone(), not the continuous upkeep service."""
    enabled: list[int] = []
    if _activate_conset:
        enabled.extend(CONSET_UPKEEPS)
    if _activate_pcons:
        enabled.extend(PCON_UPKEEPS)
    return tuple(dict.fromkeys((int(model_id) for model_id in enabled)))


def _runtime_restock_node() -> BehaviorTree:
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        items: list[tuple[int, int]] = []
        if _restock_conset:
            items.extend(CONSET_RESTOCK_ITEMS)
        if _restock_pcons:
            items.extend(PCON_RESTOCK_ITEMS)
        if _use_summoning_stone:
            items.extend(SUMMON_RESTOCK_ITEMS)
        if not items:
            return BT.Succeeder('RestockDisabled')
        return BT.RestockItemsFromList(tuple(items), allow_missing=True)

    return BT.Subtree(name='Restock Selected Consumables', subtree_fn=_build)


def UseAvailableSummoningStone() -> BehaviorTree:
    """Use the first available summoning stone once. Kept outside the continuous
    consumable upkeep service since these are one-shot items, not something to
    keep re-buffing."""
    if not _use_summoning_stone:
        return BT.Succeeder('SummoningStoneDisabled')

    stone_attempts = [
        BT.Sequence(
            name=f'Use Summoning Stone {model_id}',
            children=[BTItems.HasItemQuantity(int(model_id), 1), BTConsumables.Use(int(model_id))],
        )
        for model_id in SUMMON_MODEL_IDS
    ]
    return BT.Selector(name='Use Available Summoning Stone', children=stone_attempts + [BT.Succeeder('NoSummoningStoneAvailable')])


def _draw_bot_config() -> None:
    global _use_hard_mode
    global _restock_conset, _activate_conset
    global _restock_pcons, _activate_pcons
    global _use_summoning_stone

    changed = False
    upkeep_changed = False

    if _party_mode.draw():
        _rebuild_tree_for_party_mode()

    PyImGui.separator()

    value = PyImGui.checkbox('Hard Mode', _use_hard_mode)
    if value != _use_hard_mode:
        _use_hard_mode = value
        changed = True

    PyImGui.separator()
    PyImGui.text('Conset')

    value = PyImGui.checkbox('Restock conset from storage', _restock_conset)
    if value != _restock_conset:
        _restock_conset = value
        changed = True

    value = PyImGui.checkbox('Activate / maintain conset', _activate_conset)
    if value != _activate_conset:
        _activate_conset = value
        changed = True
        upkeep_changed = True

    PyImGui.separator()
    PyImGui.text('Personal consumables')

    value = PyImGui.checkbox('Restock pcons from storage', _restock_pcons)
    if value != _restock_pcons:
        _restock_pcons = value
        changed = True

    value = PyImGui.checkbox('Activate / maintain pcons', _activate_pcons)
    if value != _activate_pcons:
        _activate_pcons = value
        changed = True
        upkeep_changed = True

    PyImGui.separator()
    PyImGui.text('Summoning stones')

    value = PyImGui.checkbox('Use summoning stones', _use_summoning_stone)
    if value != _use_summoning_stone:
        _use_summoning_stone = value
        changed = True

    PyImGui.separator()
    PyImGui.text('Inventory maintenance')

    if _bag_limits.draw():
        _bag_limits.save()

    if changed:
        _save_settings()

    if upkeep_changed and botting_tree is not None:
        _apply_upkeep_config(botting_tree)


def _draw_help_page() -> None:
    PyImGui.text('Tunnels of the Forsaken Farm')
    PyImGui.separator()
    PyImGui.text('Requirements')
    PyImGui.separator()
    PyImGui.text('- Single Account with Heroes, or Multiboxing with real alt accounts;')
    PyImGui.text('  set in the Bot Config tab (Multiboxing needs at least one follower account,')
    PyImGui.text('  Single Account needs heroes configured on the Heroes tab).')
    PyImGui.text('- Althea the Healer must have been unlocked in a previous run.')
    PyImGui.text('- No consumables required.')
    PyImGui.text('- Hard Mode toggle available in the Bot Config tab.')
    PyImGui.separator()
    PyImGui.text('Tested Setup')
    PyImGui.separator()
    PyImGui.text('- Tested in Normal Mode only.')
    PyImGui.text('- Tested with: TaO Ranger, Panic Mesmer, Inept Mesmer, SoS Healer.')
    PyImGui.separator()
    PyImGui.text('Route')
    PyImGui.separator()
    PyImGui.text('- Travels to Piken Square, enters The Breach, then clears all 3 floors.')
    PyImGui.text('- Accepts and rewards The Dreamer and the Zealot quest automatically.')
    PyImGui.text('- Abandons and re-takes the quest at the start of each run.')
    PyImGui.separator()
    PyImGui.text('Credits')
    PyImGui.separator()
    PyImGui.text('- Original Author: GWAU2 BotsHub (Kronos, TDawg)')
    PyImGui.text('- Py4GW port by Northbound')


# ── Hero config I/O ───────────────────────────────────────────────────────────


def _party_wipe_revive_in_place_node() -> BehaviorTree:
    """Restart the in-progress planner step after a party wipe.

    Tunnels of the Forsaken auto-revives the party at an in-instance shrine at
    the start of the current floor instead of returning them to an outpost, so
    the BottingTree's stock party-wipe recovery service (which waits on
    Map.IsOutpost()) never fires and the planner just keeps ticking the step
    from wherever it left off. This watches the death/defeat flags directly:
    once they clear after a wipe, it requests a restart of whichever named
    step (e.g. 'Floor 2') was active when the wipe happened, via the same
    'restart_step_name_request' blackboard key the stock service uses.

    GW's "defeated" flag also flips momentarily when the party legitimately
    Resigns (e.g. after clearing Floor 3), which would otherwise be
    misdetected as a wipe and force-restart a dungeon step from Piken Square.
    A genuine shrine revive never changes map, while a Resign always leaves
    the dungeon, so the map id at defeat-cleared time gates the restart.
    """
    state: dict = {'active': False, 'step_name': '', 'map_id': 0}

    def _tick(node: BehaviorTree.Node) -> BehaviorTree.NodeState:
        from py4gw.engine.bot_building.Routines import Routines
        from py4gw.engine.game.Map import Map

        if not Map.IsMapReady():
            # Mid map-transition; state isn't reliable, don't act on it.
            return BehaviorTree.NodeState.RUNNING

        is_defeated = bool(
            Routines.Checks.Party.IsPartyWiped()
            or GLOBAL_CACHE.Party.IsPartyDefeated()
        )

        if not state['active']:
            if not is_defeated:
                return BehaviorTree.NodeState.RUNNING
            state['active'] = True
            state['step_name'] = str(node.blackboard.get('current_step_name', '') or '')
            state['map_id'] = Map.GetMapID()
            return BehaviorTree.NodeState.RUNNING

        if is_defeated:
            return BehaviorTree.NodeState.RUNNING

        if state['step_name'] and Map.GetMapID() == state['map_id']:
            node.blackboard['restart_step_name_request'] = state['step_name']
        state['active'] = False
        state['step_name'] = ''
        state['map_id'] = 0
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name='PartyWipeReviveInPlace',
            action_fn=_tick,
            aftercast_ms=0,
        )
    )


def _apply_upkeep_config(tree: BottingTree) -> None:
    tree.Config.ConfigureUpkeep(
        auto_inventory_handler_enabled=True,
        consumable_upkeeps=_enabled_consumable_upkeeps(),
        # The stock party-wipe recovery service waits for a return to an
        # outpost before restarting a step, but this dungeon auto-revives
        # the party at an in-instance shrine instead. Use our own
        # _party_wipe_revive_in_place_node service below instead.
        enable_party_wipe_recovery=False,
        heroai_state_logging=False,
    )


def _rebuild_tree_for_party_mode() -> None:
    """Drop the tree, so ensure_botting_tree() builds one for the new party mode."""
    global botting_tree
    if botting_tree is not None and botting_tree.IsStarted():
        botting_tree.Stop()
    botting_tree = None


def ensure_botting_tree() -> BottingTree:
    global botting_tree

    if botting_tree is None:
        multi_account = _party_mode.multibox
        botting_tree = BottingTree.Create(
            MODULE_NAME,
            main_routine=get_execution_steps(),
            routine_name='MultiAccountSequence',
            repeat=True,
            multi_account=multi_account,
            isolation_enabled=not multi_account,
            configure_fn=_apply_upkeep_config,
        )
        botting_tree.AddServiceTree('PartyWipeReviveInPlace', _party_wipe_revive_in_place_node)
        botting_tree.UI.override_draw_help(_draw_help_page)

    return botting_tree


def _abandon_quest_node() -> BehaviorTree:
    """Abandon the Dreamer and the Zealot quest so it can be re-taken next loop.
    Skips silently if DREAMER_AND_ZEALOT_QUEST_ID has not been filled in yet."""
    def _action() -> BehaviorTree.NodeState:
        if DREAMER_AND_ZEALOT_QUEST_ID > 0:
            from py4gw.engine.game.Quest import Quest
            Quest.AbandonQuest(DREAMER_AND_ZEALOT_QUEST_ID)
        return BehaviorTree.NodeState.SUCCESS

    return BehaviorTree(
        BehaviorTree.ActionNode(
            name='AbandonDreamerAndZealot',
            action_fn=_action,
            aftercast_ms=250,
        )
    )


def InventoryCheckAndMaintenance() -> BehaviorTree:
    """With heroes nobody leaves the party: the heroes would have to be added again."""

    def _leave_party(_node: BehaviorTree.Node) -> BehaviorTree:
        return BT.LeaveParty() if _party_mode.multibox else BT.Succeeder('KeepHeroes')

    def _form_party(_node: BehaviorTree.Node) -> BehaviorTree:
        return _party_mode.form_party_node() if _party_mode.multibox else BT.Succeeder('KeptHeroes')

    bags = BagCheck(
        MODULE_NAME,
        _bag_limits,
        get_tree=lambda: botting_tree,
        go_to_merchant=lambda _key: BT.Subtree('Leave Party', _leave_party),
        come_back=lambda _key: BT.Subtree('Form Party Again', _form_party),
    )
    return map_guarded_point('Inventory Check And Maintenance Map Guard', PIKEN_SQUARE, bags.check())


def InitializeBot() -> BehaviorTree:
    bot = ensure_botting_tree()
    return BT.Sequence(
        name='Initialize Bot',
        map_id_or_name=PIKEN_SQUARE,
        random_travel=True,
        hard_mode=_use_hard_mode,
        children=[
            bot.Config.Aggressive(multi_account=_party_mode.multibox, account_isolation=not _party_mode.multibox),
            _party_mode.form_party_once_node(),
            _runtime_restock_node(),
            _abandon_quest_node(),
        ],
    )


def _clear(point: PathPoint, name: str) -> BehaviorTree:
    radius = Range.Nearby.value if point in CROWDED_ROOMS else TUNNELS_AGGRO_RANGE
    return clear_point(point, name, clear_area_radius=radius, move_tolerance=150.0)


def TheBreachApproach() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    # Walk through Piken Square to the portal, then clear The Breach to the
    # Tunnels entrance.
    breach_route: list[PathPoint] = [
        (21264., 3562.),
        (18837., -919.),
        (19213., -4201.),
        (18004., -1686.),
    ]

    def _enter_the_breach() -> BehaviorTree:
        return map_guarded_point(
            'Enter The Breach Map Guard',
            PIKEN_SQUARE,
            BT.MoveAndExitMap(
                [
                    (21030., 9015.),
                    (20255., 8712.),
                    (20180., 7500.)
                ],
                THE_BREACH,
            ),
            skip_if_in_maps=(THE_BREACH, TUNNELS_LVL_1, TUNNELS_LVL_2, TUNNELS_LVL_3),
        )

    def _use_summoning_stone() -> BehaviorTree:
        return map_guarded_point('Use Summoning Stone (Breach) Map Guard', THE_BREACH, UseAvailableSummoningStone())

    def _enter_tunnels_level_1() -> BehaviorTree:
        return map_guarded_point(
            'Enter Tunnels Level 1 Map Guard',
            THE_BREACH,
            BT.MoveAndExitMap((17750., -1416.), TUNNELS_LVL_1),
            skip_if_in_maps=(TUNNELS_LVL_1, TUNNELS_LVL_2, TUNNELS_LVL_3),
        )

    return [
        ('Enter The Breach', _enter_the_breach),
        ('Use Summoning Stone (Breach)', _use_summoning_stone),
        *point_steps('Breach Kill Route', THE_BREACH, breach_route, _clear, skip_if_in_maps=(TUNNELS_LVL_1, TUNNELS_LVL_2, TUNNELS_LVL_3)),
        ('Enter Tunnels Level 1', _enter_tunnels_level_1),
    ]


def Floor1ToNPC() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    points: list[PathPoint] = [
        (-17442., -4638.),
        (-12710., -6983.),
        (-7836., -9115.),
    ]

    def _use_summoning_stone() -> BehaviorTree:
        return map_guarded_point('Use Summoning Stone (Floor 1) Map Guard', TUNNELS_LVL_1, UseAvailableSummoningStone(), skip_if_in_maps=(TUNNELS_LVL_2, TUNNELS_LVL_3))

    return [
        ('Use Summoning Stone (Floor 1)', _use_summoning_stone),
        *point_steps('Floor 1 Route A', TUNNELS_LVL_1, points, _clear, skip_if_in_maps=(TUNNELS_LVL_2, TUNNELS_LVL_3)),
    ]


def NPCQuest() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """Accept The Dreamer and the Zealot on all accounts."""
    def _build() -> BehaviorTree:
        return map_guarded_point(
            'NPC Quest Map Guard',
            TUNNELS_LVL_1,
            BT.MoveAndDialog(
                QUEST_NPC_POS,
                dialog_id=QUEST_ACCEPT_DIALOG,
                target_distance=Range.Area.value,
                multi_account=_party_mode.multibox,
                log=True,
            ),
            skip_if_in_maps=(TUNNELS_LVL_2, TUNNELS_LVL_3),
        )

    return [('NPC Quest', _build)]


def Floor1ToFloor2() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    def _point(pos: tuple[float, float], label: str, *, with_loot: bool) -> Callable[[], BehaviorTree]:
        def _build() -> BehaviorTree:
            children: list[BehaviorTree | BehaviorTree.Node] = [BT.VanquishNode([pos], clear_area_radius=TUNNELS_AGGRO_RANGE, name=label)]
            if with_loot:
                children.append(BT.LootItems())
            return map_guarded_point(label, TUNNELS_LVL_1, BT.Sequence(name=label, children=children), skip_if_in_maps=(TUNNELS_LVL_2, TUNNELS_LVL_3))
        return _build

    def _enter_tunnels_level_2() -> BehaviorTree:
        return map_guarded_point(
            'Enter Tunnels Level 2 Map Guard',
            TUNNELS_LVL_1,
            BT.MoveAndExitMap((-8687., 4700.), TUNNELS_LVL_2),
            skip_if_in_maps=(TUNNELS_LVL_2, TUNNELS_LVL_3),
        )

    return [
        ('Floor 1 to Floor 2 - Point 01', _point((-9672., -3286.), 'Floor 1 to Floor 2 - Point 01', with_loot=True)),
        ('Floor 1 to Floor 2 - Point 02', _point((-11415., -900.), 'Floor 1 to Floor 2 - Point 02', with_loot=True)),
        ('Floor 1 to Floor 2 - Point 03', _point((-10727., -304.), 'Floor 1 to Floor 2 - Point 03', with_loot=True)),
        ('Floor 1 to Floor 2 - Point 04', _point((-8618., 3132.), 'Floor 1 to Floor 2 - Point 04', with_loot=False)),
        ('Enter Tunnels Level 2', _enter_tunnels_level_2),
    ]


def Floor2() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    # Points 8, 9, 10 use RANGE_NEARBY in the original (crowded rooms).
    route: list[PathPoint] = [
        (-991.,   10963.),
        (2007.,   15561.),
        (-764.,   17454.),
        (-643.,   20296.),
        (-8922.,  21419.),
        (-17622., 19010.),
        (-18139., 17292.),
        (-16466., 15466.),
        (-7110.,  18292.),
        (-6065.,  14829.),
        (-10273., 14406.),
        (-11164., 16520.),
        (-16715.,  9618.),
        (-16748.,  5350.),
    ]

    def _use_summoning_stone() -> BehaviorTree:
        return map_guarded_point('Use Summoning Stone (Floor 2) Map Guard', TUNNELS_LVL_2, UseAvailableSummoningStone(), skip_if_in_maps=(TUNNELS_LVL_3,))

    def _enter_tunnels_level_3() -> BehaviorTree:
        return map_guarded_point(
            'Enter Tunnels Level 3 Map Guard',
            TUNNELS_LVL_2,
            BT.MoveAndExitMap((-16780., 4324.), TUNNELS_LVL_3),
            skip_if_in_maps=(TUNNELS_LVL_3,),
        )

    return [
        ('Use Summoning Stone (Floor 2)', _use_summoning_stone),
        *point_steps('Floor 2 Route', TUNNELS_LVL_2, route, _clear, skip_if_in_maps=(TUNNELS_LVL_3,)),
        ('Enter Tunnels Level 3', _enter_tunnels_level_3),
    ]


def Floor3() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    route_a: list[PathPoint] = [
        (-11162., 3309.),
        (-10127., 2505.),
        (-17353., -952.),
        (-16644., -3499.),
        (-13208., -4395.),
        (-12436., -5865.),
    ]
    route_b: list[PathPoint] = [
        (-13244., -2246.),
        (-10537., -1300.),
        (-10264., -4463.),  # Triggers the beacon
    ]
    route_c: list[PathPoint] = [
        (-9819., -1276.),
        (-7260.,  1425.),
        (-3990.,  -940.),
        (-6418., -4303.),
    ]
    route_d: list[PathPoint] = [
        (-10642., -8052.),
        (-13186., -8718.),
        (-15949., -8561.),
    ]

    def _use_summoning_stone() -> BehaviorTree:
        return map_guarded_point('Use Summoning Stone (Floor 3) Map Guard', TUNNELS_LVL_3, UseAvailableSummoningStone())

    def _route_a_loot() -> BehaviorTree:
        return map_guarded_point('Floor 3 Route A Loot Map Guard', TUNNELS_LVL_3, BT.LootItems())

    def _open_dungeon_door() -> BehaviorTree:
        return map_guarded_point('Open Dungeon Door Map Guard', TUNNELS_LVL_3, BT.MoveAndInteractWithGadget((-6442., -4281.)))

    def _collect_quest_reward() -> BehaviorTree:
        return map_guarded_point(
            'Collect Quest Reward Map Guard',
            TUNNELS_LVL_3,
            BT.MoveAndDialog(
                QUEST_REWARD_NPC_POS,
                dialog_id=QUEST_REWARD_DIALOG,
                target_distance=Range.Area.value,
                multi_account=_party_mode.multibox,
                log=True,
            ),
        )

    def _open_dungeon_chest() -> BehaviorTree:
        return map_guarded_point(
            'Open Dungeon Chest Map Guard',
            TUNNELS_LVL_3,
            BT.Sequence(
                name='Open Dungeon Chest',
                children=[
                    BT.MoveAndInteractWithGadget(DUNGEON_CHEST_POS, multi_account=_party_mode.multibox, include_self=True, log=True),
                    BT.LootItems(),
                ],
            ),
        )

    def _resign_to_piken_square() -> BehaviorTree:
        return map_guarded_point(
            'Resign To Piken Square Map Guard',
            TUNNELS_LVL_3,
            BT.Sequence(
                name='Resign To Piken Square',
                children=[
                    BT.Resign(wait_for_map_load=True, target_map_id=PIKEN_SQUARE, multi_account=_party_mode.multibox),
                    wait_for_all_accounts_on_map(PIKEN_SQUARE, name='Wait For Party Return To Piken Square'),
                ],
            ),
        )

    return [
        ('Use Summoning Stone (Floor 3)', _use_summoning_stone),
        *point_steps('Floor 3 Route A', TUNNELS_LVL_3, route_a, _clear),
        ('Floor 3 Route A Loot', _route_a_loot),
        *point_steps('Floor 3 Route B', TUNNELS_LVL_3, route_b, _clear),
        *point_steps('Floor 3 Route C', TUNNELS_LVL_3, route_c, _clear),
        ('Open Dungeon Door', _open_dungeon_door),
        *point_steps('Floor 3 Route D', TUNNELS_LVL_3, route_d, _clear),
        ('Collect Quest Reward', _collect_quest_reward),
        ('Open Dungeon Chest', _open_dungeon_chest),
        ('Resign To Piken Square', _resign_to_piken_square),
    ]


def get_execution_steps() -> list[tuple[str, Callable[[], BehaviorTree]]]:
    return [
        ('Initialize Bot', InitializeBot),
        *TheBreachApproach(),
        *Floor1ToNPC(),
        *NPCQuest(),
        *Floor1ToFloor2(),
        *Floor2(),
        *Floor3(),
        ('Inventory Check And Maintenance', InventoryCheckAndMaintenance),
    ]


def main() -> None:
    global initialized

    if not initialized:
        _load_settings()
        _hero_team.load_once()
        ensure_botting_tree()
        initialized = True

    tree = ensure_botting_tree()
    tree.tick()
    tree.UI.draw_window(icon_path=TEXTURE, extra_tabs=[('Bot Config', _draw_bot_config), ('Heroes', lambda: _hero_team.draw(slots_height=380))])


if __name__ == '__main__':
    main()
