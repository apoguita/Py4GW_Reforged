from __future__ import annotations

import ast
import unittest
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from typing import Callable
from typing import cast

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
def load(relative: str, names: list[str], scope: dict[str, Any]) -> dict[str, Any]:
    tree = ast.parse((ROOT / relative).read_text(encoding="utf-8-sig"))
    nodes: list[ast.stmt] = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    namespace: dict[str, Any] = {"__name__": "offline_owner", **scope}
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), relative, "exec"), namespace)
    return namespace
class MeleeTests(unittest.TestCase):
    def test_canonical_auto_attack_handles_pending_spell(self) -> None:
        import sys
        from unittest.mock import patch
        state = SimpleNamespace(casting=True, melee=True, map_id=1, target=99, called=88)
        calls: list[int] = []
        melee: Callable[[int], bool] = lambda _: state.melee
        casting: Callable[[int], bool] = lambda _: state.casting
        valid: Callable[[int], bool] = lambda t: t in (88, 99)
        no: Callable[[int], bool] = lambda _: False
        yes: Callable[[int], bool] = lambda _: True
        allegiance: Callable[[int], tuple[int, str]] = lambda _: (0, "Enemy")
        position: Callable[[int], tuple[float, float]] = lambda _: (0., 0.)
        distance: Callable[[object, object], float] = lambda a, b: 0.0
        nearest: Callable[[float], int] = lambda _: 99
        scope: dict[str, Any] = {
            "cast": cast, "Callable": Callable,
            "Agent": SimpleNamespace(IsMelee=melee, IsCasting=casting,
                IsHoldingItem=no, IsAttacking=no, IsValid=valid,
                IsDead=no, GetAllegiance=allegiance, GetXY=position),
            "Player": SimpleNamespace(GetAgentID=lambda: 1, GetTargetID=lambda: state.target, GetXY=lambda: (0., 0.)),
            "SkillType": SimpleNamespace(Attack=SimpleNamespace(value=1)),
            "Utils": SimpleNamespace(Distance=distance),
            "Routines": SimpleNamespace(Agents=SimpleNamespace(GetNearestEnemy=nearest)),
        }
        methods = load("apps/py4gw/engine/systems/hero_ai/combat.py", ["_queue_melee_engagement_after_skill",
            "_is_valid_current_enemy_target", "_is_valid_call_target", "ChooseTarget", "HandleAutoAttack"], scope)
        def nothing(*args: object, **kwargs: object) -> None:
            pass
        owner: Any = SimpleNamespace(pending_melee_engagement_target_id=0, pending_melee_engagement_map_id=0,
            in_aggro=True, is_targeting_enabled=True, is_combat_enabled=True, in_casting_routine=False,
            _is_blacklisted_enemy_target=no, _bridge_enemy_target_allowed=yes, _bridge_policy_uses_melee_weapon=lambda: False, _is_target_within_guard_anchor_range=yes,
            get_combat_distance=lambda: 1000, GetPartyTarget=lambda: state.called,
            SafeInteract=calls.append, MaybeCallCombatTarget=nothing, ResetSkillPointer=lambda: None)
        for name in ("_queue_melee_engagement_after_skill", "_is_valid_current_enemy_target", "_is_valid_call_target", "ChooseTarget", "HandleAutoAttack"):
            fn = methods[name]
            setattr(owner, name, partial(fn, owner))
        cache = SimpleNamespace(auto_attack_time=0, GetWeaponAttackAftercast=lambda: 1000,
            auto_attack_timer=SimpleNamespace(HasElapsed=no, Reset=lambda: None),
            data=SimpleNamespace(weapon_type=1))
        skill = SimpleNamespace(custom_skill_data=SimpleNamespace(SkillType=2))
        with patch.dict(sys.modules, {"py4gw": SimpleNamespace(Map=SimpleNamespace(GetMapID=lambda: state.map_id))}):
            owner._queue_melee_engagement_after_skill(skill, 99)
            self.assertFalse(owner.HandleAutoAttack(cache))
            self.assertEqual(owner.pending_melee_engagement_target_id, 99)
            state.casting = False
            self.assertTrue(owner.HandleAutoAttack(cache))
            self.assertEqual(calls, [88], "resume must use normal called-target priority, not a second target rule")
            self.assertFalse(owner.HandleAutoAttack(cache))
            self.assertEqual(calls, [88], "pending handoff is consumed once")
            owner._queue_melee_engagement_after_skill(skill, 99)
            state.map_id = 2
            self.assertFalse(owner.HandleAutoAttack(cache))
            self.assertEqual(owner.pending_melee_engagement_target_id, 0)
            owner._queue_melee_engagement_after_skill(skill, 99)
            owner.in_aggro = False
            self.assertFalse(owner.HandleAutoAttack(cache))
            self.assertEqual(owner.pending_melee_engagement_target_id, 0)
            state.melee = False
            owner._queue_melee_engagement_after_skill(skill, 99)
            self.assertEqual(owner.pending_melee_engagement_target_id, 0)

if __name__ == "__main__": unittest.main(verbosity=2)
