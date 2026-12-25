from __future__ import annotations

import importlib
import os
from collections.abc import Callable
from collections.abc import Mapping
from collections.abc import Sequence
from typing import Any
from typing import TypeAlias
from typing import cast

import PyImGui
import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.BottingTree import BottingTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as RoutinesBT
from py4gw.engine.bot_building.supplies.run_supplies import RunSupplies
from py4gw.engine.game.Map import Map
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.widgets.endgame.vanquishing._shared.route_session import SessionStats
from py4gw.widgets.endgame.vanquishing._shared.route_session import action
from py4gw.widgets.endgame.vanquishing._shared.route_session import condition
from py4gw.widgets.endgame.vanquishing._shared.route_session import coordinate
from py4gw.widgets.endgame.vanquishing._shared.route_session import coordinate_path
from py4gw.widgets.endgame.vanquishing._shared.route_session import dialog_id as _dialog_id
from py4gw.widgets.endgame.vanquishing._shared.route_session import draw_session
from py4gw.widgets.endgame.vanquishing._shared.route_session import follow_model_parameters
from py4gw.widgets.endgame.vanquishing._shared.route_session import format_time
from py4gw.widgets.endgame.vanquishing._shared.route_session import integer
from py4gw.widgets.endgame.vanquishing._shared.route_session import is_plain_path
from py4gw.widgets.endgame.vanquishing._shared.route_session import isolation_enabled
from py4gw.widgets.endgame.vanquishing._shared.route_session import iter_segment_items
from py4gw.widgets.endgame.vanquishing._shared.route_session import load_transit_data

MODULE_NAME = 'PyQuishAI BT'

INI_PATH = 'Widgets/Automation/Bots/Vanquish/PyQuishAI_BT'
INI_FILENAME = 'PyQuishAI_BT.ini'
MAP_PACKAGE = 'py4gw.widgets.endgame.vanquishing._shared.routes'
TEXTURE = os.path.join(
    PySystem.Console.get_projects_path(),
    'apps', 'py4gw', 'engine', 'basics', 'assets', 'textures', 'hearts_of_the_north', 'VQ_Helmet.png',
)


# Party forming budget: how long each account gets to answer the summon and the
# invite before the step moves on.
REMOTE_PARTY_TIMEOUT_MS = 15_000

_SETTINGS_SECTION = 'Settings'
_KEY_QUEUE_ITEMS = 'VanquishQueue'

Coordinate: TypeAlias = tuple[float, float]


# Static discovery avoids scanning the source tree every frame. The map modules remain
# the source of truth for paths and map identifiers.
MAP_ROOT = os.path.join(
    PySystem.Console.get_projects_path(),
    'apps',
    'py4gw',
    'widgets',
    'endgame',
    'vanquishing',
    '_shared',
    'routes',
)


def _scan_map_catalog() -> dict[str, tuple[str, ...]]:
    """Build the region -> map catalog from the map pack on disk.

    Runs once per widget load, so adding or removing a map file only needs a
    widget reload. Regions are the subfolders, maps are their `.py` files;
    `__init__.py`, private files and `__pycache__` are skipped. An empty region
    folder is dropped so the map combo never resolves to nothing.
    """
    catalog: dict[str, tuple[str, ...]] = {}
    try:
        with os.scandir(MAP_ROOT) as region_entries:
            regions = sorted(region_entries, key=lambda entry: entry.name)
    except OSError:
        return catalog

    for region_entry in regions:
        if not region_entry.is_dir() or region_entry.name == '__pycache__':
            continue
        try:
            with os.scandir(region_entry.path) as file_entries:
                files = sorted(file_entries, key=lambda entry: entry.name)
        except OSError:
            continue
        maps = tuple(
            os.path.splitext(entry.name)[0]
            for entry in files
            if entry.is_file()
            and entry.name.endswith('.py')
            and not entry.name.startswith('_')
        )
        if maps:
            catalog[region_entry.name] = maps
    return catalog


# The map modules stay the source of truth for paths and identifiers; this index
# is only the discovery layer the UI walks.
MAP_CATALOG: dict[str, tuple[str, ...]] = _scan_map_catalog()


class VanquishDefinition:
    """Immutable-by-convention data loaded from one PyQuish map module.

    Py4GW loads widgets through a dynamic module loader which does not always
    register the module in ``sys.modules`` before executing it.  Python 3.13's
    ``@dataclass`` implementation expects that registration while resolving
    postponed annotations, and otherwise crashes during widget import with
    ``AttributeError: 'NoneType' object has no attribute '__dict__'``.

    A small explicit container avoids that loader dependency entirely.
    """

    __slots__ = (
        'region',
        'map_name',
        'outpost_id',
        'explorable_id',
        'outpost_path',
        'vanquish_path',
        'transit_ids',
        'transit_paths',
        'reverse_cleanup_passes',
        'outpost_exit_timeout_ms',
        'departure_setup',
    )

    def __init__(
        self,
        region: str,
        map_name: str,
        outpost_id: int,
        explorable_id: int,
        outpost_path: Sequence[Coordinate],
        vanquish_path: Sequence[object],
        transit_ids: Sequence[int],
        transit_paths: Sequence[Sequence[object]],
        reverse_cleanup_passes: int = 2,
        outpost_exit_timeout_ms: int | None = None,
        departure_setup: Mapping[str, object] | None = None,
    ) -> None:
        self.region = region
        self.map_name = map_name
        self.outpost_id = outpost_id
        self.explorable_id = explorable_id
        self.outpost_path: list[Coordinate] = list(outpost_path)
        self.vanquish_path: list[object] = list(vanquish_path)
        self.transit_ids: tuple[int, ...] = tuple(transit_ids)
        self.transit_paths: tuple[list[object], ...] = tuple(list(path) for path in transit_paths)
        self.reverse_cleanup_passes = max(0, min(2, int(reverse_cleanup_passes)))
        if outpost_exit_timeout_ms is not None and outpost_exit_timeout_ms <= 0:
            raise ValueError("outpost_exit_timeout_ms must be positive")
        self.outpost_exit_timeout_ms = outpost_exit_timeout_ms
        self.departure_setup = departure_setup

    @property
    def display_name(self) -> str:
        return f'{self.region.replace("_", " ")} / {self.map_name}'


REGIONS = tuple(MAP_CATALOG)
region_index = 0
map_index = 0
loaded_region_index = 0
loaded_map_index = 0
loop_runs = False
# Vanquish queue: (region, map name) entries walked one after another. Every entry
# repeats Prepare, route, sweeps and completion; a filled queue owns the plan shape and
# an empty one runs the map selected in the combos.
vanquish_queue: list[tuple[str, str]] = []
auto_loot = True
forward_clear_radius = 3000
reverse_clear_radius_1 = 10000
reverse_clear_radius_2 = 10000

# Consumable upkeep state (persisted per account, same keys as the other BTs).
_settings = Settings(f'{INI_PATH}/{INI_FILENAME}', 'account')
supplies = RunSupplies(_settings)
_settings_loaded = False

initialized = False
ini_key = ''
botting_tree: BottingTree | None = None
pending_rebuild = False
# Raised by the tree when the cleanup sweep could not finish the vanquish; the
# widget loop stops the bot from outside the tick instead of failing the step.
_stop_after_sweeps = False
last_load_error = ''
stats = SessionStats()


def _parse_queue(raw: str) -> list[tuple[str, str]]:
    """Queue entries from their stored form, dropping anything the pack cannot load.

    Entries are stored as `region|map;region|map`. The INI is user-editable and the map
    pack changes, so an entry that no longer resolves is dropped instead of breaking
    widget init or producing a plan step nobody can walk.
    """
    entries: list[tuple[str, str]] = []
    for chunk in str(raw or '').split(';'):
        region, separator, map_name = chunk.partition('|')
        region = region.strip()
        map_name = map_name.strip()
        if not separator or not region or not map_name:
            continue
        if map_name not in MAP_CATALOG.get(region, ()):
            continue
        entries.append((region, map_name))
    return entries


def _serialize_queue(entries: Sequence[tuple[str, str]]) -> str:
    return ';'.join(f'{region}|{map_name}' for region, map_name in entries)


def _load_settings() -> None:
    global _settings_loaded, vanquish_queue

    if _settings_loaded:
        return
    supplies.load()
    vanquish_queue = _parse_queue(_settings.get_str(_SETTINGS_SECTION, _KEY_QUEUE_ITEMS, ''))
    _settings_loaded = True


def _save_settings() -> None:
    _settings.set(_SETTINGS_SECTION, _KEY_QUEUE_ITEMS, _serialize_queue(vanquish_queue))


def _selected_region() -> str:
    return REGIONS[max(0, min(region_index, len(REGIONS) - 1))]


def _selected_maps() -> tuple[str, ...]:
    return MAP_CATALOG[_selected_region()]


def _selected_map() -> str:
    maps = _selected_maps()
    return maps[max(0, min(map_index, len(maps) - 1))]


# ---- Bridge config surface ---------------------------------------------------
# The bridge resolves these two by name, the same way it resolves
# `ensure_botting_tree`, so a caller never has to poke module globals: a write goes
# through the same path the Config tab uses, including the rebuild request, and is
# refused while a run is in progress for the same reason the tab disables its panel.
_BRIDGE_CONFIG_WRITABLE: tuple[str, ...] = (
    'region',
    'map',
    'loop_runs',
    'auto_loot',
    'forward_clear_radius',
    'reverse_clear_radius_1',
    'reverse_clear_radius_2',
)


def _config_error(code: str, message: str) -> dict[str, Any]:
    return {'error': {'code': code, 'message': message}}


def _config_locked() -> dict[str, Any] | None:
    """The condition the Config tab uses to disable its whole panel."""
    tree = botting_tree
    if tree is not None and tree.IsStarted():
        return _config_error(
            'locked',
            'a run is in progress; stop the bot before changing its configuration',
        )
    return None


def bridge_config_get() -> dict[str, Any]:
    """Report the configuration a bridge caller may read, and what it may write."""
    tree = botting_tree
    locked = bool(tree is not None and tree.IsStarted())
    return {
        'region': _selected_region(),
        'map': _selected_map(),
        'loop_runs': bool(loop_runs),
        'auto_loot': bool(auto_loot),
        'forward_clear_radius': int(forward_clear_radius),
        'reverse_clear_radius_1': int(reverse_clear_radius_1),
        'reverse_clear_radius_2': int(reverse_clear_radius_2),
        'regions': list(REGIONS),
        'maps': list(_selected_maps()),
        'locked': locked,
        'writable': not locked,
        'writable_keys': list(_BRIDGE_CONFIG_WRITABLE),
    }


def bridge_config_set(values: dict[str, Any] | None) -> dict[str, Any]:
    """Apply a subset of the writable keys, or refuse with a reason.

    Every value is validated before anything is applied, so a call that names an
    unknown region leaves the configuration untouched instead of half-written. The
    order mirrors the Config tab: a region change resets the map to the first one,
    and anything that alters the plan asks for a rebuild.
    """
    global region_index
    global map_index
    global loop_runs
    global auto_loot
    global forward_clear_radius
    global reverse_clear_radius_1
    global reverse_clear_radius_2

    changes = dict(values or {})
    unknown = sorted(key for key in changes if key not in _BRIDGE_CONFIG_WRITABLE)
    if unknown:
        return _config_error(
            'unknown_key',
            f"not writable: {', '.join(unknown)}; writable: {', '.join(_BRIDGE_CONFIG_WRITABLE)}",
        )

    refused = _config_locked()
    if refused is not None:
        return refused

    current_region = _selected_region()
    region = str(changes.get('region', current_region) or '')
    if region not in REGIONS:
        return _config_error(
            'unknown_region',
            f"{region!r} is not a region; regions: {', '.join(REGIONS)}",
        )

    maps = list(MAP_CATALOG.get(region, ()))
    if 'map' in changes:
        map_name = str(changes.get('map') or '')
    elif region == current_region:
        map_name = _selected_map()
    else:
        map_name = maps[0] if maps else ''
    if map_name and map_name not in maps:
        return _config_error(
            'unknown_map',
            f"{map_name!r} is not in {region}; maps: {', '.join(maps)}",
        )

    radii: dict[str, int] = {}
    for key in ('forward_clear_radius', 'reverse_clear_radius_1', 'reverse_clear_radius_2'):
        if key not in changes:
            continue
        try:
            radii[key] = max(1200, min(10000, int(changes[key])))
        except (TypeError, ValueError):
            return _config_error('invalid_value', f'{key} must be an integer')

    if 'region' in changes:
        region_index = REGIONS.index(region)
        map_index = 0
    if map_name:
        map_index = maps.index(map_name)
    if 'loop_runs' in changes:
        loop_runs = bool(changes['loop_runs'])
    if 'auto_loot' in changes:
        auto_loot = bool(changes['auto_loot'])
    for key, value in radii.items():
        if key == 'forward_clear_radius':
            forward_clear_radius = value
        elif key == 'reverse_clear_radius_1':
            reverse_clear_radius_1 = value
        else:
            reverse_clear_radius_2 = value

    _request_rebuild()
    return bridge_config_get()


def load_definition(region: str, map_name: str) -> VanquishDefinition:
    """Load one map module by name, whoever picked it.

    Split out of `load_selected_definition` so the queue can load every entry it holds
    without moving the combos in the Config tab.
    """
    module_name = f'{MAP_PACKAGE}.{region}.{map_name}'
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as error:
        missing_name = str(error.name or '')
        if missing_name and (
            missing_name == module_name
            or module_name.startswith(f'{missing_name}.')
        ):
            raise ValueError(
                f'Missing PyQuish map module: {region}/{map_name}.py. '
                f'Copy the NF_Desolation map pack into {MAP_PACKAGE.replace(".", "/")}.'
            ) from error
        raise

    ids = getattr(module, f'{map_name}_ids', None)
    if not isinstance(ids, Mapping):
        # Compatibility with two legacy map files whose ID dictionary had an
        # unrelated variable name. The supplied hotfixes correct them, while
        # this fallback makes the BT script tolerant of an older map folder.
        candidates = [
            value
            for key, value in vars(module).items()
            if key.endswith('_ids') and isinstance(value, Mapping)
        ]
        if len(candidates) != 1:
            raise ValueError(f'No unambiguous ID dictionary found for {region}/{map_name}.')
        ids = candidates[0]

    outpost_id = int(ids.get('outpost_id', 0) or 0)
    explorable_id = int(ids.get('map_id', 0) or 0)
    outpost_path = list(getattr(module, f'{map_name}_outpost_path', ()) or ())
    vanquish_path = list(getattr(module, map_name, ()) or ())
    transit_ids, transit_paths = load_transit_data(module, map_name)
    departure_setup = getattr(module, f'{map_name}_departure_setup', None)
    if departure_setup is not None and not isinstance(departure_setup, Mapping):
        raise ValueError(f'{map_name}_departure_setup must be a mapping.')

    if outpost_id <= 0:
        raise ValueError(f'Invalid outpost ID for {region}/{map_name}.')
    if not vanquish_path:
        raise ValueError(f'No vanquish path found for {region}/{map_name}.')

    return VanquishDefinition(
        region=region,
        map_name=map_name,
        outpost_id=outpost_id,
        explorable_id=explorable_id,
        outpost_path=outpost_path,
        vanquish_path=vanquish_path,
        transit_ids=transit_ids,
        transit_paths=transit_paths,
        reverse_cleanup_passes=integer(cast(Mapping[str, object], ids).get('reverse_cleanup_passes', 2), 'reverse_cleanup_passes'),
        outpost_exit_timeout_ms=integer(cast(Mapping[str, object], ids)['outpost_exit_timeout_ms'], 'outpost_exit_timeout_ms') if 'outpost_exit_timeout_ms' in ids else None,
        departure_setup=cast(Mapping[str, object] | None, departure_setup),
    )


def load_selected_definition() -> VanquishDefinition:
    return load_definition(_selected_region(), _selected_map())


def _vanquish_completed() -> bool:
    if not (Map.IsExplorable() and Map.IsVanquishable()):
        return False

    # The world context briefly reports 0 killed / 0 remaining while some
    # explorable maps are still initializing.  Map.IsVanquishCompleted()
    # only checks ``foes_to_kill == 0`` and therefore returns a false positive
    # during that window, which would skip every named route point instantly.
    foes_killed = int(Map.GetFoesKilled() or 0)
    foes_remaining = int(Map.GetFoesToKill() or 0)
    counter_initialized = (foes_killed + foes_remaining) > 0
    return bool(
        counter_initialized
        and foes_remaining == 0
        and Map.IsVanquishCompleted()
    )


def _completed_condition(name: str = 'VanquishCompleted') -> BehaviorTree:
    return condition(name, _vanquish_completed)


def _skip_if_completed(child: BehaviorTree, name: str) -> BehaviorTree:
    return BT.Selector(
        name=f'SkipIfCompleted:{name}',
        children=[
            _completed_condition(name=f'AlreadyCompleted:{name}'),
            child,
        ],
    )


def _blessing_parameters(region: str) -> tuple[str | None, int]:
    if region == 'Factions_EchovaldForest':
        return 'kurzick', 0x86
    if region == 'Factions_TheJadeSea':
        return 'luxon', 0x86
    if region.startswith('Factions_'):
        return None, 0x86
    if region.startswith('NF_'):
        return None, 0x85
    if region.startswith('EOTN_'):
        return None, 0x84
    return None, 0x86


def _norn_blessing(record: Mapping[str, object], field_name: str) -> BehaviorTree:
    """Build the library Norn-challenge blessing from a baked route record."""
    mode = str(record.get('interaction_mode', '')).strip().lower()
    if mode != 'norn_challenge':
        raise ValueError(f'{field_name}: unsupported interaction_mode {mode!r}.')
    approach = record.get('player_approach_xy', record.get('target_xy'))
    model_id = record.get('model_id')
    effect_ids = record.get('effect_ids')
    return BT.TakeBlessing(
        pos=coordinate(approach, f'{field_name}.player_approach_xy'),
        norn_challenge=True,
        target_xy=coordinate(record.get('target_xy'), f'{field_name}.target_xy'),
        encoded_name=str(record.get('encoded_name') or '') or None,
        model_id=model_id if isinstance(model_id, int) else None,
        effect_ids=(
            tuple(int(effect_id) for effect_id in effect_ids)
            if isinstance(effect_ids, Sequence)
            else BT.NORN_HUNTING_PARTY_EFFECT_IDS
        ),
        log=True,
    )


def _route_number(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{field_name} must be numeric.')
    return float(value)


def _build_keyword_action(
    definition: VanquishDefinition,
    key: str,
    value: object,
    clear_radius: float,
    combat_path: bool,
    skip_when_completed: bool,
) -> list[BehaviorTree]:
    children: list[BehaviorTree] = []

    if key == 'path':
        path = coordinate_path(value, 'path')
        if combat_path:
            for point_index, point in enumerate(path):
                child = BT.VanquishNode(
                    [point],
                    clear_area_radius=clear_radius,
                    flag_heroes_to_waypoint=False,
                    name=f'VanquishPoint:{point_index}',
                    log=False,
                )
                if skip_when_completed:
                    child = _skip_if_completed(child, f'PathPoint:{point_index}')
                children.append(child)
        elif path:
            children.append(BT.Move(path, pause_on_combat=True, log=False))
        return children

    if key == 'literal_path':
        path = coordinate_path(value, 'literal_path')
        if not path:
            return children
        child = BT.MoveDirect(path, pause_on_combat=True, strict_path=True, log=False)
    elif key in ('face_hold', 'boundary_face_hold'):
        if not isinstance(value, Mapping):
            raise ValueError(f'{key} requires a mapping.')
        data = cast(Mapping[str, object], value)
        position = coordinate(data.get('xy'), f'{key}.xy')
        hold_ms = integer(data.get('hold_ms', 1000), f'{key}.hold_ms')
        position_tolerance = _route_number(data.get('position_tolerance', 25.0), f'{key}.position_tolerance')
        angle_tolerance = _route_number(data.get('angle_tolerance', 0.08), f'{key}.angle_tolerance')
        child = BT.FaceAndHold(
            position,
            facing_angle=_route_number(data.get('facing_angle'), 'face_hold.facing_angle') if key == 'face_hold' else None,
            facing_move_position=coordinate(data.get('facing_move_xy'), 'boundary_face_hold.facing_move_xy') if key == 'boundary_face_hold' else None,
            hold_ms=hold_ms, position_tolerance=position_tolerance,
            angle_tolerance=angle_tolerance,
        )
    elif key == 'vanquish_status':
        child = action(f'VanquishStatus:{value}', lambda: _log_vanquish_status(value))
    elif key in ('bless', 'norn_blessing') and isinstance(value, Mapping):
        child = _norn_blessing(cast(Mapping[str, object], value), key)
    elif key == 'bless':
        faction, dialog_id = _blessing_parameters(definition.region)
        child = BT.TakeBlessing(
            pos=coordinate(value, 'bless'),
            faction=faction,
            blessing_dialog_id=dialog_id,
            multi_account=True,
            log=True,
        )
    elif key == 'gadget':
        child = BT.MoveAndInteractWithGadget(
            pos=coordinate(value, 'gadget'),
            interaction_count=1,
            multi_account=True,
            log=True,
        )
    elif key == 'npc':
        child = BT.MoveAndInteract(
            pos=coordinate(value, 'npc'),
            target_distance=Range.Nearby.value,
            log=True,
        )
    elif key == 'dialog':
        child = BT.SendDialog(dialog_id=_dialog_id(value), multi_account=True, log=True)
    elif key == 'wait':
        child = BT.Wait(duration_ms=integer(value, 'wait'), log=False)
    elif key == 'map':
        child = BT.WaitForMapLoad(map_id=integer(value, 'map'), timeout_ms=45_000)
    elif key == 'dropbundle':
        child = BT.DropBundle(log=True)
    elif key == 'followmodel':
        model_id, follow_range, timeout_ms = follow_model_parameters(value)
        child = BT.FollowModel(
            modelID_or_encStr=model_id,
            follow_range=follow_range,
            timeout_ms=timeout_ms,
            log=True,
        )
    else:
        raise ValueError(f'Unsupported PyQuish map keyword: {key!r}.')

    if skip_when_completed:
        child = _skip_if_completed(child, key)
    children.append(child)
    return children


def _build_path_tree(
    definition: VanquishDefinition,
    path: Sequence[object],
    *,
    name: str,
    clear_radius: float,
    combat_path: bool,
    skip_when_completed: bool,
) -> BehaviorTree:
    children: list[BehaviorTree] = []

    if is_plain_path(path):
        children.extend(
            _build_keyword_action(
                definition,
                'path',
                path,
                clear_radius,
                combat_path,
                skip_when_completed,
            )
        )
    else:
        for segment in path:
            for key, value in iter_segment_items(segment):
                children.extend(
                    _build_keyword_action(
                        definition,
                        key,
                        value,
                        clear_radius,
                        combat_path,
                        skip_when_completed,
                    )
                )

    if not children:
        return BT.Succeeder(name=f'{name}:Empty')
    return BT.Sequence(name=name, children=children)


def _hold_is_forward_only(key: str, value: object) -> bool:
    return key in ('face_hold', 'boundary_face_hold') and isinstance(value, Mapping) and bool(cast(Mapping[str, object], value).get('forward_only', False))


def _reverse_path(path: Sequence[object]) -> list[object]:
    if is_plain_path(path):
        return list(reversed(path))

    reversed_segments: list[object] = []
    for segment in reversed(path):
        items = list(reversed(iter_segment_items(segment)))
        reversed_items = [
            (key, list(reversed(value)) if key in ('path', 'literal_path') and isinstance(value, Sequence) else value)
            for key, value in items
            if not _hold_is_forward_only(key, value)
        ]
        reversed_segments.append(reversed_items)
    return reversed_segments


def _build_transit_tree(definition: VanquishDefinition) -> BehaviorTree:
    children: list[BehaviorTree] = []

    if definition.outpost_path:
        first_target = definition.explorable_id
        if definition.transit_ids and definition.transit_ids[0] > 0:
            first_target = definition.transit_ids[0]
        if first_target <= 0:
            raise ValueError(f'No target map ID for the outpost exit of {definition.display_name}.')
        children.append(
            BT.MoveAndExitMap(
                definition.outpost_path,
                target_map_id=first_target,
                timeout_ms=definition.outpost_exit_timeout_ms if definition.outpost_exit_timeout_ms is not None else 45_000,
                log=True,
            )
        )

    for index, transit_path in enumerate(definition.transit_paths):
        next_map_id = definition.explorable_id
        if index + 1 < len(definition.transit_ids) and definition.transit_ids[index + 1] > 0:
            next_map_id = definition.transit_ids[index + 1]

        if is_plain_path(transit_path) and next_map_id > 0:
            transit_move_path = coordinate_path(transit_path, f'transit path {index + 1}')
            children.append(
                BT.MoveAndExitMap(
                    transit_move_path,
                    target_map_id=next_map_id,
                    timeout_ms=45_000,
                    log=True,
                )
            )
            continue

        children.append(
            _build_path_tree(
                definition,
                transit_path,
                name=f'TransitPath:{index + 1}',
                clear_radius=0.0,
                combat_path=False,
                skip_when_completed=False,
            )
        )
        if next_map_id > 0:
            children.append(BT.WaitForMapLoad(map_id=next_map_id, timeout_ms=45_000))

    if not children:
        return BT.Succeeder(name='NoTransitRequired')
    return BT.Sequence(name='TravelToVanquishMap', children=children)


def _mark_run_started() -> BehaviorTree.NodeState:
    stats.start_run()
    PySystem.Console.Log(
        MODULE_NAME,
        f'Starting vanquish: {_selected_region()}/{_selected_map()}.',
        PySystem.Console.MessageType.Info,
    )
    return BehaviorTree.NodeState.SUCCESS


def _mark_run_completed() -> BehaviorTree.NodeState:
    duration = stats.complete_run()
    PySystem.Console.Log(
        MODULE_NAME,
        f'Vanquish completed in {format_time(duration)}.',
        PySystem.Console.MessageType.Success,
    )
    return BehaviorTree.NodeState.SUCCESS


def _build_completion_fallback() -> BehaviorTree:
    """Stop the bot when the vanquish is still incomplete after both sweeps."""
    return BT.Sequence(
        name='VanquishIncomplete',
        children=[
            BT.LogMessage(
                message=(
                    'The vanquish is still incomplete after the configured cleanup '
                    'sweeps. Stopping the bot.'
                ),
                module_name=MODULE_NAME,
            ),
            action('RequestBotStop', _request_bot_stop),
        ],
    )


def _departure_error(message: str) -> BehaviorTree:
    PySystem.Console.Log(MODULE_NAME, message, PySystem.Console.MessageType.Error)
    return BT.Failer(name='DepartureFailed')


def _party_henchman_names() -> set[str]:
    from py4gw.engine.game.Agent import Agent
    from py4gw.engine.game.Party import Party

    return {
        Agent.GetEncNameStrByID(member.agent_id, literal=True)
        for member in Party.GetHenchmen()
    }


def _build_departure_tree(setup: Mapping[str, object]) -> BehaviorTree:
    """Prepare a route-supplied departure party before the normal transit.

    Some maps need a party that can only be built elsewhere (Plains of Jarin:
    eight members prepared in Dajkah Inlet). The route's ``<map>_departure_setup``
    names the preparation outpost, the expected players/heroes, the captured
    henchmen, a walk path and the NPC whose dialog takes the party onward. This
    travels there, hires the missing henchmen, walks to the NPC, takes its
    dialog and checks the party arrived intact.
    """
    from py4gw.engine.game.Agent import Agent
    from py4gw.engine.game.Party import Party

    name = str(setup.get('name') or 'Departure')
    prepare_map_id = integer(setup.get('prepare_map_id'), 'departure_setup.prepare_map_id')
    player_count = integer(setup.get('player_count'), 'departure_setup.player_count')
    hero_count = integer(setup.get('hero_count'), 'departure_setup.hero_count')
    path = coordinate_path(setup.get('path'), 'departure_setup.path')
    raw_henchmen = setup.get('henchmen')
    if not isinstance(raw_henchmen, Sequence) or isinstance(raw_henchmen, (str, bytes)):
        raise ValueError('departure_setup.henchmen must be a sequence of encoded names.')
    henchmen = tuple(str(identity) for identity in raw_henchmen)
    if not henchmen or len(set(henchmen)) != len(henchmen):
        raise ValueError('departure_setup.henchmen must be non-empty and unique.')
    entry = setup.get('map_entry')
    if not isinstance(entry, Mapping):
        raise ValueError('departure_setup.map_entry must be a mapping.')
    entry = cast(Mapping[str, object], entry)
    npc_name = str(entry.get('encoded_name') or '')
    if not npc_name:
        raise ValueError('departure_setup.map_entry.encoded_name is required.')
    positions = entry.get('button_positions', (0,))
    if not isinstance(positions, Sequence) or len(positions) != 1:
        raise ValueError('departure_setup.map_entry.button_positions must hold one button.')
    button = integer(positions[0], 'departure_setup.map_entry.button_positions[0]')
    expected_map_id = integer(entry.get('expected_map_id'), 'departure_setup.map_entry.expected_map_id')
    timeout_ms = integer(entry.get('timeout_ms', 120_000), 'departure_setup.map_entry.timeout_ms')
    if prepare_map_id <= 0 or expected_map_id <= 0 or player_count <= 0 or hero_count < 0 or button < 0:
        raise ValueError('departure_setup has invalid map ids, party counts or button.')

    def party_matches() -> bool:
        return bool(
            Party.IsPartyLoaded()
            and Party.GetPlayerCount() == player_count
            and Party.GetHeroCount() == hero_count
            and Party.GetHenchmanCount() == len(henchmen)
            and _party_henchman_names() == set(henchmen)
        )

    def require_party(map_id: int, label: str) -> BehaviorTree.NodeState:
        if Map.GetMapID() == map_id and party_matches():
            return BehaviorTree.NodeState.SUCCESS
        PySystem.Console.Log(
            MODULE_NAME,
            f'{name}: {label}: party is not the expected {player_count} player(s), '
            f'{hero_count} hero(es) and {len(henchmen)} captured henchmen in map {map_id}.',
            PySystem.Console.MessageType.Error,
        )
        return BehaviorTree.NodeState.FAILURE

    def hire_tree(_node: BehaviorTree.Node) -> BehaviorTree:
        if (
            Map.GetMapID() != prepare_map_id
            or Party.GetPlayerCount() != player_count
            or Party.GetHeroCount() != hero_count
        ):
            return _departure_error(f'{name}: preparation map or starting party is incorrect.')
        existing = _party_henchman_names()
        if not existing <= set(henchmen):
            return _departure_error(f'{name}: remove unrelated henchmen before departure.')
        to_hire: list[int] = []
        for identity in henchmen:
            if identity in existing:
                continue
            agent_id = int(Agent.GetAgentIDByEncString(identity) or 0)
            if agent_id == 0:
                return _departure_error(f'{name}: a required henchman was not found.')
            to_hire.append(agent_id)
        children: list[BehaviorTree] = []
        if to_hire:
            children.append(RoutinesBT.Party.LoadParty(henchman_ids=to_hire, log=True))
        children.append(
            BehaviorTree(
                BehaviorTree.WaitUntilNode(
                    condition_fn=party_matches,
                    throttle_interval_ms=100,
                    timeout_ms=10_000,
                    name='WaitForDepartureParty',
                )
            )
        )
        return BT.Sequence(name=f'{name}: hire', children=children)

    return BT.Sequence(
        name=name,
        children=[
            BT.Travel(target_map_id=prepare_map_id),
            BT.WaitForMapLoad(map_id=prepare_map_id),
            BT.Subtree(name=f'{name}: hire party', subtree_fn=hire_tree),
            BT.MoveDirect(path, pause_on_combat=False),
            action('VerifyPartyBeforeDeparture', lambda: require_party(prepare_map_id, 'before departure')),
            BT.MoveAndAutoDialogByModelID(modelID_or_encStr=npc_name, button_number=button, log=True),
            BT.WaitForMapLoad(map_id=expected_map_id, timeout_ms=timeout_ms),
            action('VerifyPartyAfterDeparture', lambda: require_party(expected_map_id, 'after departure')),
        ],
    )


def _build_run_preparation(definition: VanquishDefinition) -> BehaviorTree:
    children: list[BehaviorTree] = [
        ensure_botting_tree().Config.Aggressive(
            # `AggressiveTree` resolves isolation as `not multi_account`, so the flag has
            # to stay True here and in every node that acts on the whole party: with
            # `multi_account=False` Account Isolation turns on, the shared-memory gate
            # drops the party traffic and `_build_form_party` skips itself, leaving the
            # run working the map with the leader alone.
            multi_account=True,
            auto_loot=auto_loot,
            resurrection_scroll=False,
        ),
    ]

    children += supplies.steps()

    children.append(action('RecordRunStart', _mark_run_started))
    if definition.departure_setup is not None:
        children.append(_build_departure_tree(definition.departure_setup))
    children.append(_build_transit_tree(definition))

    return BT.Sequence(
        name=f'Prepare:{definition.map_name}',
        map_id_or_name=definition.outpost_id,
        hard_mode=True,
        children=children,
    )


def _build_forward_point(
    definition: VanquishDefinition,
    point: Coordinate,
    point_number: int,
) -> BehaviorTree:
    child = BT.VanquishNode(
        [point],
        clear_area_radius=float(forward_clear_radius),
        flag_heroes_to_waypoint=False,
        name=f'ForwardPoint:{point_number}',
        log=False,
    )
    return _skip_if_completed(child, f'ForwardPoint:{point_number}')


def _build_forward_action(
    definition: VanquishDefinition,
    key: str,
    value: object,
    action_number: int,
) -> BehaviorTree:
    children = _build_keyword_action(
        definition,
        key,
        value,
        clear_radius=float(forward_clear_radius),
        combat_path=True,
        skip_when_completed=True,
    )
    if not children:
        return BT.Succeeder(name=f'ForwardAction:{action_number}:Empty')
    return BT.Sequence(
        name=f'ForwardAction:{action_number}:{key}',
        children=children,
    )


def _log_vanquish_status(label: object) -> BehaviorTree.NodeState:
    PySystem.Console.Log(
        MODULE_NAME,
        f'VQ_CLEANUP_CHECKPOINT label={str(label)!r}; '
        f'foes_killed={int(Map.GetFoesKilled() or 0)}; '
        f'foes_remaining={int(Map.GetFoesToKill() or 0)}',
        PySystem.Console.MessageType.Info,
    )
    return BehaviorTree.NodeState.SUCCESS


def _build_cleanup_sweeps(definition: VanquishDefinition) -> BehaviorTree:
    children: list[BehaviorTree] = [_completed_condition('CompletedAfterForwardPass')]
    reverse_path = _reverse_path(definition.vanquish_path)
    radii = (reverse_clear_radius_1, reverse_clear_radius_2)
    for index in range(definition.reverse_cleanup_passes):
        number = index + 1
        sweep = _build_path_tree(
            definition, reverse_path, name=f'ReverseVanquishPass{number}',
            clear_radius=float(radii[index]), combat_path=True,
            skip_when_completed=True,
        )
        result = _completed_condition(f'CompletedAfterReversePass{number}')
        if number == definition.reverse_cleanup_passes:
            result = BT.Selector(
                name='ValidateFinalSweep',
                children=[result, _build_completion_fallback()],
            )
        children.append(BT.Sequence(
            name=f'ReverseSweep{number}', children=[sweep, result],
        ))
    if definition.reverse_cleanup_passes == 0:
        children.append(_build_completion_fallback())
    return BT.Selector(name='CompleteOrSweepAgain', children=children)


def _build_run_completion(
    definition: VanquishDefinition,
    is_last_queue_entry: bool = True,
) -> BehaviorTree:
    """Record the run and resign only when the party still has to be in an outpost.

    A single-map run keeps its trip back. A queue needs it between entries, because the
    next Prepare has to travel from an outpost, and only keeps it on the last entry when
    the loop repeats; otherwise the party stays in the map it just cleared.
    """
    children: list[BehaviorTree] = [action('RecordRunCompletion', _mark_run_completed)]
    if vanquish_queue:
        needs_outpost = bool(loop_runs or not is_last_queue_entry)
    else:
        needs_outpost = True
    if needs_outpost:
        children.append(
            BT.Resign(
                wait_for_map_load=True,
                target_map_id=definition.outpost_id,
                multi_account=True,
                log=True,
            )
        )
    return BT.Sequence(
        name=f'Complete:{definition.map_name}',
        children=children,
    )


def _build_form_party() -> BehaviorTree:
    """Disband, gather the group on the leader's map and invite everyone back.

    `BT.CreateParty(multibox_invite=True)` is the owning wrapper for this flow:
    `LeaveParty` first, then `SummonAllAccounts` for the accounts that are on a
    different map (it travels them to the leader's outpost, or to the guild hall
    when the leader is in one), and finally `InviteAllAccounts`. Running it as the
    first step means every run starts from a known party state instead of
    inheriting whatever the previous run left behind.

    Skipped when `Account Isolation` is enabled: the shared-memory gate refuses
    messages between accounts that are not in the same party or isolation group,
    so with no party yet the summon and invite would be dropped (each refusal
    logs a warning and returns -1, so the step would silently do nothing) while
    the local `LeaveParty` still disbanded whatever was left.
    """

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        if isolation_enabled(botting_tree):
            return BT.Succeeder('Form Party Skipped: Account Isolation')
        return BT.CreateParty(
            multibox_invite=True,
            timeout_ms=REMOTE_PARTY_TIMEOUT_MS,
            poll_interval_ms=100,
            log=True,
        )

    return BT.Subtree(name='Form Party', subtree_fn=_build)


def _route_steps(
    definition: VanquishDefinition,
    suffix: str = '',
) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """Points and actions of one route, named so a queued plan stays unique.

    The planner restarts steps by name, so a queue that repeats the same route steps
    for several maps has to carry the map in every name. `suffix` is empty for a
    single-map run, which keeps the names that run has always used.
    """
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = []

    point_number = 0
    action_number = 0
    path_items: list[tuple[str, object]] = []
    if is_plain_path(definition.vanquish_path):
        path_items.append(('path', definition.vanquish_path))
    else:
        for segment in definition.vanquish_path:
            path_items.extend(iter_segment_items(segment))

    for key, value in path_items:
        if key == 'path':
            points = coordinate_path(value, 'vanquish path')
            for point in points:
                point_number += 1
                current_point_number = point_number
                steps.append(
                    (
                        f'Point {current_point_number}{suffix}',
                        lambda definition=definition, point=point, point_number=current_point_number: _build_forward_point(
                            definition,
                            point,
                            point_number,
                        ),
                    )
                )
            continue

        action_number += 1
        current_action_number = action_number
        steps.append(
            (
                f'Action {current_action_number}: {key}{suffix}',
                lambda definition=definition, key=key, value=value, action_number=current_action_number: _build_forward_action(
                    definition,
                    key,
                    value,
                    action_number,
                ),
            )
        )

    return steps


def get_execution_steps(definition: VanquishDefinition) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = [
        # Party first: staging and preparation both assume the group is formed.
        ('Form Party', _build_form_party),
        (
            f'Prepare {definition.map_name}',
            lambda definition=definition: _build_run_preparation(definition),
        ),
    ]
    steps.extend(_route_steps(definition))
    steps.extend(
        [
            (
                'Cleanup sweeps',
                lambda definition=definition: _build_cleanup_sweeps(definition),
            ),
            (
                'Complete and return',
                lambda definition=definition: _build_run_completion(definition),
            ),
        ]
    )
    return steps


def _queue_definitions() -> list[VanquishDefinition]:
    """Definitions for the queue, in order, one per route map.

    Two pack files can describe the same map, and a repeated route map would produce
    duplicate planner step names, which is exactly what the restart-by-name logic
    cannot tell apart.
    """
    definitions: list[VanquishDefinition] = []
    seen: set[int] = set()
    for region, map_name in vanquish_queue:
        definition = load_definition(region, map_name)
        route_map_id = int(definition.explorable_id or definition.outpost_id)
        if route_map_id in seen:
            continue
        seen.add(route_map_id)
        definitions.append(definition)
    if not definitions:
        raise ValueError('The vanquish queue is empty: add at least one map in Config.')
    return definitions


def _queue_entry_steps(
    definition: VanquishDefinition,
    is_last_queue_entry: bool,
) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """Prepare, walk, sweep and complete one queued map.

    Every step carries the map name: the queue repeats the same four steps per entry
    and the planner restarts steps by name, so two entries cannot share one.
    """
    suffix = f' (map {int(definition.explorable_id or definition.outpost_id)})'
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = [
        (
            f'Prepare {definition.map_name}',
            lambda definition=definition: _build_run_preparation(definition),
        )
    ]
    steps.extend(_route_steps(definition, suffix))
    steps.append(
        (
            f'Cleanup sweeps {definition.map_name}',
            lambda definition=definition: _build_cleanup_sweeps(definition),
        )
    )
    steps.append(
        (
            f'Complete and return {definition.map_name}',
            lambda definition=definition, is_last_queue_entry=is_last_queue_entry: _build_run_completion(
                definition,
                is_last_queue_entry,
            ),
        )
    )
    return steps


def get_queue_execution_steps(
    definitions: Sequence[VanquishDefinition],
) -> list[tuple[str, Callable[[], BehaviorTree]]]:
    """One plan for the whole queue: form the party once, then one vanquish per entry."""
    steps: list[tuple[str, Callable[[], BehaviorTree]]] = [
        # Forming the party once is enough: a queue entry only resigns to an outpost,
        # it never disbands.
        ('Form Party', _build_form_party),
    ]
    last_index = len(definitions) - 1
    for index, definition in enumerate(definitions):
        steps.extend(
            _queue_entry_steps(
                definition,
                is_last_queue_entry=index == last_index,
            )
        )
    return steps


def _configure_upkeep(tree: BottingTree) -> None:
    """Push the run configuration and the consumable upkeep service.

    Called once at creation and again whenever a consumables toggle changes;
    `ConfigureUpkeep` only replaces the upkeep trees, so it does not disturb a
    running planner (the same runtime-reconfigure pattern the Reputation Farmer
    and Shards Of Orr BTs use).
    """
    tree.Config.ConfigureUpkeep(
        looting_enabled=auto_loot,
        resurrection_scroll=False,
        enable_party_wipe_recovery=True,
        heroai_state_logging=True,
        heroai_state_log_interval_ms=5000,
        consumable_upkeeps=supplies.upkeeps(),
    )


def ensure_botting_tree() -> BottingTree:
    global botting_tree
    global last_load_error
    global loaded_region_index
    global loaded_map_index

    if botting_tree is None:
        # A filled queue owns the plan shape; an empty one runs the selected map.
        if vanquish_queue:
            steps = get_queue_execution_steps(_queue_definitions())
        else:
            steps = get_execution_steps(load_selected_definition())
        last_load_error = ''
        botting_tree = BottingTree.Create(
            MODULE_NAME,
            main_routine=steps,
            routine_name='PyQuishAISequence',
            repeat=loop_runs,
            reset=False,
            multi_account=True,
            auto_loot=auto_loot,
            configure_fn=_configure_upkeep,
        )
        botting_tree.UI.override_draw_help(_draw_help)
        loaded_region_index = region_index
        loaded_map_index = map_index

    return botting_tree


def _request_rebuild() -> None:
    global pending_rebuild
    pending_rebuild = True


def _request_bot_stop() -> BehaviorTree.NodeState:
    """Ask the widget loop to stop the bot and keep the step alive until it does.

    Returning RUNNING instead of failing is deliberate: a failure would make the
    planner restart the current named step, and the stop has to run outside the
    tree tick so `BottingTree.Stop` can reset the tree and restore the account
    state safely.
    """
    global _stop_after_sweeps
    _stop_after_sweeps = True
    return BehaviorTree.NodeState.RUNNING


def _apply_pending_stop() -> None:
    """Stop the bot when the tree requested it, outside of the tree tick."""
    global _stop_after_sweeps
    if not _stop_after_sweeps:
        return
    _stop_after_sweeps = False
    if botting_tree is None:
        return
    botting_tree.Stop()
    PySystem.Console.Log(
        MODULE_NAME,
        'Vanquish incomplete after both cleanup sweeps. Bot stopped.',
        PySystem.Console.MessageType.Warning,
    )


def _apply_pending_rebuild() -> None:
    global botting_tree
    global pending_rebuild
    global last_load_error
    global region_index
    global map_index

    if not pending_rebuild:
        return
    if botting_tree is not None and botting_tree.IsStarted():
        return

    previous_tree = botting_tree
    attempted_region = _selected_region()
    attempted_map = _selected_map()
    if previous_tree is not None:
        previous_tree.Stop()
    botting_tree = None
    pending_rebuild = False

    try:
        ensure_botting_tree()
    except Exception as error:
        botting_tree = previous_tree
        region_index = loaded_region_index
        map_index = loaded_map_index
        last_load_error = (
            f'{attempted_region}/{attempted_map}: {error}'
        )
        PySystem.Console.Log(
            MODULE_NAME,
            (
                f'Failed to load {attempted_region}/{attempted_map}: {error}. '
                'The previous map selection was restored.'
            ),
            PySystem.Console.MessageType.Error,
        )


def _draw_config() -> None:
    global region_index
    global map_index
    global loop_runs
    global auto_loot
    global forward_clear_radius
    global reverse_clear_radius_1
    global reverse_clear_radius_2

    tree = botting_tree
    locked = bool(tree is not None and tree.IsStarted())
    PyImGui.text('Region and map')
    PyImGui.separator()
    if locked:
        PyImGui.text_colored('Stop the bot before changing the map.', (255, 190, 80, 255))

    PyImGui.begin_disabled(locked)
    new_region_index = PyImGui.combo('Region', region_index, list(REGIONS))
    if new_region_index != region_index:
        region_index = new_region_index
        map_index = 0
        _request_rebuild()

    maps = _selected_maps()
    map_index = max(0, min(map_index, len(maps) - 1))
    new_map_index = PyImGui.combo('Map', map_index, list(maps))
    if new_map_index != map_index:
        map_index = new_map_index
        _request_rebuild()

    PyImGui.separator()
    new_loop_runs = PyImGui.checkbox('Repeat completed vanquish', loop_runs)
    if new_loop_runs != loop_runs:
        loop_runs = new_loop_runs
        _request_rebuild()

    new_auto_loot = PyImGui.checkbox('Automatic looting', auto_loot)
    if new_auto_loot != auto_loot:
        auto_loot = new_auto_loot
        _request_rebuild()

    PyImGui.separator()
    PyImGui.text('Enemy sweep radii')
    new_forward = max(1200, min(10000, PyImGui.input_int('Forward pass', forward_clear_radius)))
    new_reverse_1 = max(1200, min(10000, PyImGui.input_int('Reverse pass 1', reverse_clear_radius_1)))
    new_reverse_2 = max(1200, min(10000, PyImGui.input_int('Reverse pass 2', reverse_clear_radius_2)))
    if (new_forward, new_reverse_1, new_reverse_2) != (
        forward_clear_radius,
        reverse_clear_radius_1,
        reverse_clear_radius_2,
    ):
        forward_clear_radius = new_forward
        reverse_clear_radius_1 = new_reverse_1
        reverse_clear_radius_2 = new_reverse_2
        _request_rebuild()

    PyImGui.separator()
    PyImGui.text('Vanquish queue')
    if not vanquish_queue:
        PyImGui.text_disabled('Empty: the run uses the map above.')
    remove_index = -1
    for index, (entry_region, entry_map) in enumerate(vanquish_queue):
        PyImGui.text(f'{index + 1}. {entry_region}/{entry_map}')
        PyImGui.same_line(0, 8)
        if PyImGui.button(f'Remove##queue{index}'):
            remove_index = index
    if remove_index >= 0:
        del vanquish_queue[remove_index]
        _save_settings()
        _request_rebuild()
    if PyImGui.button('Add the selected map'):
        entry = (_selected_region(), _selected_map())
        if entry not in vanquish_queue:
            vanquish_queue.append(entry)
            _save_settings()
            _request_rebuild()
    PyImGui.same_line(0, 8)
    if PyImGui.button('Clear the queue'):
        if vanquish_queue:
            vanquish_queue.clear()
            _save_settings()
            _request_rebuild()
    PyImGui.text_disabled(
        f'{len(vanquish_queue)} queued. While the queue has entries it owns the plan.'
    )
    PyImGui.end_disabled()

def _apply_consumable_upkeep_change() -> None:
    """Re-push the upkeep service so toggles apply without a tree rebuild.

    `ConfigureUpkeep` replaces only the upkeep trees, so this is safe while the
    bot is running; the restock toggles take effect on the next run preparation.
    """
    if botting_tree is None:
        return
    _configure_upkeep(botting_tree)


def _draw_help() -> None:
    PyImGui.text_wrapped('PyQuishAI rebuilt on BottingTree and BehaviorTree nodes only. No legacy FSM is used.')
    PyImGui.separator()
    PyImGui.text_wrapped('Select a map in Config, then start it from the Main tab.')
    PyImGui.text_wrapped('Every route coordinate is a named planner step: Point 1, Point 2, and so on.')
    PyImGui.text_wrapped('A failed movement or party-wipe recovery restarts the current point instead of the full route.')
    PyImGui.text_wrapped('Choose the Prepare step in Navigation to force a complete restart from the outpost.')
    PyImGui.text_wrapped('The bot performs the forward route, followed by up to two reverse sweeps if foes remain.')
    PyImGui.text_wrapped('Consumable upkeep is configured in the Consumables tab: consets and pcons are separated.')
    PyImGui.text_wrapped('Enable Restock to pull consumables from storage into bags during each Prepare step.')


def _draw_run_status() -> None:
    PyImGui.text(f'Selected: {_selected_region()} / {_selected_map()}')
    if last_load_error:
        PyImGui.text_colored(f'Load error: {last_load_error}', (255, 80, 80, 255))

    if Map.IsExplorable() and Map.IsVanquishable():
        killed = int(Map.GetFoesKilled() or 0)
        remaining = int(Map.GetFoesToKill() or 0)
        total = killed + remaining
        if total > 0:
            progress = 100.0 * killed / total
            PyImGui.text(f'Vanquish: {killed} / {total} ({progress:.1f}%)')
        else:
            PyImGui.text('Vanquish: initializing foe counter...')

    draw_session(stats)


def _freeze_stopped_run(tree: BottingTree) -> None:
    if stats.current_run_started_at <= 0.0 or tree.IsStarted():
        return
    stats.fail_run()


def main() -> None:
    global initialized
    global ini_key
    global last_load_error

    if not initialized:
        if not ini_key:
            ini_key = Settings(f'{INI_PATH}/{INI_FILENAME}', 'account').name
            if not ini_key:
                return
        _load_settings()
        try:
            ensure_botting_tree()
        except Exception as error:
            last_load_error = str(error)
            PySystem.Console.Log(
                MODULE_NAME,
                f'Initialization failed: {error}',
                PySystem.Console.MessageType.Error,
            )
            return
        initialized = True

    _apply_pending_stop()
    _apply_pending_rebuild()
    tree = ensure_botting_tree()
    tree.tick()
    _freeze_stopped_run(tree)
    tree.UI.draw_window(
        icon_path=TEXTURE,
        additional_ui=_draw_run_status,
        extra_tabs=[
            ('Config', _draw_config),
            ('Consumables', lambda: supplies.draw(_apply_consumable_upkeep_change)),
        ],
    )


if __name__ == '__main__':
    main()
