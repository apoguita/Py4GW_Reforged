"""A bot's chest request is opened by the auto-click chests controller, even with the feature off."""

import enum
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
CONTROLLER = ROOT / "Py4GWCoreLib/py4gwcorelib_src/system_settings/auto_click_chests/controller.py"
PKG = "acc_under_test"
EMAIL = "bot@example.invalid"
CHEST = 501
END_CHEST_GADGET = 9001


class FakeRange(enum.Enum):
    Earshot = 1012


class FakeGadgetModelID(enum.IntEnum):
    CHEST_DUNGEON_TEST = END_CHEST_GADGET


class FakeModelID(enum.IntEnum):
    Lockpick = 22751
    Bogroots_Boss_Key = 1
    Boss_Key = 2
    Dungeon_Key = 3
    Cell_Key = 4
    Prison_Key = 5
    Zaishen_Key = 6


class World:
    """Game state the fakes read: one chest, the player standing next to it."""

    def __init__(self) -> None:
        self.map_id = 10
        self.uptime = 1000
        self.valid = {CHEST}
        self.items: list[int] = []
        self.item_owner = 0
        self.interacts: list[int] = []
        self.player_id = 7

    def module(self, name: str, **attrs: object) -> types.ModuleType:
        module = types.ModuleType(name)
        for key, value in attrs.items():
            setattr(module, key, value)
        return module

    def modules(self) -> dict[str, types.ModuleType]:
        agent = NS(
            IsValid=lambda agent_id: agent_id in self.valid,
            GetXY=lambda agent_id: (0.0, 0.0),
            GetGadgetID=lambda agent_id: END_CHEST_GADGET,
            IsMoving=lambda agent_id: False,
            IsDead=lambda agent_id: False,
            IsCasting=lambda agent_id: False,
            GetItemAgentOwnerID=lambda item_id: self.item_owner,
            GetNameByID=lambda agent_id: "Chest",
        )
        array = NS(
            GetItemArray=lambda: list(self.items),
            GetGadgetArray=lambda: [CHEST],
            Filter=NS(ByDistance=lambda ids, pos, dist: ids),
            Sort=NS(ByDistance=lambda ids, pos: ids),
        )
        player = NS(
            GetAccountEmail=lambda: EMAIL,
            GetAgentID=lambda: self.player_id,
            GetXY=lambda: (0.0, 0.0),
            Interact=lambda agent_id, call_target=False: self.interacts.append(agent_id),
        )
        game_map = NS(
            GetMapID=lambda: self.map_id,
            GetInstanceUptime=lambda: self.uptime,
            IsExplorable=lambda: True,
        )
        checks = NS(Map=NS(MapValid=lambda: True), Agents=NS(InDanger=lambda radius: False))
        utils = NS(Distance=lambda a, b: ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5)
        config = NS(enabled=False, pause_bots=False, max_range=1000)
        persistence = self.module(
            f"{PKG}.persistence", load=lambda: config, save=lambda cfg: None, local_is_ready=lambda: True
        )
        registry = NS(
            reserved_gadgets=lambda: {END_CHEST_GADGET},
            pause_running=lambda: [],
            hold=lambda bots: None,
            resume=lambda bots: None,
        )
        listeners = self.module(
            "PyListeners",
            is_enabled=lambda name: False,
            get_auto_open_use_key=lambda: False,
            get_auto_open_use_lockpick=lambda: False,
            set_auto_open_use_lockpick=lambda value: None,
        )
        return {
            PKG: self.module(PKG, __path__=[]),
            f"{PKG}.model": self.module(f"{PKG}.model"),
            f"{PKG}.persistence": persistence,
            "Py4GWCoreLib": self.module("Py4GWCoreLib", __path__=[]),
            "Py4GWCoreLib.enums_src": self.module("Py4GWCoreLib.enums_src", __path__=[]),
            "Py4GWCoreLib.enums_src.GameData_enums": self.module("x", Range=FakeRange),
            "Py4GWCoreLib.enums_src.Model_enums": self.module(
                "x", GadgetModelID=FakeGadgetModelID, ModelID=FakeModelID
            ),
            "Py4GWCoreLib.Map": self.module("x", Map=game_map),
            "Py4GWCoreLib.Player": self.module("x", Player=player),
            "Py4GWCoreLib.Agent": self.module("x", Agent=agent),
            "Py4GWCoreLib.AgentArray": self.module("x", AgentArray=array),
            "Py4GWCoreLib.UIManager": self.module("x", UIManager=NS(IsLockedChestWindowVisible=lambda: False)),
            "Py4GWCoreLib.Item": self.module("x", Item=NS()),
            "Py4GWCoreLib.ItemArray": self.module(
                "x", ItemArray=NS(GetItemArray=lambda bags: [], CreateBagList=lambda *bags: [])
            ),
            "Py4GWCoreLib.py4gwcorelib_src": self.module(
                "Py4GWCoreLib.py4gwcorelib_src", __path__=[], BotRegistry=registry
            ),
            "Py4GWCoreLib.py4gwcorelib_src.BotRegistry": registry,  # type: ignore[dict-item]
            "Py4GWCoreLib.py4gwcorelib_src.Utils": self.module("x", Utils=utils),
            "Py4GWCoreLib.routines_src": self.module("Py4GWCoreLib.routines_src", __path__=[]),
            "Py4GWCoreLib.routines_src.Checks": self.module("x", Checks=checks),
            "PyListeners": listeners,
        }


class ChestRequestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        patcher = mock.patch.dict(sys.modules, self.world.modules())
        patcher.start()
        self.addCleanup(patcher.stop)
        spec = importlib.util.spec_from_file_location(f"{PKG}.controller", CONTROLLER)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.controller = module.AutoClickChestsController()
        self.controller._settings_account_email = EMAIL

    def tick(self) -> None:
        self.controller._next_scan = 0.0
        self.controller._tick()

    def test_feature_off_without_request_clicks_nothing(self) -> None:
        self.tick()
        self.tick()
        self.assertEqual(self.world.interacts, [])

    def test_request_opens_reserved_chest_with_feature_and_listener_off(self) -> None:
        # The tick has not run since a previous map: the request must survive the map catch-up.
        self.controller._map_key = (3, 50)
        self.controller.request_open(CHEST)
        self.tick()
        self.assertEqual(self.world.interacts, [CHEST])
        self.assertEqual(self.controller.request_result(CHEST), "")

        self.world.items = [900]
        self.world.item_owner = self.world.player_id
        self.tick()
        self.assertEqual(self.controller.request_result(CHEST), "opened")
        self.assertEqual(self.controller._requested, 0)

        self.tick()
        self.assertEqual(self.world.interacts, [CHEST], "an opened chest is not clicked again")

    def test_vanished_chest_fails_the_request(self) -> None:
        self.controller.request_open(CHEST)
        self.world.valid.clear()
        self.tick()
        self.assertEqual(self.controller.request_result(CHEST), "failed")
        self.assertEqual(self.world.interacts, [])

    def test_new_map_forgets_results(self) -> None:
        self.controller.request_open(CHEST)
        self.world.valid.clear()
        self.tick()
        self.assertEqual(self.controller.request_result(CHEST), "failed")
        self.world.map_id = 11
        self.world.valid.add(CHEST)
        self.controller.request_open(CHEST)
        self.assertEqual(self.controller.request_result(CHEST), "")
        self.tick()
        self.assertEqual(self.world.interacts, [CHEST])


if __name__ == "__main__":
    unittest.main()
