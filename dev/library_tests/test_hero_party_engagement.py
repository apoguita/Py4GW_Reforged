from __future__ import annotations

import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
def load(relative: str, names: list[str], scope: dict[str, Any]) -> dict[str, Any]:
    tree = ast.parse((ROOT / relative).read_text(encoding="utf-8-sig"))
    nodes: list[ast.stmt] = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    namespace: dict[str, Any] = {"__name__": "offline_owner", **scope}
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), relative, "exec"), namespace)
    return namespace
class HeroEngagementTests(unittest.TestCase):
    def test_enemies_near_heroes_skips_dead_heroes_dead_enemies_and_blacklist(self) -> None:
        positions = {2: (0, 0), 5: (9000, 0), 3: (100, 0), 6: (200, 0), 7: (300, 0), 8: (9100, 0)}
        class Filter:
            @staticmethod
            def ByDistance(ids: Any, xy: Any, distance: float) -> Any:
                return [i for i in ids if abs(positions[i][0] - xy[0]) <= distance]
        scope: dict[str, Any] = {"Range": SimpleNamespace(Spellcast=SimpleNamespace(value=1248)), "GLOBAL_CACHE": SimpleNamespace(Party=SimpleNamespace(GetHeroes=lambda: [SimpleNamespace(agent_id=2), SimpleNamespace(agent_id=5), SimpleNamespace(agent_id=0)])), "AgentArray": SimpleNamespace(Filter=Filter), "Agent": SimpleNamespace(IsAlive=lambda agent: agent not in (5, 6), GetXY=lambda agent: positions[agent]), "EnemyBlacklist": lambda: SimpleNamespace(is_blacklisted=lambda agent: agent == 7)}
        search = load("apps/py4gw/engine/systems/hero_ai/targeting.py", ["GetEnemiesNearHeroes"], scope)["GetEnemiesNearHeroes"]
        self.assertEqual(search([3, 6, 7, 8], 1248), [3], "dead hero 5 must not detect enemy 8")
    def test_detect_and_acquire_hero_fight_without_player_target(self) -> None:
        positions = {1: (0, 0), 2: (2000, 0), 3: (2100, 0), 4: (8000, 0)}
        calls: list[int] = []
        class Filter:
            @staticmethod
            def ByDistance(ids: Any, xy: Any, distance: float) -> Any:
                return [i for i in ids if abs(positions[i][0] - xy[0]) <= distance]
        scope: dict[str, Any] = {"Range": SimpleNamespace(Spellcast=SimpleNamespace(value=1248), SafeCompass=SimpleNamespace(value=5000)), "GLOBAL_CACHE": SimpleNamespace(Party=SimpleNamespace(GetHeroes=lambda: [SimpleNamespace(agent_id=2)])), "AgentArray": SimpleNamespace(Filter=Filter, GetEnemyArray=lambda: [3, 4]), "Agent": SimpleNamespace(IsAlive=lambda agent: True, IsValid=lambda agent: True, GetXY=lambda agent: positions[agent], GetAllegiance=lambda agent: (0, "Enemy")), "Player": SimpleNamespace(GetXY=lambda: positions[1], GetTargetID=lambda: 0), "Utils": SimpleNamespace(Distance=lambda a, b: abs(a[0] - b[0])), "EnemyBlacklist": lambda: SimpleNamespace(is_blacklisted=lambda agent: False)}
        search = load("apps/py4gw/engine/systems/hero_ai/targeting.py", ["GetEnemiesNearHeroes"], scope)["GetEnemiesNearHeroes"]
        scope["GetEnemiesNearHeroes"] = search
        cache = SimpleNamespace(data=SimpleNamespace(hero_in_aggro=bool(search([3, 4], 1248))))
        self.assertTrue(cache.data.hero_in_aggro)
        methods = load("apps/py4gw/engine/systems/hero_ai/combat.py", ["_nearest_enemy_engaging_heroes", "_acquire_hero_engagement_target"], scope)
        owner: Any = SimpleNamespace(cached_data=cache, _is_target_within_guard_anchor_range=lambda agent: True, _is_blacklisted_enemy_target=lambda agent: False, SafeInteract=calls.append, MaybeCallCombatTarget=lambda *args, **kwargs: None)
        owner._nearest_enemy_engaging_heroes = lambda: methods["_nearest_enemy_engaging_heroes"](owner)
        self.assertTrue(methods["_acquire_hero_engagement_target"](owner))
        self.assertEqual(calls, [3], "join the nearby hero enemy, never the out-of-compass enemy")
        owner._is_target_within_guard_anchor_range = lambda agent: False
        self.assertFalse(methods["_acquire_hero_engagement_target"](owner))
        self.assertEqual(calls, [3], "guard-anchor refusal must issue no second interaction")
if __name__ == "__main__": unittest.main(verbosity=2)
