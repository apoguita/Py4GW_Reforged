"""Execute staged owners/entrypoints with only native/game observations doubled."""
from __future__ import annotations
import __future__ as future_flags

import ast
import copy
import dataclasses
import sys
import unittest
from enum import Enum
from enum import IntEnum
from enum import auto
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace as NS
from typing import Any
from typing import Callable
from typing import cast

import fake_core  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT
if '--baseline' in sys.argv:
    sys.argv.remove('--baseline')

def load(relative: str, symbol: str, namespace: dict[str, Any], source: Path=SOURCE) -> Any:
    path = source / 'apps' / 'py4gw' / relative
    nodes = ast.parse(path.read_text(encoding='utf-8-sig')).body
    parts = symbol.split('.')
    node: ast.ClassDef | ast.FunctionDef | None = None
    for part in parts:
        node = next((n for n in nodes if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name == part))
        nodes = node.body
    assert node is not None
    if isinstance(node, ast.FunctionDef):
        node.decorator_list = []
    code = ast.Module(body=[node], type_ignores=[])
    exec(compile(ast.fix_missing_locations(code), relative, 'exec', flags=future_flags.annotations.compiler_flag), namespace)
    return namespace[parts[-1]]

def native0(callback: Callable[[], Any]) -> Any:
    return callback

def native1(callback: Callable[[Any], Any]) -> Any:
    return callback

def native2(callback: Callable[[Any, Any], Any]) -> Any:
    return callback

def native3(callback: Callable[[Any, Any, Any], Any]) -> Any:
    return callback

def always(*args: Any, **kwargs: Any) -> bool:
    return True

def never(*args: Any, **kwargs: Any) -> bool:
    return False

def noop(*args: Any, **kwargs: Any) -> None:
    return None

def module(name: str, **values: Any) -> ModuleType:
    result = ModuleType(name)
    result.__dict__.update(values)
    sys.modules[name] = result
    return result

class Policies(unittest.TestCase):

    def use_skill(self, slot: int, **kwargs: Any) -> None:
        self.state.casts.append((slot, kwargs))

    def setUp(self) -> None:
        self.saved_modules = dict(sys.modules)
        self.addCleanup(self.restore_modules)
        self.state = NS(frame=1, map=26, player=1, overcast=0.0, scans=0, casts=[], validates=[])
        self.points = {2: (100.0, 0.0), 3: (110.0, 0.0), 4: (600.0, 0.0)}
        self.enemies = [2, 3, 4]
        self.hexes = {2, 4}
        self.blacklist: set[int] = set()
        self.player = NS(GetAgentID=native0(lambda: self.state.player), GetXY=native0(lambda: (0.0, 0.0)), GetTargetID=native0(lambda: 99))
        self.agent = NS(IsValid=native1(lambda a: a in self.points), IsAlive=native1(lambda a: a in self.points), IsDead=native1(lambda a: a not in self.points), IsHexed=native1(lambda a: a in self.hexes), GetXY=native1(lambda a: self.points[a]), GetOvercast=native1(lambda a: self.state.overcast))
        enum_ns: dict[str, Any] = {'Enum': Enum, 'IntEnum': IntEnum, 'auto': auto}
        self.nature = load('engine/systems/hero_ai/types.py', 'SkillNature', enum_ns)
        self.kind = load('engine/systems/hero_ai/types.py', 'SkillType', enum_ns)
        self.allegiance = load('engine/systems/hero_ai/types.py', 'Skilltarget', enum_ns)
        self.range = NS(Spellcast=NS(value=1248.0), Nearby=NS(value=150.0), Area=NS(value=1000.0))
        self.cache = NS(Skill=NS(Data=NS(GetCombo=native1(lambda sid: 0)), GetName=native1(lambda sid: str(sid))), SkillBar=NS(UseSkill=self.use_skill))
        self.routines = NS()
        module('py4gw', Player=self.player, Map=NS(GetMapID=native0(lambda: self.state.map)), Agent=self.agent, Range=self.range, GLOBAL_CACHE=self.cache, Routines=self.routines, ConsoleLog=noop, Console=NS(MessageType=NS(Info=1)), SkillBar=NS(GetSlotBySkillID=native1(lambda sid: 1), GetSkillIDBySlot=native1(lambda slot: 808)))
        sys.modules['py4gw'].__dict__['Party'] = NS()
        module('py4gw.engine.systems.hero_ai.utils', HasIllusionaryWeaponry=native0(lambda: False))
        module('PyImGui', get_frame_count=native0(lambda: self.state.frame))
        module('py4gw.engine.game.Agent', Agent=self.agent)
        module('py4gw.engine.game.Player', Player=self.player)
        module('py4gw.engine.game.Map', Map=NS(GetMapID=native0(lambda: self.state.map)))
        module('py4gw.engine.systems.global_cache', GLOBAL_CACHE=self.cache)
        module('py4gw.engine.systems.hero_ai.enemy_blacklist', EnemyBlacklist=native0(lambda: NS(is_blacklisted=native1(lambda a: a in self.blacklist))))
        module('py4gw.engine.systems.hero_ai.types', SkillNature=self.nature, SkillType=self.kind)
        module('py4gw.engine.game_data.game_data_enums', Range=self.range, Attribute=NS(WaterMagic=NS(value=7)))
        module('py4gw.engine.systems.game_checks.Agents', Agents=NS(GetFilteredEnemyArray=native3(lambda x, y, r: [a for a in self.enemies if abs(self.points[a][0] - x) <= r])))
        module('py4gw.engine.basics.Utils', Utils=NS(Distance=native2(lambda a, b: abs(a[0] - b[0]))))
        arrays = NS(GetEnemyArray=native0(lambda: list(self.enemies)), Filter=NS(ByDistance=native3(lambda ids, p, r: [a for a in ids if abs(self.points[a][0] - p[0]) <= r]), ByCondition=native2(lambda ids, condition: [a for a in ids if condition(a)])))
        module('py4gw.engine.game.AgentArray', AgentArray=arrays)
        ns = {'__name__': 'decision_fixture', 'dataclass': dataclasses.dataclass, 'Callable': Callable, 'Range': self.range, 'SkillNature': self.nature, 'SkillType': self.kind, 'Skilltarget': self.allegiance}
        module('decision_fixture')
        load('engine/systems/hero_ai/custom_skills/skill_types.py', 'CastConditions', ns)
        self.decision = load('engine/systems/hero_ai/custom_skills/skill_types.py', 'SkillDecision', ns)
        self.custom = load('engine/systems/hero_ai/custom_skills/skill_types.py', 'CustomSkill', ns)
        target_ns: dict[str, Any] = {'__name__': 'py4gw.engine.systems.game_checks.Targeting', '__package__': 'py4gw.engine.systems.game_checks', 'Range': self.range, 'Player': self.player, 'cast': cast}
        targeting: Any = type('Targeting', (), {})
        target_ns['Targeting'] = targeting
        for name in ['CountNearbyEnemies', 'PickClusteredTarget', 'PickWaterHexedClusteredTarget']:
            setattr(targeting, name, staticmethod(load('engine/systems/game_checks/Targeting.py', 'Targeting.' + name, target_ns)))
        targeting._resolve_cached_data = staticmethod(native1(lambda data: data))
        targeting.HasWaterMagicHex = staticmethod(native1(lambda a: a in self.hexes))
        self.targeting = targeting

        def counted(*args: Any, **kwargs: Any) -> int:
            self.state.scans += 1
            return targeting.PickWaterHexedClusteredTarget(*args, **kwargs)
        self.routines.Targeting = NS(PickWaterHexedClusteredTarget=counted, CountNearbyEnemies=targeting.CountNearbyEnemies)
        module('py4gw.engine.systems.game_checks.Targeting', Targeting=self.routines.Targeting)
        policy_ns = {'Range': self.range, 'SkillNature': self.nature, 'SkillDecision': self.decision}
        self.prism = load('engine/systems/hero_ai/custom_skills/elementalist.py', '_icy_prism_decision', policy_ns)
        self.swirl: Callable[[float], Any] = lambda distance: self.decision((self.nature.SelfTargeted if self.state.overcast > 0 else self.nature.Buff).value)

    def restore_modules(self) -> None:
        for name in list(sys.modules):
            if name not in self.saved_modules:
                del sys.modules[name]
        sys.modules.update(self.saved_modules)

    def bar(self) -> list[Any]:
        rows: list[Any] = []
        for index in range(8):
            skill = self.custom()
            skill.Nature = self.nature.Buff.value
            skill.SkillType = self.kind.Spell.value
            rows.append(NS(skill_id=index + 1, custom_skill_data=skill))
        rows[6].custom_skill_data.DecisionSelector = self.prism
        rows[7].custom_skill_data.DecisionSelector = self.swirl
        return rows

    def test_cluster_picker_conditions_and_context_cache(self) -> None:
        skill = self.bar()[6].custom_skill_data
        first = skill.GetDecision(1248)
        self.assertEqual(first, self.decision(self.nature.OffensiveA.value, 2))
        self.assertEqual(skill.GetDecision(1248), first)
        self.assertEqual(self.state.scans, 1)
        self.blacklist.add(2)
        self.state.frame += 1
        self.assertEqual(skill.GetDecision(1248).target_agent_id, 4)
        self.assertEqual(skill.GetDecision(1248).nature, self.nature.CustomN.value)
        self.assertEqual(skill.GetDecision(200).target_agent_id, 0)
        self.state.map += 1
        skill.GetDecision(200)
        self.state.player += 1
        skill.GetDecision(200)
        self.assertEqual(self.state.scans, 5)

    def test_actual_water_hex_predicate(self) -> None:
        effects: list[Any] = []
        self.cache.Effects = NS(GetBuffs=native1(lambda a: []), GetEffects=native1(lambda a: effects))
        self.cache.Skill.GetType = native1(lambda sid: (self.kind.Hex.value if sid != 3 else self.kind.Spell.value, ''))
        self.cache.Skill.Attribute = NS(GetAttribute=native1(lambda sid: 7 if sid != 2 else 9))
        fn = load('engine/systems/game_checks/Targeting.py', 'Targeting.HasWaterMagicHex', {'__name__': 'py4gw.engine.systems.game_checks.Targeting', '__package__': 'py4gw.engine.systems.game_checks', 'cast': cast, 'Callable': Callable, '_EffectSkillID': Any, '_SkillMetadataReader': Any})
        self.assertFalse(fn(2))
        effects.extend([NS(skill_id=2), NS(skill_id=3)])
        self.assertFalse(fn(2))
        effects.append(NS(skill_id=1))
        self.assertTrue(fn(2))
        self.assertFalse(fn(0))

    def test_real_eight_slot_sorters_and_target_entrypoints(self) -> None:
        for engine in ['engine/systems/hero_ai/combat.py', 'engine/systems/hero_ai/skill_manager.py']:
            with self.subTest(engine=engine):
                rows = self.bar()
                ns = {'__package__': 'py4gw.engine.systems.hero_ai', 'MAX_SKILLS': 8, 'SkillNature': self.nature, 'SkillType': self.kind, 'GLOBAL_CACHE': self.cache, 'Player': self.player, 'Range': self.range, 'copy': copy, 'cast': cast, '_CustomSkillDataLike': Any}
                owner = NS(SkillData=native1(lambda slot: rows[slot - 1]), _SkillData=native1(lambda slot: rows[slot - 1]), skill_order=[0] * 8, get_combat_distance=native0(lambda: 1248), is_targeting_enabled=True)
                if engine.endswith('/combat.py'):
                    sort = load(engine, 'CombatClass.PrioritizeSkills', ns)
                else:
                    ns['_PrioritizeSkills'] = load(engine, '_PrioritizeSkills', ns)
                    sort = load(engine, 'SkillManager.Autocombat.PrioritizeSkills', ns)
                self.state.overcast = 1
                self.state.frame += 1
                self.state.scans = 0
                sort(owner)
                self.assertEqual(owner.skill_order, [7, 0, 1, 2, 3, 4, 5, 6])
                target_symbol = 'CombatClass.GetAppropiateTarget' if engine.endswith('/combat.py') else 'SkillManager.Autocombat.GetAppropiateTarget'
                get_target = load(engine, target_symbol, ns)
                self.assertEqual(get_target(owner, 7), 2)
                self.assertEqual(self.state.scans, 1, 'target and sort must share the same frame decision')
                if engine.endswith('/combat.py'):
                    owner.is_targeting_enabled = False
                    self.assertEqual(get_target(owner, 7), 99)
                    self.assertEqual(self.state.scans, 1)
                    owner.is_targeting_enabled = True
                self.state.overcast = 0
                self.hexes.clear()
                self.state.frame += 1
                sort(owner)
                self.assertEqual(owner.skill_order, [0, 1, 2, 3, 4, 5, 7, 6])
                self.assertEqual(get_target(owner, 7), 0)
                self.hexes.update({2, 4})

    def test_default_decision_needs_no_runtime(self) -> None:
        skill = self.custom()
        del sys.modules['PyImGui']
        self.assertEqual(skill.GetDecision(1248), self.decision(skill.Nature))

    def test_real_skill_registration(self) -> None:
        ids: dict[str, int] = {}

        def skill_id(name: str) -> int:
            if name not in ids:
                ids[name] = len(ids) + 1
            return ids[name]
        self.cache.Skill.GetID = skill_id
        def soul(distance: float) -> Any:
            return None
        def invoke(distance: float) -> Any:
            return None
        def arc(distance: float) -> Any:
            return None
        def javelin(distance: float) -> Any:
            return None
        def shell(distance: float) -> Any:
            return None
        ns = {'GLOBAL_CACHE': self.cache, 'Range': self.range, 'SkillNature': self.nature, 'SkillType': self.kind, 'Skilltarget': self.allegiance, 'CustomSkill': self.custom, 'SOUL_IGNITION': 9000, '_icy_prism_decision': self.prism, '_swirling_aura_decision': self.swirl, '_soul_ignition_decision': soul, '_invoke_lightning_decision': invoke, '_arc_lightning_decision': arc, '_lightning_javelin_decision': javelin, '_shell_shock_decision': shell}
        register = load('engine/systems/hero_ai/custom_skills/elementalist.py', 'ElementalistSkills.__init__', ns)
        skills: dict[int, Any] = {}
        register(NS(), skills)
        self.assertIs(skills[ids['Icy_Prism']].DecisionSelector, self.prism)
        self.assertIs(skills[ids['Swirling_Aura']].DecisionSelector, self.swirl)
        self.assertIs(skills[9000].DecisionSelector, soul)
        self.assertIs(skills[ids['Invoke_Lightning']].DecisionSelector, invoke)
        self.assertIs(skills[ids['Arc_Lightning']].DecisionSelector, arc)
        self.assertIs(skills[ids['Lightning_Javelin']].DecisionSelector, javelin)
        self.assertIs(skills[ids['Shell_Shock']].DecisionSelector, shell)
        self.assertEqual(sum((s.DecisionSelector is not None for s in skills.values())), 7)


    def build(self, skill: Any) -> Any:
        ns: dict[str, Any] = {'Callable': Callable}
        names = ['_resolve_skill_decision_target', 'CastSkillID', 'CastSkillSlot', 'CastSkillIDAndRestoreTarget']
        cls = type('Build', (), {name: load('engine/bot_building/build_base/build_mgr.py', 'BuildMgr.' + name, ns) for name in names})
        owner: Any = cls()
        owner.GetCustomSkill = native1(lambda sid: skill)
        owner.CanCastSkillID = always
        owner.CanCastSkillSlot = always
        owner._meets_custom_skill_weapon_requirement = native1(lambda sid: True)
        owner._validate_target_for_skill_cast = native2(lambda sid, target: self.state.validates.append(target) or target not in self.blacklist)
        owner._is_whiteboard_skill = native1(lambda sid: False)
        owner._is_spirit_skill = native1(lambda sid: False)
        owner._mark_local_cast_pending = native1(lambda delay: None)
        owner.SetTickSuccess = native0(lambda: None)

        def restore(target: int) -> Any:
            yield from ()
        owner.RestoreEnemyTarget = restore
        return owner

    @staticmethod
    def finish(generator: Any) -> Any:
        try:
            while True:
                next(generator)
        except StopIteration as stop:
            return stop.value

    def test_buildmgr_actual_dispatch_and_explicit_refusal(self) -> None:
        skill = self.bar()[6].custom_skill_data
        owner = self.build(skill)
        for name in ['CastSkillID', 'CastSkillSlot', 'CastSkillIDAndRestoreTarget']:
            with self.subTest(entrypoint=name):
                fn = getattr(owner, name)
                self.assertTrue(self.finish(fn(808, target_agent_id=99)))
                self.assertEqual(self.state.casts[-1][1]['target_agent_id'], 2)
                before = len(self.state.casts)
                self.hexes.clear()
                self.state.frame += 1
                self.assertFalse(self.finish(fn(808, target_agent_id=99)))
                self.assertEqual(len(self.state.casts), before)
                self.hexes.update({2, 4})
                self.state.frame += 1

    def test_buildmgr_fixed_skill_target_and_validation_preserved(self) -> None:
        owner = self.build(self.custom())
        self.assertTrue(self.finish(owner.CastSkillID(1, target_agent_id=99)))
        self.assertEqual(self.state.validates, [99])
        self.blacklist.add(99)
        before = len(self.state.casts)
        self.assertFalse(self.finish(owner.CastSkillSlot(1, target_agent_id=99)))
        self.assertEqual(len(self.state.casts), before)
if __name__ == '__main__':
    unittest.main(verbosity=2)
