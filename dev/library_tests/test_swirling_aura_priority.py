from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]

class SwirlingAuraTests(unittest.TestCase):
    def test_registered_selector_uses_shared_decision(self) -> None:
        source = (ROOT/'apps/py4gw/engine/systems/hero_ai/custom_skills/elementalist.py').read_text(encoding='utf-8-sig')
        tree = ast.parse(source)
        selector = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_swirling_aura_decision')
        register = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '__init__')
        ids: dict[str, int] = {}
        def get_id(name: str) -> int:
            return ids.setdefault(name, len(ids)+1)
        class Value:
            def __init__(self, value: int): self.value = value
        class Values:
            def __getattr__(self, name: str) -> Value: return Value(get_id(name))
        class Conditions:
            def __getattr__(self, name: str) -> Any: return SimpleNamespace()
        class Skill:
            def __init__(self) -> None:
                self.Conditions = Conditions()
                self.DecisionSelector: Any = None
        def decision(nature: int) -> int: return nature
        def unused_selector(distance: float) -> None: return None
        scope: dict[str, Any] = dict(GLOBAL_CACHE=SimpleNamespace(Skill=SimpleNamespace(GetID=get_id)),
            Range=Values(), SkillNature=Values(), Skilltarget=Values(), SkillType=Values(),
            CustomSkill=Skill, SkillDecision=decision, _icy_prism_decision=unused_selector,
            SOUL_IGNITION=9000, _soul_ignition_decision=unused_selector,
            _invoke_lightning_decision=unused_selector, _arc_lightning_decision=unused_selector,
            _lightning_javelin_decision=unused_selector, _shell_shock_decision=unused_selector)
        exec(compile(ast.Module(body=[selector, register], type_ignores=[]), str(ROOT), 'exec'), scope)
        skills: dict[int, Any] = {}
        scope['__init__'](SimpleNamespace(), skills)
        fn = skills[ids['Swirling_Aura']].DecisionSelector
        self.assertIs(fn, scope['_swirling_aura_decision'])
        def get_overcast(agent_id: int) -> float: return overcast
        for overcast, expected in ((0., 'Buff'), (1., 'SelfTargeted')):
            with patch.dict(sys.modules, {'py4gw': SimpleNamespace(
                Player=SimpleNamespace(GetAgentID=lambda: 1),
                Agent=SimpleNamespace(GetOvercast=get_overcast))}):
                self.assertEqual(fn(1248), get_id(expected))

if __name__ == '__main__': unittest.main(verbosity=2)
