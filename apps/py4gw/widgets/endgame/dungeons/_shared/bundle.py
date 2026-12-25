"""Carry a torch, staff, keystone or gear through a dungeon: drop it to fight when it blocks the weapon, then get it back."""

from __future__ import annotations

import time
from collections.abc import Callable
from collections.abc import Sequence

import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.botting_tree.steps.route_points import is_core_shrine_resume
from py4gw.engine.bot_building.botting_tree.steps.route_points import is_holding_bundle
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

SEARCH_RADIUS = 7500.0
RETRY_DELAY_S = 1.0
CONFIRM_GRACE_S = 1.5
RETRACE_GRACE_S = 1.0
MARTIAL_PROFESSIONS = {"Warrior", "Ranger", "Assassin", "Dervish", "Paragon"}

State = BehaviorTree.NodeState
TreeFactory = Callable[[], BehaviorTree]


def _action(name: str, tick: Callable[[BehaviorTree.Node], State], aftercast_ms: int = 0) -> BehaviorTree:
    return BehaviorTree(BehaviorTree.ActionNode(name=name, action_fn=tick, aftercast_ms=aftercast_ms))


def _tick(tree: BehaviorTree, node: BehaviorTree.Node) -> State:
    tree.blackboard = node.blackboard
    return tree.tick()


def _distance_squared(agent_id: int, origin: tuple[float, float]) -> float:
    x, y = Agent.GetXY(agent_id)
    return (x - origin[0]) ** 2 + (y - origin[1]) ** 2


def enemy_within(radius: float) -> bool:
    """True when a living enemy is within `radius` of the player."""
    try:
        player_id = int(Player.GetAgentID() or 0)
        if player_id <= 0:
            return False
        origin = Agent.GetXY(player_id)
        return any(
            enemy_id and not Agent.IsDead(enemy_id) and _distance_squared(enemy_id, origin) <= radius**2
            for enemy_id in AgentArray.GetEnemyArray() or []
        )
    except Exception:
        return False


def release_bundle(name: str, *, log: bool = False, attempts: int = 3) -> BehaviorTree:
    """Drop the held bundle and confirm the game really let go of it."""

    def released(step: str) -> BehaviorTree:
        return BehaviorTree(BehaviorTree.ConditionNode(name=step, condition_fn=lambda: not is_holding_bundle()))

    children = [released(f"{name} - Already Released")]
    for attempt in range(attempts):
        children.append(
            BT.Sequence(
                name=f"{name} - Attempt {attempt + 1}",
                children=[BT.DropBundle(log=log), BT.Wait(250 + attempt * 150), released(f"{name} - Verify {attempt + 1}")],
            )
        )
    return BT.Selector(name=name, children=children)


class CombatBundle:
    """One kind of bundle a dungeon needs. Create it at module level and run `prepare()` before the first pickup.

    `return_to_drop` makes the step that walks back to where the bundle was dropped; pass one to walk around traps.
    `shrine_skip_ms` is how long a run that restarted at a shrine looks for the bundle before it carries on without it.
    """

    def __init__(
        self,
        bot_name: str,
        label: str,
        model_ids: Sequence[int],
        *,
        combat_radius: float = Range.Spirit.value,
        return_to_drop: Callable[[Vec2f], BehaviorTree] | None = None,
        shrine_skip_ms: int = 5000,
    ) -> None:
        self.bot_name = bot_name
        self.label = label
        self.model_ids = tuple(int(model_id) for model_id in model_ids)
        self.combat_radius = combat_radius
        self.return_to_drop = return_to_drop or self._walk_to_drop
        self.shrine_skip_ms = shrine_skip_ms
        self.restarted_at_shrine = False
        self._must_drop: bool | None = None
        self._dropped = False
        self._dropped_at: Vec2f | None = None

    def _log(self, message: str, kind: PySystem.Console.MessageType = PySystem.Console.MessageType.Info) -> None:
        PySystem.Console.Log(self.bot_name, f"{self.label}: {message}", kind)

    @staticmethod
    def _walk_to_drop(point: Vec2f) -> BehaviorTree:
        return BT.Move(point, tolerance=500.0, pause_on_combat=False, log=False)

    # Dropping it to fight

    def must_drop_to_fight(self) -> bool:
        """Weapon users cannot attack with a bundle in their hands; casters keep it. Decided once per run."""
        if self._must_drop is None:
            self._must_drop, reason = self._decide()
            self._log(f"{'drop' if self._must_drop else 'keep'} it in combat ({reason}).")
        return self._must_drop

    @staticmethod
    def _decide() -> tuple[bool, str]:
        player_id = int(Player.GetAgentID() or 0)
        try:
            if Agent.IsMartial(player_id):
                return True, "martial weapon"
            if Agent.IsCaster(player_id):
                return False, "caster weapon"
            profession, _ = Agent.GetProfessionNames(player_id)
        except Exception:
            profession = ""
        if not profession:
            return True, "unknown weapon and profession"
        return profession in MARTIAL_PROFESSIONS, profession

    def reset(self) -> BehaviorTree:
        def tick(_node: BehaviorTree.Node) -> State:
            self._must_drop = None
            self.restarted_at_shrine = False
            self._forget_drop()
            return State.SUCCESS

        return _action(f"Reset {self.label}", tick)

    def prepare(self) -> BehaviorTree:
        """Reset, and decide what to do in combat now: the game hides the weapon type while a bundle is held."""

        def tick(_node: BehaviorTree.Node) -> State:
            self.must_drop_to_fight()
            return State.SUCCESS

        return BT.Sequence(name=f"Prepare {self.label}", children=[self.reset(), _action(f"Decide {self.label} Policy", tick)])

    def _forget_drop(self) -> None:
        self._dropped = False
        self._dropped_at = None

    def drop_to_fight(self) -> BehaviorTree:
        def build(_node: BehaviorTree.Node) -> BehaviorTree:
            if not self.must_drop_to_fight() or not is_holding_bundle():
                return BT.Succeeder(f"{self.label} Stays")
            self._dropped = True
            self._dropped_at = Vec2f(*Player.GetXY())
            return release_bundle(f"Drop {self.label} For Combat")

        return BT.Subtree(name=f"Drop {self.label} For Combat If Required", subtree_fn=build)

    def discard(self) -> BehaviorTree:
        """Drop it for good, when it is no longer needed."""

        def build(_node: BehaviorTree.Node) -> BehaviorTree:
            self._forget_drop()
            return release_bundle(f"Discard {self.label}")

        return BT.Subtree(name=f"Discard {self.label}", subtree_fn=build)

    def fight(self, name: str, combat: TreeFactory) -> BehaviorTree:
        """Run a combat step, dropping the bundle only once an enemy is close."""
        combat_tree = combat()
        drop_tree: BehaviorTree | None = None

        def tick(node: BehaviorTree.Node) -> State:
            nonlocal combat_tree, drop_tree
            if drop_tree is None and is_holding_bundle() and self.must_drop_to_fight() and enemy_within(self.combat_radius):
                drop_tree = self.drop_to_fight()
            if drop_tree is not None:  # Also finished when the bundle is already gone, so that the release is confirmed.
                dropped = _tick(drop_tree, node)
                if dropped == State.RUNNING:
                    return dropped
                drop_tree = None
                if dropped == State.FAILURE:
                    self._log(f"could not drop it during '{name}'.", PySystem.Console.MessageType.Warning)
                    return dropped
            result = _tick(combat_tree, node)
            if result != State.RUNNING:
                combat_tree = combat()  # A restarted step must not inherit a finished tree.
            return result

        return _action(f"{name} - Carrying {self.label}", tick, aftercast_ms=100)

    # Getting it back

    def find_on_ground(self) -> int | None:
        """The agent id of one the player may pick up, 0 if there is none, None if the search failed."""
        try:
            player_id = int(Player.GetAgentID() or 0)
            if player_id <= 0:
                return 0
            origin = Agent.GetXY(player_id)
            for agent_id in AgentArray.GetItemArray() or []:
                if not agent_id or not Agent.GetItemAgentByID(agent_id):
                    continue
                if int(Agent.GetItemAgentOwnerID(agent_id) or 0) not in (0, player_id):
                    continue
                item_id = int(Agent.GetItemAgentItemID(agent_id) or 0)
                if item_id <= 0 or int(GLOBAL_CACHE.Item.GetModelID(item_id) or 0) not in self.model_ids:
                    continue
                if _distance_squared(agent_id, origin) <= SEARCH_RADIUS**2:
                    return int(agent_id)
            return 0
        except Exception:
            return None

    def _pickup(self, timeout_ms: int) -> BehaviorTree:
        return BT.PickupGroundItemByModelID(
            model_ids=self.model_ids,
            max_distance=SEARCH_RADIUS,
            timeout_ms=timeout_ms,
            allow_unassigned=True,
            interaction_interval_ms=1000,
            aftercast_ms=100,
            log=False,
        )

    def pick_up(self, *, timeout_ms: int = 45000, allow_shrine_skip: bool = True) -> BehaviorTree:
        """Get the bundle, walking back to where it was dropped if needed. Fails when it is not found in time."""
        return _action(f"Pick Up {self.label}", _Pickup(self, timeout_ms, allow_shrine_skip).tick, aftercast_ms=100)

    def pick_up_if_dropped(self, *, may_be_used_up: bool = False, timeout_ms: int = 5000) -> BehaviorTree:
        """Get it if there is one, but never stop the route for it.

        `may_be_used_up` is for points at the door or machine that takes the bundle: it can vanish after the drop.
        """
        pickup = self._pickup(timeout_ms)
        started_at = retry_at = 0.0

        def done() -> State:
            nonlocal pickup, started_at, retry_at
            pickup = self._pickup(timeout_ms)
            started_at = retry_at = 0.0
            self._forget_drop()
            return State.SUCCESS

        def tick(node: BehaviorTree.Node) -> State:
            nonlocal pickup, started_at, retry_at
            now = time.monotonic()
            if is_holding_bundle():
                return done()
            if self.find_on_ground() == 0 and (may_be_used_up or not self._dropped):
                return done()
            started_at = started_at or now
            if (now - started_at) * 1000 >= timeout_ms:
                self._log("not found again; continuing without it.", PySystem.Console.MessageType.Warning)
                return done()
            if now < retry_at:
                return State.RUNNING
            if _tick(pickup, node) != State.RUNNING:
                if is_holding_bundle():
                    return done()
                pickup = self._pickup(timeout_ms)
                retry_at = now + RETRY_DELAY_S
            return State.RUNNING

        return _action(f"Pick Up {self.label} If Dropped", tick, aftercast_ms=100)


class _Pickup:
    """One `CombatBundle.pick_up` step."""

    def __init__(self, bundle: CombatBundle, timeout_ms: int, allow_shrine_skip: bool) -> None:
        self.bundle = bundle
        self.timeout_ms = timeout_ms
        self.allow_shrine_skip = allow_shrine_skip
        self._start_over()

    def _start_over(self) -> None:
        self.pickup = self.bundle._pickup(self.timeout_ms)
        self.way_back: BehaviorTree | None = None
        self.started_at = 0.0
        self.retry_at = 0.0
        self.seen_at = 0.0

    def tick(self, node: BehaviorTree.Node) -> State:
        bundle = self.bundle
        now = time.monotonic()
        if is_core_shrine_resume(node):
            bundle.restarted_at_shrine = True
        if is_holding_bundle():
            return self._held()

        self.started_at = self.started_at or now
        elapsed_ms = (now - self.started_at) * 1000
        if self.allow_shrine_skip and bundle.restarted_at_shrine and elapsed_ms >= bundle.shrine_skip_ms:
            bundle._log("not recovered after the shrine; continuing the route.", PySystem.Console.MessageType.Warning)
            self._start_over()
            return State.SUCCESS
        if elapsed_ms >= self.timeout_ms:
            bundle._log("not found in time.", PySystem.Console.MessageType.Error)
            self._start_over()
            return State.FAILURE

        on_ground = bundle.find_on_ground()
        if on_ground == 0:
            # It leaves the ground a moment before the player counts as holding it.
            if self.seen_at and now - self.seen_at < CONFIRM_GRACE_S:
                return State.RUNNING
            return self._walk_back(node, elapsed_ms)
        if on_ground:
            self.seen_at = now
        self.way_back = None
        if now < self.retry_at:
            return State.RUNNING
        if _tick(self.pickup, node) != State.RUNNING:
            if is_holding_bundle():
                return self._held()
            self.pickup = bundle._pickup(self.timeout_ms)
            self.retry_at = now + RETRY_DELAY_S
        return State.RUNNING

    def _walk_back(self, node: BehaviorTree.Node, elapsed_ms: float) -> State:
        bundle = self.bundle
        if bundle._dropped_at is None:
            return State.RUNNING
        if self.way_back is None:
            if elapsed_ms < RETRACE_GRACE_S * 1000:
                return State.RUNNING
            bundle._log("not nearby; returning to where it was dropped.", PySystem.Console.MessageType.Warning)
            self.way_back = bundle.return_to_drop(bundle._dropped_at)
        arrived = _tick(self.way_back, node)
        if arrived != State.RUNNING:
            self.way_back = None
            self.pickup = bundle._pickup(self.timeout_ms)
            self.retry_at = 0.0
            if arrived == State.FAILURE:
                bundle._dropped_at = None
        return State.RUNNING

    def _held(self) -> State:
        self.bundle.restarted_at_shrine = False
        self.bundle._forget_drop()
        self._start_over()
        return State.SUCCESS
