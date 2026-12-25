from __future__ import annotations

import ast
import sys
import unittest
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any
from typing import Callable
from typing import cast
from unittest.mock import patch

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]

def definition(file: str, name: str, scope: dict[str, Any], *, method: bool=False) -> Any:
    tree = ast.parse((ROOT / file).read_text(encoding='utf-8-sig'))
    nodes = [n for n in ast.walk(tree) if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name == name]
    if method:
        nodes = [n for n in nodes if isinstance(n, ast.FunctionDef) and n.args.args and (n.args.args[0].arg == 'self')]
    assert len(nodes) == 1, (file, name, len(nodes))
    node = nodes[0]
    if isinstance(node, ast.FunctionDef):
        node.decorator_list = []
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), file, 'exec'), scope)
    return scope[name]

class OrderPolicyTests(unittest.TestCase):

    def setUp(self) -> None:

        def _observation_1(agent: Any) -> Any:
            return self.effects

        def _observation_2(slot: int) -> int:
            return self.bar[slot - 1]

        def _observation_3(skill: Any) -> Any:
            return (0, 'Enchantment')

        def _observation_4(skill: Any) -> Any:
            return (0, 'Dervish')

        def _observation_5() -> Any:
            return 99
        self.bar = [1499, 1490, 1, 2, 3, 4, 5, 6]
        self.effects: list[Any] = []
        self.policy_scope: dict[str, Any] = {'dataclass': dataclass}
        self.Policy = definition('apps/py4gw/engine/systems/hero_ai/custom_skills/skill_types.py', 'EnchantmentOrderPolicy', self.policy_scope)
        self.teardown = self.Policy(1499, 'Dervish', require_newest=True, allow_ooc_when_newest=True)
        self.refresh = self.Policy(1499, 'Dervish', refresh_when_covered=True)
        self.cache: Any = NS(Effects=NS(GetEffects=_observation_1), SkillBar=NS(GetSkillIDBySlot=_observation_2), Skill=NS(GetType=_observation_3, GetProfession=_observation_4))
        self.player: Any = NS(GetAgentID=_observation_5, GetXY=lambda: (0.0, 0.0))
        self.checks: Any = NS(Skills=NS())
        self.scope: dict[str, Any] = {'Checks': self.checks, 'EnchantmentOrderPolicy': self.Policy, 'cast': cast, 'Callable': Callable, '_EnchantmentEffectLike': object, '_EnchantmentSkillCatalogLike': object, '_EnchantmentSkillbarLike': object}
        newest = definition('apps/py4gw/engine/systems/game_checks/Checks.py', 'GetNewestEnchantment', self.scope)
        evaluate = definition('apps/py4gw/engine/systems/game_checks/Checks.py', 'GetEnchantmentOrderState', self.scope)
        self.checks.Skills.GetNewestEnchantment = newest
        self.checks.Skills.GetEnchantmentOrderState = evaluate
        self.modules = patch.dict(sys.modules, {'py4gw': NS(GLOBAL_CACHE=self.cache, Player=self.player, Routines=NS(Checks=self.checks), Agent=NS(), AgentArray=NS(), Range=NS()), 'py4gw.engine.systems.hero_ai.types': NS(Skilltarget=NS(), SkillType=NS()), 'py4gw.engine.game.Agent': NS(Agent=NS()), 'py4gw.engine.game.Skill': NS(Skill=NS()), 'py4gw.engine.game_data.game_data_enums': NS(Allegiance=NS(), Range=NS())})
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def active(self, *pairs: tuple[int, int]) -> None:
        self.effects = [NS(skill_id=skill, timestamp=stamp, duration=8.0, time_elapsed=0) for skill, stamp in pairs]

    def test_actual_dervish_registration_owns_the_rules(self) -> None:

        class Values:

            def __getattr__(self, name: str) -> Any:
                return NS(value=1)
        ids = {'Pious_Renewal': 1499}

        def skill_id(name: str) -> int:
            if name not in ids:
                ids[name] = len(ids) + 100
            return ids[name]
        scope: dict[str, Any] = {'EnchantmentOrderPolicy': self.Policy, 'Range': Values(), 'SkillNature': Values(), 'Skilltarget': Values(), 'SkillType': Values(), 'GLOBAL_CACHE': NS(Skill=NS(GetID=skill_id))}
        definition('apps/py4gw/engine/systems/hero_ai/custom_skills/skill_types.py', 'CastConditions', scope)
        custom = definition('apps/py4gw/engine/systems/hero_ai/custom_skills/skill_types.py', 'CustomSkill', scope)
        registry = [custom() for _ in range(2000)]
        dervish = definition('apps/py4gw/engine/systems/hero_ai/custom_skills/dervish.py', 'DervishSkills', scope)
        dervish(registry)
        self.assertTrue(registry[1499].EnchantmentOrder.refresh_when_covered)
        teardown_names = ('Eremites_Attack', 'Irresistible_Sweep', 'Irresistible_Sweep_PvP', 'Pious_Assault', 'Pious_Assault_PvP', 'Reapers_Sweep', 'Rending_Sweep', 'Twin_Moon_Sweep', 'Twin_Moon_Sweep_PvP', 'Wearying_Strike', 'Wounding_Strike', 'Wounding_Strike_PvP', 'Pious_Fury', 'Pious_Fury_PvP')
        for name in teardown_names:
            with self.subTest(skill=name):
                policy = registry[ids[name]].EnchantmentOrder
                self.assertEqual(policy.effect_skill_id, 1499)
                self.assertTrue(policy.require_newest)
        self.assertIsNone(registry[ids['Mystic_Regeneration']].EnchantmentOrder)

    def test_skillmanager_dispatch_rechecks_after_selection(self) -> None:

        def _observation_1(skill: Any) -> Any:
            return 0

        def _observation_2(skill: Any) -> Any:
            return 0

        def _observation_3(*args: Any) -> Any:
            return calls.append(args)

        def _observation_4(target: Any) -> Any:
            return True

        def _observation_5(slot: Any) -> Any:
            return True

        def _observation_6(slot: Any) -> Any:
            return True

        def _observation_7() -> Any:
            return None

        def _observation_8() -> Any:
            return None

        def _observation_9(delay: Any) -> Any:
            return None

        def _observation_10() -> Any:
            return None

        def _observation_11() -> Any:
            return 0
        calls: list[Any] = []
        self.cache.Skill.Data = NS(GetActivation=_observation_1, GetAftercast=_observation_2)
        self.cache.SkillBar.UseSkill = _observation_3
        scope: dict[str, Any] = {'Checks': self.checks, 'Routines': NS(Checks=self.checks), 'cast': cast, '_CustomSkillDataLike': object, 'GLOBAL_CACHE': self.cache, 'Agent': NS(IsLiving=_observation_4), 'SkillType': NS(Attack=NS(value=1))}
        handle = definition('apps/py4gw/engine/systems/hero_ai/skill_manager.py', '_HandleCombat', scope, method=True)

        def selected(slot: int) -> tuple[bool, int]:
            self.active((1499, 100), (1500, 200))
            return (True, 42)
        owner: Any = NS(skill_pointer=0, skill_order=[0], skills=[NS(skill_id=1490, custom_skill_data=NS(EnchantmentOrder=self.teardown))], IsSkillReady=_observation_5, IsOOCSkill=_observation_6, IsReadyToCast=selected, AdvanceSkillPointer=_observation_7, ResetSkillPointer=_observation_8, fast_casting_exists=False, aftercast_timer=NS(SetThrottleTime=_observation_9, Reset=_observation_10), ping_handler=NS(GetCurrentPing=_observation_11))
        self.active((1499, 100))
        self.assertFalse(handle(owner))
        self.assertEqual(calls, [])

    def test_bar_variations_and_non_pious_bars(self) -> None:
        for position in range(8):
            self.bar = list(range(10, 18))
            self.bar[position] = 1499
            self.active((1499, 200))
            self.assertEqual(self.checks.Skills.GetEnchantmentOrderState(self.teardown), (True, False, True))
        self.bar = list(range(10, 18))
        self.active((1500, 300))
        self.assertEqual(self.checks.Skills.GetEnchantmentOrderState(self.teardown), (True, False, False))
        self.assertEqual(self.checks.Skills.GetEnchantmentOrderState(None), (True, False, False))
        self.assertEqual(self.checks.Skills.GetEnchantmentOrderState(self.Policy(0, 'Dervish', require_newest=True)), (True, False, False))


    def test_order_refresh_expiry_and_unknown(self) -> None:
        self.active((1499, 100), (1500, 200))
        self.assertEqual(self.checks.Skills.GetEnchantmentOrderState(self.teardown), (False, False, False))
        self.assertEqual(self.checks.Skills.GetEnchantmentOrderState(self.refresh), (True, True, False))
        for pairs in [((1499, 0),), ((1499, 100), (1500, 100)), ()]:
            self.active(*pairs)
            self.assertFalse(self.checks.Skills.GetEnchantmentOrderState(self.teardown)[0])
        self.active((1499, 100), (1500, 200))
        self.effects[-1].time_elapsed = 8000
        self.assertTrue(self.checks.Skills.GetEnchantmentOrderState(self.teardown)[0])

    def test_skillmanager_ooc_entry_point(self) -> None:
        scope: dict[str, Any] = {'Checks': self.checks, 'Routines': NS(Checks=self.checks), 'cast': cast, '_CustomSkillDataLike': object}
        live = definition('apps/py4gw/engine/systems/hero_ai/skill_manager.py', 'IsOOCSkill', scope)
        skills = [NS(custom_skill_data=NS(EnchantmentOrder=self.teardown))]
        self.active((1499, 100))
        self.assertTrue(live(NS(skills=skills), 0))

    def test_heroai_dispatch_rechecks_after_selection(self) -> None:

        def _observation_1(*args: Any) -> Any:
            return False

        def _observation_2() -> Any:
            return False

        def _observation_3() -> Any:
            return False

        def _observation_4() -> Any:
            return False

        def _observation_5(*args: Any) -> Any:
            return None

        def _observation_6(cached: Any) -> Any:
            return None

        def _observation_7(slot: Any) -> Any:
            return None

        def _observation_8() -> Any:
            return None
        scope: dict[str, Any] = {'Checks': self.checks, 'Routines': NS(Checks=self.checks), 'manage_maintained_effects': _observation_1}
        handle = definition('apps/py4gw/engine/systems/hero_ai/combat.py', 'HandleCombat', scope)

        def selected(ooc: bool=False) -> tuple[int, int]:
            self.active((1499, 100), (1500, 200))
            return (0, 42)
        owner: Any = NS(_has_soul_taker=_observation_2, _has_supported_scythe_teardown_bar=_observation_3, _maintained_effect_drop_deadlines={}, skill_order=[0], is_skill_enabled=[True], _acquire_hero_engagement_target=_observation_4, _note_dagger_decision=_observation_5, pending_melee_engagement_target_id=0, _manage_soul_ignition_upkeep=lambda: False, _maybe_call_leader_selected_target=_observation_6, FindCastableSkill=selected, skills=[NS(skill_id=1490, custom_skill_data=NS(EnchantmentOrder=self.teardown))], SetSkillPointer=_observation_7, ResetSkillPointer=_observation_8)
        self.active((1499, 100))
        self.assertFalse(handle(owner))

    def test_buildmgr_checks_before_readiness_and_dispatch(self) -> None:

        def _observation_1(skill: Any) -> Any:
            return NS(Conditions=NS(), EnchantmentOrder=self.teardown)
        scope: dict[str, Any] = {}
        readiness = definition('apps/py4gw/engine/bot_building/build_base/build_mgr.py', '_meets_custom_skill_shared_conditions', scope)
        dispatch = definition('apps/py4gw/engine/bot_building/build_base/build_mgr.py', '_validate_target_for_skill_cast', scope)
        owner: Any = NS(GetCustomSkill=_observation_1)
        self.active((1499, 100), (1500, 200))
        self.assertFalse(readiness(owner, 1490))
        self.assertFalse(dispatch(owner, 1490, 42))
if __name__ == '__main__':
    unittest.main(verbosity=2)
