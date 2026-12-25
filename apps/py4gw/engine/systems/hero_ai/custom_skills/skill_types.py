from collections.abc import Callable
from dataclasses import dataclass

from py4gw.engine.game_data.game_data_enums import Range

from ..types import SkillNature
from ..types import Skilltarget
from ..types import SkillType


@dataclass(frozen=True)
class EnchantmentOrderPolicy:
    effect_skill_id: int
    profession: str
    require_newest: bool = False
    refresh_when_covered: bool = False
    allow_ooc_when_newest: bool = False


class CastConditions:
    def __init__(self):
        # Conditions
        self.IsAlive = True
        self.HasCondition = False
        self.HasBleeding = False
        self.HasBlindness = False
        self.HasBurning = False
        self.HasCrackedArmor = False
        self.HasCrippled = False
        self.HasDazed = False
        self.HasDeepWound = False
        self.HasDisease = False
        self.HasPoison = False
        self.HasWeakness = False

        # Special Conditions
        self.HasWeaponSpell = False
        self.WeaponSpellList = []
        self.AllowOverlapWeaponSpell = False
        self.HasEnchantment = False
        self.EnchantmentList = []
        self.HasDervishEnchantment = False
        self.HasHex = False
        self.HexList = []
        self.HasChant = False
        self.ChantList = []
        self.IsCasting = False
        self.CastingSkillList = []
        self.IsKnockedDown = False
        self.IsMoving = False
        self.IsAttacking = False
        self.IsHoldingItem = False
        self.RequiresSpiritInEarshot = False
        self.SharedEffects = []
        self.RequireWeapon = ""

        # Targeting Rules
        self.TargetingStrict = True
        self.SelfFirst = False
        self.ModelIDFilter: int = 0  # for AllyNPCByModel: model ID to scan for

        # Resource and Health Constraints
        self.LessLife = 0.0
        self.MoreLife = 0.0
        self.LessEnergy = 0.0
        # Hard cap on caster's own energy. 0.0 disables. When > 0, the skill is only
        # eligible while Agent.GetEnergy(player) (a 0.0-1.0 fraction of max) is at or
        # below this value. Use for energy-return interrupts like Power Drain so the
        # cast is skipped when the caster is already near full.
        self.LessSelfEnergyPercentage = 0.0
        self.Overcast = 0.0
        self.SacrificeHealth = 0.0
        # Fraction of the caster's max HP that this skill sacrifices on cast (e.g. 0.33 for BiP).
        # Used by the post-sacrifice safety floors below to compute hp_after_sacrifice.
        self.SacrificePercent = 0.0
        # Opt-in post-sacrifice safety floors. Both default to 0 (disabled). When set, the caster
        # must remain strictly above BOTH the percent-of-max floor AND the absolute-HP floor after
        # paying the skill's sacrifice, or the cast is refused.
        self.MinHealthAfterSacrificePercent = 0.0
        self.MinHealthAfterSacrificeAbsolute = 0

        # Usage Flags
        self.IsPartyWide = False
        self.PartyWideArea = 0
        self.UniqueProperty = False
        self.IsOutOfCombat = False
        # Spirit skills: when > 0, BuildMgr.SpiritBuffExists treats an existing
        # spirit of this skill as absent once its HP drops below this fraction,
        # allowing a preemptive recast before the spirit dies. 0.0 = disabled
        # (default), matches the pre-change binary alive/dead gate.
        self.AllowRecastAtLife = 0.0

        self.CloseToAggro = False

        # combat field checks
        self.EnemiesInRange = Range.Area.value
        self.EnemyCount = 0

        self.AlliesInRange = 0
        self.AlliesInRangeArea = Range.Area.value

        self.SpiritsInRange = 0
        self.SpiritsInRangeArea = Range.Area.value

        self.MinionsInRange = 0
        self.MinionsInRangeArea = Range.Area.value

    @property
    def EnemiesInRangeArea(self):
        return self.EnemiesInRange

    @EnemiesInRangeArea.setter
    def EnemiesInRangeArea(self, value):
        self.EnemiesInRange = value

@dataclass(frozen=True)
class SkillDecision:
    """One skill-owned priority and optional target for a decision frame."""

    nature: int
    target_agent_id: int | None = None


class CustomSkill:
    def __init__(self):
        self.SkillID = 0
        self.SkillType = SkillType.Skill.value
        self.TargetAllegiance = Skilltarget.Enemy.value
        self.Nature = SkillNature.Offensive.value
        self.DecisionSelector: Callable[[float], SkillDecision] | None = None
        self._decision_key: tuple[int, int, int, float] | None = None
        self._decision: SkillDecision | None = None
        self.Conditions = CastConditions()
        self.EnchantmentOrder: EnchantmentOrderPolicy | None = None
        # When True, this skill participates in the cross-hero whiteboard:
        # before casting, other heroes in the same IsolationGroupID who see an
        # unexpired (SkillID, TargetAgentID) claim will skip this slot.
        self.CoordinatesViaWhiteboard: bool = False
        # Skill-wide lock. Unlike CoordinatesViaWhiteboard, this blocks on
        # SkillID only (target_id=0), so only one account in the same
        # IsolationGroupID can cast this skill during the lease.
        self.SkillLock: bool = False
        # Extra milliseconds added to the skill lock lease after the normal
        # activation + aftercast window. Use this to stagger repeated team
        # casts of skills such as Technobabble.
        self.SkillLockAftercastMs: int = 0
        # When True, the caster calls the resolved enemy target and posts a
        # CALL_TARGET whiteboard lock before casting, so party members converge
        # on the same spike target.
        self.SpikeLock: bool = False

    def GetDecision(self, combat_distance: float) -> SkillDecision:
        """Evaluate an opted-in policy once per client frame and context.

        None targets retain the engine's normal targeting; zero explicitly
        refuses a target. Fixed-priority skills do not touch the runtime cache.
        """
        selector = self.DecisionSelector
        if selector is None:
            return SkillDecision(self.Nature)

        import PyImGui

        from py4gw.engine.game.Map import Map
        from py4gw.engine.game.Player import Player

        key = (PyImGui.get_frame_count(), Map.GetMapID(),
               Player.GetAgentID(), float(combat_distance))
        if self._decision_key != key or self._decision is None:
            decision = selector(combat_distance)
            self._decision = decision
            self._decision_key = key
        return self._decision
