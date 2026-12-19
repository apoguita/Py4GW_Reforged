from __future__ import annotations
import ast
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, cast
import unittest
import sys
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[2]
def load(relative: str, names: list[str], scope: dict[str, Any]) -> dict[str, Any]:
    tree = ast.parse((ROOT / relative).read_text(encoding="utf-8-sig"))
    nodes: list[ast.stmt] = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    namespace: dict[str, Any] = {"__name__": "offline_owner", **scope}
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), relative, "exec"), namespace)
    return namespace
class WailTests(unittest.TestCase):
    def test_casting_entry_points_share_policy(self) -> None:
        class OtherSkills:
            junundu_wail = 1865

            def __getattr__(self, _name: str) -> int:
                return -1

        state = SimpleNamespace(health=1.0, dead=1, enemies=True)
        get_id: Callable[[str], int] = lambda name: -1
        condition: Callable[..., bool] = lambda *args: True
        health: Callable[[int], float] = lambda _: state.health
        dead_members: Callable[[float], list[int]] = lambda _: list(range(state.dead))
        nearest_enemy: Callable[[float], int] = lambda _: int(state.enemies)
        energy: Callable[[int], float] = lambda _: 1.0
        skill = SimpleNamespace(skill_id=1865, custom_skill_data=SimpleNamespace(
            Nature=0, Conditions=SimpleNamespace(UniqueProperty=True, LessLife=0.5)))
        scope: dict[str, Any] = {
            "__package__": "offline_hero", "cast": cast, "CastConditions": SimpleNamespace, "_SkillIDLike": SimpleNamespace,
            "GLOBAL_CACHE": SimpleNamespace(Skill=SimpleNamespace(GetID=get_id)),
            "SkillNature": SimpleNamespace(Resurrection=SimpleNamespace(value=99)),
            "Agent": SimpleNamespace(GetHealth=health),
            "Player": SimpleNamespace(GetAgentID=lambda: 1),
            "Range": SimpleNamespace(Earshot=SimpleNamespace(value=1000)),
            "Routines": SimpleNamespace(Checks=SimpleNamespace(Skills=SimpleNamespace(AreOvercastConditionsMet=condition)), Agents=SimpleNamespace(
                GetDeadAllyArray=dead_members,
                GetNearestEnemy=nearest_enemy)),
        }
        policy = load("Py4GWCoreLib/HeroAI/combat.py", ["should_use_junundu_wail"], {})["should_use_junundu_wail"]
        scope["should_use_junundu_wail"] = policy
        hero = load("Py4GWCoreLib/HeroAI/combat.py", ["AreCastConditionsMet"], scope)["AreCastConditionsMet"]
        manager = load("Py4GWCoreLib/SkillManager.py", ["_AreCastConditionsMet", "AreCastConditionsMet"], scope)
        def no_diagnostic(*args: object) -> None:
            pass
        owner = SimpleNamespace(_note_dagger_decision=no_diagnostic, skills=[skill], junundu_wail=1865, unique_skills=OtherSkills(), GetEnergyValues=energy)
        # Earlier unique-skill branches compare these IDs before reaching Wail.
        tree = ast.parse((ROOT / "Py4GWCoreLib/HeroAI/combat.py").read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self" and not hasattr(owner, node.attr):
                setattr(owner, node.attr, -1)
        empty_effects: Callable[[int], list[int]] = lambda _: []
        with patch.dict(sys.modules, {"offline_hero.utils": SimpleNamespace(GetEffectAndBuffIds=empty_effects)}):
            for dead, enemies, expected in [(1, True, False), (2, True, True), (1, False, True), (0, False, False)]:
                state.dead, state.enemies = dead, enemies
                with self.subTest(dead=dead, enemies=enemies):
                    self.assertEqual(hero(owner, 0, 1), expected)
                    self.assertEqual(manager["AreCastConditionsMet"](owner, 0, 1), expected)
                    self.assertEqual(manager["_AreCastConditionsMet"](0, 1, [skill], OtherSkills(), None, 1.0, None, [], []), expected)

    def test_combat_and_recovery_boundaries(self) -> None:
        gate = load("Py4GWCoreLib/HeroAI/combat.py", ["should_use_junundu_wail"], {})["should_use_junundu_wail"]
        for health, dead, enemies, expected in [(1., 0, True, False), (.1, 1, True, False), (1., 2, True, True), (1., 1, False, True), (.4, 0, False, True), (.5, 0, False, False)]:
            with self.subTest(health=health, dead=dead, enemies=enemies):
                self.assertEqual(gate(health, .5, dead, enemies), expected)
if __name__ == "__main__": unittest.main(verbosity=2)
