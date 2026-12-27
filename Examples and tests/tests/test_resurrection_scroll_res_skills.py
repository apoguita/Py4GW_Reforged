"""The resurrection scroll recognises res skills from HeroAI's skill data, not from a list.

resurrection_scroll.py is loaded with the game modules stubbed and a fake HeroAI skill
table in which only skills 2 and 306 are marked SkillNature.Resurrection.
"""

from __future__ import annotations

import enum
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

REPO = Path(__file__).resolve().parents[2]
HEROAI_DIR = REPO / "Py4GWCoreLib" / "HeroAI"
RES_SKILLS = {2, 306}
PLAIN_SKILL = 52


class _SkillNature(enum.Enum):
    Offensive = 0
    Resurrection = 9


class _FakeSkillData:
    MaxSkillData = 3447

    def get_skill(self, skill_id: int) -> SimpleNamespace:
        return SimpleNamespace(Nature=9 if skill_id in RES_SKILLS else 0)


def _load_module() -> Any:
    heroai = types.ModuleType("Py4GWCoreLib.HeroAI")
    heroai.__path__ = [str(HEROAI_DIR)]
    stubs: dict[str, object] = {
        "Py4GW": MagicMock(),
        "PyImGui": MagicMock(),
        "Py4GWCoreLib": MagicMock(),
        "Py4GWCoreLib.GlobalCache": MagicMock(),
        "Py4GWCoreLib.GlobalCache.SharedMemory": MagicMock(),
        "Py4GWCoreLib.GlobalCache.WhiteboardLocks": MagicMock(),
        "Py4GWCoreLib.ImGui_src": MagicMock(),
        "Py4GWCoreLib.ImGui_src.IconsFontAwesome5": MagicMock(),
        "Py4GWCoreLib.py4gwcorelib_src": MagicMock(),
        "Py4GWCoreLib.py4gwcorelib_src.Console": MagicMock(),
        "Py4GWCoreLib.routines_src": MagicMock(),
        "Py4GWCoreLib.routines_src.behaviourtrees_src": MagicMock(),
        "Py4GWCoreLib.routines_src.behaviourtrees_src.botting_multibox": MagicMock(),
        "Py4GWCoreLib.HeroAI": heroai,
        "Py4GWCoreLib.HeroAI.settings": MagicMock(),
        "Py4GWCoreLib.HeroAI.types": SimpleNamespace(SkillNature=_SkillNature),
        "Py4GWCoreLib.HeroAI.combat": SimpleNamespace(custom_skill_data_handler=_FakeSkillData()),
    }
    name = "Py4GWCoreLib.HeroAI.resurrection_scroll"
    with patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location(name, HEROAI_DIR / "resurrection_scroll.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        # _is_res_skill imports .combat when called: keep the stubs reachable for the tests.
        setattr(module, "_test_stubs", stubs)
    return module


class ResurrectionScrollResSkillTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mod: Any = _load_module()
        self.modules = patch.dict(sys.modules, self.mod._test_stubs)
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.mod.Skill = SimpleNamespace(GetNameFromWiki=lambda skill_id: f"skill {skill_id}")

    def test_only_skills_heroai_marks_as_resurrection_count(self) -> None:
        self.assertTrue(self.mod._is_res_skill(2))
        self.assertTrue(self.mod._is_res_skill(306))
        self.assertFalse(self.mod._is_res_skill(PLAIN_SKILL), "52 is Panic, which the old list called Rebirth")
        self.assertFalse(self.mod._is_res_skill(0))
        self.assertFalse(self.mod._is_res_skill(99999), "ids outside HeroAI's table are not res skills")

    def test_first_res_skill_on_a_bar_is_named(self) -> None:
        self.assertEqual(self.mod._find_res_skill([PLAIN_SKILL, 306, 2]), "skill 306")
        self.assertIsNone(self.mod._find_res_skill([PLAIN_SKILL, 7]))

    def test_own_bar_is_cached_and_heroes_count_only_under_the_lease(self) -> None:
        mod = self.mod
        mod.Player = SimpleNamespace(GetAgentID=lambda: 10)
        mod.Agent = SimpleNamespace(GetNameByID=lambda agent_id: f"agent {agent_id}")
        mod.GLOBAL_CACHE = SimpleNamespace(ShMem=SimpleNamespace(GetAllAccountData=lambda: []))
        hero_bar = [SimpleNamespace(id=SimpleNamespace(id=PLAIN_SKILL)), SimpleNamespace(id=SimpleNamespace(id=306))]
        mod.SkillBar = SimpleNamespace(GetSkillbar=lambda: [2, PLAIN_SKILL], GetHeroSkillbar=lambda _position: hero_bar)
        mod.Party = SimpleNamespace(
            GetHeroCount=lambda: 1,
            Heroes=SimpleNamespace(GetHeroAgentIDByPartyPosition=lambda _position: 50),
        )

        mod._build_res_cache()

        self.assertEqual(mod._res_cache, [(10, "agent 10", "skill 2", (2,))])
        self.assertEqual(mod._lease_res_cache, [(50, "agent 50", "skill 306", (306,))])
        self.assertTrue(mod._cache_built)

    def _holders_setup(self, recharge: float, energy: float, spirits: list[tuple[float, float]]) -> Any:
        mod = self.mod
        mod._res_cache = [(20, "ally", "skill 2", (2,))]
        mod._lease_res_cache = []
        shared = SimpleNamespace(
            AgentData=SimpleNamespace(
                AgentID=20,
                Skillbar=SimpleNamespace(CastingSkillID=0, Skills=[SimpleNamespace(Id=2, Recharge=recharge)]),
                Energy=SimpleNamespace(Current=energy, Max=50),
            )
        )
        mod.GLOBAL_CACHE = SimpleNamespace(ShMem=SimpleNamespace(GetAllActiveSlotsData=lambda: [shared]))
        mod.Player = SimpleNamespace(GetAgentID=lambda: 10)
        mod.Agent = SimpleNamespace(
            IsValid=lambda _a: True,
            IsDead=lambda _a: False,
            IsAlive=lambda _a: True,
            GetXY=lambda agent_id: (0.0, 0.0),
            GetPlayerNumber=lambda _a: 7,
        )
        mod.SpiritModelID = SimpleNamespace(FROZEN_SOIL=SimpleNamespace(value=7))
        mod.AgentArray = SimpleNamespace(GetSpiritPetArray=lambda: [99] * len(spirits))
        mod.Range = SimpleNamespace(Spirit=SimpleNamespace(value=2500.0))
        mod.Skill = SimpleNamespace(Data=SimpleNamespace(GetEnergyCost=lambda _s: 10))
        return mod

    def test_ready_only_skips_a_recharging_or_drained_holder(self) -> None:
        mod = self._holders_setup(recharge=5.0, energy=1.0, spirits=[])
        self.assertTrue(mod._alive_party_member_has_res_skill(), "any alive holder counts without ready-only")
        self.assertFalse(mod._alive_party_member_has_res_skill(ready_only=True), "recharging: cannot res now")
        mod = self._holders_setup(recharge=0.0, energy=0.1, spirits=[])
        self.assertFalse(mod._alive_party_member_has_res_skill(ready_only=True), "5 energy < 10 cost")
        mod = self._holders_setup(recharge=0.0, energy=1.0, spirits=[])
        self.assertTrue(mod._alive_party_member_has_res_skill(ready_only=True), "recharged with energy: can res")

    def test_holder_inside_frozen_soil_never_counts(self) -> None:
        mod = self._holders_setup(recharge=0.0, energy=1.0, spirits=[(0.0, 0.0)])
        self.assertFalse(mod._alive_party_member_has_res_skill(), "Frozen Soil blocks res skills")


if __name__ == "__main__":
    unittest.main()
