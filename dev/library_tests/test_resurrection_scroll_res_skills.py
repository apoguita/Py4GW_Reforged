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
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import fake_core  # noqa: F401

REPO = Path(__file__).resolve().parents[2]
HEROAI_DIR = REPO / "apps" / "py4gw" / "engine" / "systems" / "hero_ai"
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
    heroai = types.ModuleType("py4gw.engine.systems.hero_ai")
    heroai.__path__ = [str(HEROAI_DIR)]
    stubs: dict[str, object] = {
        "Py4GW": MagicMock(),
        "PyImGui": MagicMock(),
        "py4gw": MagicMock(),
        "py4gw.engine.systems.global_cache": MagicMock(),
        "py4gw.engine.systems.accounts.shared_memory_manager": MagicMock(),
        "py4gw.engine.systems.accounts.whiteboard_locks": MagicMock(),
        "py4gw.engine.basics.ui.imgui": MagicMock(),
        "py4gw.engine.basics.ui.imgui.IconsFontAwesome5": MagicMock(),
        "py4gw.engine.basics": MagicMock(),
        "py4gw.engine.basics.Console": MagicMock(),
        "py4gw.engine.bot_building.steps": MagicMock(),
        "py4gw.engine.bot_building.steps.behaviour_trees": MagicMock(),
        "py4gw.engine.systems.hero_ai": heroai,
        "py4gw.engine.systems.hero_ai.settings": MagicMock(),
        "py4gw.engine.systems.hero_ai.types": SimpleNamespace(SkillNature=_SkillNature),
        "py4gw.engine.systems.hero_ai.combat": SimpleNamespace(custom_skill_data_handler=_FakeSkillData()),
    }
    name = "py4gw.engine.systems.hero_ai.resurrection_scroll"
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

        self.assertEqual(mod._res_cache, [(10, "agent 10", "skill 2")])
        self.assertEqual(mod._lease_res_cache, [(50, "agent 50", "skill 306")])
        self.assertTrue(mod._cache_built)


if __name__ == "__main__":
    unittest.main()
