"""Offline tests for the party-wide consumable hand-out in BTConsumables.

The real `_CarrierUse` class (steps/behaviour_trees/consumables.py) and the
real consumable-use lock functions (GlobalCache/WhiteboardLocks.py) are extracted from
source and run against fake shared memory, party, clock and effect owners, so the
carrier order, the effect confirmation and the cross-account lock run as in the client.
"""

from __future__ import annotations

import ast
import enum
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from typing import Callable
from typing import Dict
from typing import List
from typing import Optional
from typing import Sequence
from typing import Set
from typing import Tuple

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
CONSUMABLES = ROOT / "apps/py4gw/engine/bot_building/steps/behaviour_trees/consumables.py"
WHITEBOARD_LOCKS = ROOT / "apps/py4gw/engine/systems/accounts/whiteboard_locks.py"
WHITEBOARD_ENUMS = ROOT / "apps/py4gw/engine/systems/accounts/whiteboard_enums.py"

PKG = "py4gw.engine.bot_building.steps.behaviour_trees"


def _extract(path: Path, names: Set[str]) -> str:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    chunks = [
        ast.get_source_segment(source, node) or ""
        for node in tree.body
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name in names
    ]
    missing = names - {
        node.name for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))
    }
    if missing:
        raise AssertionError(f"{path.name}: missing definitions {sorted(missing)}")
    return "\n\n".join(chunks)


class Clock:
    now = 1_000_000


class NodeState(enum.Enum):
    SUCCESS = 1
    FAILURE = 2
    RUNNING = 3


class FakeBehaviorTree:
    NodeState = NodeState


class FakeIntent:
    def __init__(self, owner: str, kind: int, key: int, target: int, expires: int, group: int) -> None:
        self.Active = True
        self.OwnerEmail = owner
        self.KindID = kind
        self.SkillID = key
        self.TargetAgentID = target
        self.ExpiresAtTick = expires
        self.IsolationGroupID = group
        self.PostedAtTick = Clock.now


class FakeAllAccounts:
    def __init__(self) -> None:
        self.intents: List[FakeIntent] = []

    def GetAllIntents(self) -> List[Tuple[int, FakeIntent]]:
        return [(i, intent) for i, intent in enumerate(self.intents) if intent.Active]

    def ClearLockByOwnerKindTarget(self, owner: str, kind: int, target: int, group: int) -> int:
        cleared = 0
        for intent in self.intents:
            if intent.Active and (intent.OwnerEmail, intent.KindID, intent.TargetAgentID, intent.IsolationGroupID) == (owner, kind, target, group):
                intent.Active = False
                cleared += 1
        return cleared


class FakeShMem:
    def __init__(self) -> None:
        self.all_accounts = FakeAllAccounts()
        self.inventory: Dict[str, Set[int]] = {}
        self.sent: List[Tuple[str, str, Any, Tuple[int, int, int, int]]] = []

    def GetAllAccounts(self) -> FakeAllAccounts:
        return self.all_accounts

    def PostLock(self, owner: str, kind: int, key: int, target: int, expires: int, group: int, *_args: Any) -> int:
        self.all_accounts.intents.append(FakeIntent(owner, kind, key, target, expires, group))
        return len(self.all_accounts.intents) - 1

    def AccountHasInventoryModel(self, email: str, model_id: int) -> bool:
        return int(model_id) in self.inventory.get(email, set())

    def SendMessage(self, sender: str, receiver: str, command: Any, params: Tuple[int, int, int, int]) -> int:
        self.sent.append((sender, receiver, command, params))
        return len(self.sent)


class FakeParty:
    party_id = 7

    @staticmethod
    def GetPartyID() -> int:
        return FakeParty.party_id


class FakeGlobalCache:
    ShMem = FakeShMem()
    Party = FakeParty


class FakePlayer:
    email = "a@x"
    agent_id = 11

    @staticmethod
    def GetAccountEmail() -> str:
        return FakePlayer.email

    @staticmethod
    def GetAgentID() -> int:
        return FakePlayer.agent_id


class Effects:
    active: Set[int] = set()


class Morale:
    party_min: Optional[int] = None


class FakeBTConsumables:
    @staticmethod
    def _log_debug(source: str, message: str, *, enabled: bool) -> None:
        return

    @staticmethod
    def _has_any_shared_effect_for_agent(agent_id: int, effect_ids: List[int], headless_cached_data: Any = None) -> bool:
        return any(effect_id in Effects.active for effect_id in effect_ids)


class FakeSharedCommandType(enum.Enum):
    PCon = 1


PARTY_EMAILS: List[str] = []


def _fake_module(name: str, **attrs: Any) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    return module


_saved: Dict[str, Optional[types.ModuleType]] = {}
_FAKES = {
    "PySystem": _fake_module("PySystem", get_tick_count64=lambda: Clock.now),
    "py4gw": _fake_module("py4gw", GLOBAL_CACHE=FakeGlobalCache, Player=FakePlayer),
    "py4gw.Py4GWcorelib": _fake_module(
        "py4gw.Py4GWcorelib",
        Utils=types.SimpleNamespace(GetBaseTimestamp=lambda: Clock.now),
    ),
    "py4gw.engine.systems.accounts.shared_memory.Globals": _fake_module(
        "py4gw.engine.systems.accounts.shared_memory.Globals",
        SHMEM_INTENT_DEFAULT_PING_BUDGET_MS=0,
    ),
    f"{PKG}.shared": _fake_module(
        f"{PKG}.shared",
        account_emails_in_local_party=lambda include_self=True: list(PARTY_EMAILS),
    ),
}


def setUpModule() -> None:
    for name, module in _FAKES.items():
        _saved[name] = sys.modules.get(name)
        sys.modules[name] = module


def tearDownModule() -> None:
    for name, module in _saved.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module


def _load_enums() -> Dict[str, Any]:
    namespace: Dict[str, Any] = {}
    exec(compile(WHITEBOARD_ENUMS.read_text(encoding="utf-8"), str(WHITEBOARD_ENUMS), "exec"), namespace)
    return namespace


def _load_locks(enums: Dict[str, Any]) -> Dict[str, Any]:
    namespace: Dict[str, Any] = {
        "PySystem": _FAKES["PySystem"],
        "CONSUMABLE_USE_LOCK_MIN_DURATION_MS": 1000,
        "_owner_context": lambda: (FakePlayer.email, 1),
        **{key: enums[key] for key in ("WhiteboardLockKind", "WhiteboardLockMode", "WhiteboardReentryPolicy", "WhiteboardClaimStrength")},
    }
    code = _extract(WHITEBOARD_LOCKS, {"_consumable_use_lock_owner", "claim_consumable_use", "release_consumable_use"})
    exec(compile(code, str(WHITEBOARD_LOCKS), "exec"), namespace)
    return namespace


def _load_carrier(locks: Dict[str, Any]) -> Any:
    namespace: Dict[str, Any] = {
        "__name__": f"{PKG}.consumables",
        "__package__": PKG,
        "Callable": Callable,
        "Sequence": Sequence,
        "BehaviorTree": FakeBehaviorTree,
        "BTConsumables": FakeBTConsumables,
        "GLOBAL_CACHE": FakeGlobalCache,
        "Player": FakePlayer,
        "SharedCommandType": FakeSharedCommandType,
        "claim_consumable_use": locks["claim_consumable_use"],
        "release_consumable_use": locks["release_consumable_use"],
    }
    code = "from __future__ import annotations\n" + _extract(CONSUMABLES, {"_CarrierUse"})
    exec(compile(code, str(CONSUMABLES), "exec"), namespace)
    return namespace["_CarrierUse"]


MODEL = 24859  # any model id; the logic is model-agnostic
EFFECT = 2520


class CarrierTestBase(unittest.TestCase):
    def setUp(self) -> None:
        Clock.now = 1_000_000
        FakeGlobalCache.ShMem = FakeShMem()
        FakePlayer.email = "a@x"
        Effects.active = set()
        Morale.party_min = None
        PARTY_EMAILS[:] = ["b@x", "a@x", "c@x"]
        self.enums = _load_enums()
        self.locks = _load_locks(self.enums)
        self.CarrierUse = _load_carrier(self.locks)

    def make(self, wait_ms: int = 1500, effect_ids: Optional[List[int]] = None) -> Any:
        ids = [EFFECT] if effect_ids is None else effect_ids

        def goal(_cached: Any = None) -> Optional[bool]:
            if not ids:
                return None
            return any(effect_id in Effects.active for effect_id in ids)

        return self.CarrierUse([MODEL], goal, lambda model_id: (model_id, EFFECT, 0, 0), effect_wait_ms=wait_ms, debug=False)

    def make_morale(self, models: List[int], target: int = 110, wait_ms: int = 1500) -> Any:
        def goal(_cached: Any = None) -> Optional[bool]:
            return None if Morale.party_min is None else Morale.party_min >= target

        return self.CarrierUse(
            models, goal, lambda model_id: (model_id, 0, 0, 0),
            progress_fn=lambda: Morale.party_min, effect_wait_ms=wait_ms, debug=False,
        )

    def receivers(self) -> List[str]:
        return [receiver for _sender, receiver, _cmd, _params in FakeGlobalCache.ShMem.sent]

    def live_locks(self) -> List[FakeIntent]:
        return [intent for _i, intent in FakeGlobalCache.ShMem.GetAllAccounts().GetAllIntents() if intent.ExpiresAtTick > Clock.now]


class CarrierOrderTests(CarrierTestBase):
    def test_local_account_is_asked_first_and_only_carriers_are_asked(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MODEL}, "c@x": {MODEL}}  # b@x carries nothing
        carrier = self.make()
        state = carrier.tick()
        self.assertEqual(state, NodeState.RUNNING)
        self.assertEqual(self.receivers(), ["a@x"], "local carrier first; non-carrier b@x skipped")
        sender, _receiver, cmd, params = FakeGlobalCache.ShMem.sent[0]
        self.assertEqual((sender, cmd, params), ("a@x", FakeSharedCommandType.PCon, (MODEL, EFFECT, 0, 0)))

    def test_waits_for_effect_before_trying_next_carrier(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MODEL}, "c@x": {MODEL}}
        carrier = self.make(wait_ms=1500)
        carrier.tick()
        Clock.now += 1000
        self.assertEqual(carrier.tick(), NodeState.RUNNING)
        self.assertEqual(self.receivers(), ["a@x"], "still inside the 1500 ms confirmation window")
        Clock.now += 600
        self.assertEqual(carrier.tick(), NodeState.RUNNING)
        self.assertEqual(self.receivers(), ["a@x", "c@x"], "window elapsed without effect -> next carrier")

    def test_success_when_effect_appears_and_lock_released(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"c@x": {MODEL}}
        carrier = self.make()
        carrier.tick()
        self.assertEqual(len(self.live_locks()), 1, "lock held while handing out")
        Effects.active = {EFFECT}
        self.assertEqual(carrier.tick(), NodeState.SUCCESS)
        self.assertFalse(carrier.active)
        self.assertEqual(self.live_locks(), [], "lock released on success")
        self.assertEqual(self.receivers(), ["c@x"])

    def test_failure_after_every_carrier_tried(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MODEL}}
        carrier = self.make(wait_ms=100)
        carrier.tick()
        Clock.now += 200
        self.assertEqual(carrier.tick(), NodeState.FAILURE)
        self.assertEqual(self.receivers(), ["a@x"])
        self.assertEqual(self.live_locks(), [], "lock released on failure")

    def test_no_carrier_fails_without_sending(self) -> None:
        carrier = self.make()
        self.assertEqual(carrier.tick(), NodeState.FAILURE)
        self.assertEqual(self.receivers(), [])
        self.assertEqual(self.live_locks(), [])

    def test_effect_already_active_succeeds_without_sending(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MODEL}}
        Effects.active = {EFFECT}
        self.assertEqual(self.make().tick(), NodeState.SUCCESS)
        self.assertEqual(self.receivers(), [])

    def test_no_effect_id_refuses_to_hand_out(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MODEL}}
        carrier = self.make(effect_ids=[])
        self.assertEqual(carrier.tick(), NodeState.FAILURE)
        self.assertEqual(self.receivers(), [], "cannot confirm the use, so nothing is spent")


MORALE_A = 21000
MORALE_B = 21001


class CarrierModelListTests(CarrierTestBase):
    def test_models_tried_in_order_each_local_first(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"b@x": {MORALE_A}, "a@x": {MORALE_B}}
        Morale.party_min = 90
        carrier = self.make_morale([MORALE_A, MORALE_B], wait_ms=100)
        carrier.tick()
        Clock.now += 200
        carrier.tick()
        sent = [(receiver, params[0]) for _s, receiver, _c, params in FakeGlobalCache.ShMem.sent]
        self.assertEqual(sent, [("b@x", MORALE_A), ("a@x", MORALE_B)], "first model before second, whoever carries it")

    def test_one_lock_for_the_whole_list(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MORALE_A}, "b@x": {MORALE_B}}
        Morale.party_min = 90
        self.make_morale([MORALE_A, MORALE_B]).tick()
        FakePlayer.email = "b@x"
        self.assertEqual(self.make_morale([MORALE_A, MORALE_B]).tick(), NodeState.FAILURE)
        self.assertEqual(self.receivers(), ["a@x"], "b@x must not hand out another morale item meanwhile")


class CarrierMoraleTests(CarrierTestBase):
    def test_morale_rise_counts_as_success(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MORALE_A}, "c@x": {MORALE_A}}
        Morale.party_min = 90
        carrier = self.make_morale([MORALE_A])
        carrier.tick()
        Morale.party_min = 100  # rose, still below 110
        self.assertEqual(carrier.tick(), NodeState.SUCCESS)
        self.assertEqual(self.receivers(), ["a@x"], "one use landed; no second carrier asked")
        self.assertEqual(self.live_locks(), [])

    def test_target_reached_sends_nothing(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MORALE_A}}
        Morale.party_min = 110
        self.assertEqual(self.make_morale([MORALE_A]).tick(), NodeState.SUCCESS)
        self.assertEqual(self.receivers(), [])

    def test_unknown_morale_spends_nothing(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MORALE_A}}
        Morale.party_min = None
        self.assertEqual(self.make_morale([MORALE_A]).tick(), NodeState.FAILURE)
        self.assertEqual(self.receivers(), [])

    def test_no_rise_moves_to_next_carrier(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MORALE_A}, "c@x": {MORALE_A}}
        Morale.party_min = 90
        carrier = self.make_morale([MORALE_A], wait_ms=100)
        carrier.tick()
        Clock.now += 200
        self.assertEqual(carrier.tick(), NodeState.RUNNING)
        self.assertEqual(self.receivers(), ["a@x", "c@x"])


class CarrierLockTests(CarrierTestBase):
    def test_second_account_backs_off_while_first_hands_out(self) -> None:
        FakeGlobalCache.ShMem.inventory = {"a@x": {MODEL}, "b@x": {MODEL}}
        first = self.make()
        first.tick()
        FakePlayer.email = "b@x"
        second = self.make()
        self.assertEqual(second.tick(), NodeState.FAILURE)
        self.assertEqual(self.receivers(), ["a@x"], "b@x must not send while a@x holds the lock")

    def test_owner_reclaim_extends_without_stacking_slots(self) -> None:
        claim = self.locks["claim_consumable_use"]
        self.assertTrue(claim(MODEL, 7, 1000))
        Clock.now += 500
        self.assertTrue(claim(MODEL, 7, 1000))
        live = self.live_locks()
        self.assertEqual(len(live), 1, f"one live slot expected, got {[(i.OwnerEmail, i.ExpiresAtTick) for i in live]}")
        self.assertEqual(live[0].ExpiresAtTick, Clock.now + 1000)

    def test_expired_lock_lets_another_account_claim(self) -> None:
        claim = self.locks["claim_consumable_use"]
        self.assertTrue(claim(MODEL, 7, 1000))
        FakePlayer.email = "b@x"
        self.assertFalse(claim(MODEL, 7, 1000))
        Clock.now += 1001
        self.assertTrue(claim(MODEL, 7, 1000), "a stale lock must not block forever")

    def test_lock_is_per_model(self) -> None:
        claim = self.locks["claim_consumable_use"]
        self.assertTrue(claim(MODEL, 7, 1000))
        FakePlayer.email = "b@x"
        self.assertTrue(claim(MODEL + 1, 7, 1000), "a different item is not blocked")

    def test_release_drops_only_own_lock(self) -> None:
        claim = self.locks["claim_consumable_use"]
        release = self.locks["release_consumable_use"]
        self.assertTrue(claim(MODEL, 7, 1000))
        FakePlayer.email = "b@x"
        self.assertFalse(release(MODEL), "b@x holds nothing to release")
        FakePlayer.email = "a@x"
        self.assertTrue(release(MODEL))
        self.assertEqual(self.live_locks(), [])


if __name__ == "__main__":
    unittest.main()
