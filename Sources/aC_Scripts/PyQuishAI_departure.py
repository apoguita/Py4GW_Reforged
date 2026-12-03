"""Route-supplied departure composition for the two vanquish readers."""
from __future__ import annotations

from collections.abc import Callable, Generator, Mapping
from dataclasses import dataclass
import time
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from Py4GWCoreLib.Botting import BottingClass
    from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree


@dataclass(frozen=True)
class DepartureSetup:
    name: str
    prepare_map_id: int
    player_count: int
    hero_count: int
    path: tuple[tuple[float, float], ...]
    henchmen: tuple[str, ...]
    map_entry: Mapping[str, Any]


def normalize_departure_setup(data: Mapping[str, Any]) -> DepartureSetup:
    entry = dict(data['map_entry'])
    setup = DepartureSetup(
        name=str(data['name']), prepare_map_id=int(data['prepare_map_id']),
        player_count=int(data['player_count']), hero_count=int(data['hero_count']),
        path=tuple((float(point[0]), float(point[1])) for point in data['path']),
        henchmen=tuple(str(identity) for identity in data['henchmen']), map_entry=entry,
    )
    if setup.prepare_map_id <= 0 or setup.player_count <= 0 or setup.hero_count < 0:
        raise ValueError('Departure requires valid map and party counts.')
    if not setup.path or not setup.henchmen or len(set(setup.henchmen)) != len(setup.henchmen):
        raise ValueError('Departure requires a path and unique henchman identities.')
    if setup.prepare_map_id != entry['source_map_id']:
        raise ValueError('Departure preparation and map-entry source must match.')
    return setup


def _party_matches(setup: DepartureSetup) -> bool:
    from Py4GWCoreLib import Agent, Party

    return bool(
        Party.IsPartyLoaded()
        and Party.GetPlayerCount() == setup.player_count
        and Party.GetHeroCount() == setup.hero_count
        and Party.GetHenchmanCount() == len(setup.henchmen)
        and {Agent.GetEncNameStrByID(member.agent_id, literal=True)
             for member in Party.GetHenchmen()} == set(setup.henchmen)
    )


def _missing_henchmen(setup: DepartureSetup) -> list[int]:
    from Py4GWCoreLib import Agent, AgentArray, Map, Party

    if (Map.GetMapID() != setup.prepare_map_id
            or Party.GetPlayerCount() != setup.player_count
            or Party.GetHeroCount() != setup.hero_count):
        raise RuntimeError(f'{setup.name}: preparation map or starting party is incorrect.')
    existing = {Agent.GetEncNameStrByID(member.agent_id, literal=True)
                for member in Party.GetHenchmen()}
    if not existing.issubset(set(setup.henchmen)):
        raise RuntimeError(f'{setup.name}: remove unrelated henchmen before departure.')
    result: list[int] = []
    for identity in setup.henchmen:
        matches = [agent_id for agent_id in AgentArray.GetAgentArray()
                   if Agent.GetEncNameStrByID(agent_id, literal=True) == identity]
        if len(matches) != 1:
            raise RuntimeError(f'{setup.name}: required henchman identity is not unique.')
        if identity not in existing:
            result.append(matches[0])
    return result


def _require_party(setup: DepartureSetup, map_id: int) -> None:
    from Py4GWCoreLib import Map

    if Map.GetMapID() != map_id or not _party_matches(setup):
        raise RuntimeError(f'{setup.name}: required party was not retained in map {map_id}.')


def register_departure_steps(
    bot: BottingClass,
    data: Mapping[str, Any],
    *,
    on_failure: Callable[[str], None],
) -> None:
    """Register the FSM route's preparation using the existing map-entry runner."""
    from Py4GWCoreLib import Map, Party, Routines
    from Sources.aC_Scripts.PyQuishAI_map_entry import run_fixed_map_entry

    setup = normalize_departure_setup(data)

    def hire() -> Generator[None, None, bool]:
        try:
            for agent_id in _missing_henchmen(setup):
                Party.Henchmen.AddHenchman(agent_id)
                yield from Routines.Yield.wait(250)
            deadline = time.monotonic() + 10.0
            while not _party_matches(setup):
                if Map.GetMapID() != setup.prepare_map_id or time.monotonic() >= deadline:
                    raise RuntimeError(f'{setup.name}: party preparation timed out or changed map.')
                yield from Routines.Yield.wait(100)
            return True
        except Exception as error:
            on_failure(str(error))
            return False

    def return_to_departure() -> Generator[None, None, bool]:
        try:
            _require_party(setup, setup.prepare_map_id)
            yield from run_fixed_map_entry(bot, setup.map_entry)
            _require_party(setup, int(setup.map_entry['expected_map_id']))
            return True
        except Exception as error:
            on_failure(str(error))
            return False

    bot.Map.Travel(target_map_id=setup.prepare_map_id)
    bot.Wait.ForMapLoad(target_map_id=setup.prepare_map_id)
    bot.States.AddCustomState(hire, f'{setup.name}: hire captured party')
    bot.Move.FollowPath(list(setup.path))
    bot.States.AddCustomState(return_to_departure, f'{setup.name}: return with party')


def build_departure_tree(data: Mapping[str, Any]) -> BehaviorTree:
    """Compose the same route data with existing BT movement/dialogue owners."""
    from Py4GWCoreLib import Party
    from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree
    from Sources.ApoSource.ApoBottingLib import wrappers as BT
    from Sources.aC_Scripts.PyQuishAI_map_entry import build_fixed_map_entry_tree

    setup = normalize_departure_setup(data)

    def failure(error: Exception) -> BehaviorTree:
        from Py4GWCoreLib import ConsoleLog
        from Py4GWCoreLib.Py4GWcorelib import Console

        ConsoleLog('Vanquish departure', str(error), Console.MessageType.Error, True)
        return BehaviorTree(BehaviorTree.FailerNode())

    def action(name: str, callback: Callable[[], None]) -> BehaviorTree:
        def execute() -> BehaviorTree.NodeState:
            try:
                callback()
                return BehaviorTree.NodeState.SUCCESS
            except Exception as error:
                failure(error)
                return BehaviorTree.NodeState.FAILURE
        return BehaviorTree(BehaviorTree.ActionNode(name=name, action_fn=execute))

    def hire_tree(_node: BehaviorTree.Node) -> BehaviorTree:
        try:
            missing = _missing_henchmen(setup)
        except Exception as error:
            return failure(error)
        children: list[BehaviorTree] = []
        for agent_id in missing:
            children.extend([
                action('Hire captured henchman', lambda agent_id=agent_id: Party.Henchmen.AddHenchman(agent_id)),
                BT.Wait(250),
            ])
        children.extend([
            BehaviorTree(BehaviorTree.WaitUntilNode(
                name='Wait for exact departure party', condition_fn=lambda: _party_matches(setup),
                timeout_ms=10_000, throttle_interval_ms=100,
            )),
            action('Verify prepared party', lambda: _require_party(setup, setup.prepare_map_id)),
        ])
        return BT.Sequence(name=f'{setup.name}: hire captured party', children=children)

    # The canonical builder's older wrapper parameter is not fully annotated.
    entry_tree = cast(BehaviorTree, build_fixed_map_entry_tree(setup.map_entry, wrappers=BT))
    return BT.Sequence(name=setup.name, children=[
        BT.Travel(target_map_id=setup.prepare_map_id),
        BT.WaitForMapLoad(map_id=setup.prepare_map_id),
        BehaviorTree(BehaviorTree.SubtreeNode(subtree_fn=hire_tree)),
        BT.MoveDirect(list(setup.path), pause_on_combat=False),
        action('Verify party before return', lambda: _require_party(setup, setup.prepare_map_id)),
        entry_tree,
        action('Verify retained party', lambda: _require_party(setup, int(setup.map_entry['expected_map_id']))),
    ])
