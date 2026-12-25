"""The Norn Fighting Tournament that wins the hero Xandra: the build for it and the fights."""

from __future__ import annotations

from collections.abc import Callable

import PySkillbar

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.Utils import Utils
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as RoutinesBT
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.native.context.Context import GWContext
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Player import Player
from py4gw.engine.game.Skill import Skill
from py4gw.engine.game_data.game_data_enums import Attribute
from py4gw.engine.game_data.game_data_enums import Profession
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import MODULE_NAME

RITUALIST_ELITE_TOME_MODEL_ID = int(ModelID.Ritualist_Elite_Tome.value)
GOLD_ZAISHEN_COIN_MODEL_ID = int(ModelID.Gold_Zaishen_Coin.value)
Painful_Bond_ID = Skill.GetID("Painful_Bond")
Tournament_Path = [
    Vec2f(18597.83, -10787.19),
    Vec2f(18715.88, -10922.83),
    Vec2f(18790.54, -11002.89),
]
NORN_TOURNAMENT_SKILLS = (
    "Bloodsong",
    "Shadowsong",
    "Pain",
    "Painful_Bond",
    "Destruction",
    "Disenchantment",
)
# Optional elite used for the Norn Tournament setup.
# The account must already have the elite unlocked; the character learns it
# from an Elite Ritualist Tome through RoutinesBT.Player.LearnSkillFromTome.
NORN_TOURNAMENT_OPTIONAL_ELITE_SKILL = "Signet_of_Spirits"
NORN_TOURNAMENT_SPIRIT_CASTS = (
    ("Bloodsong", 3_500),
    ("Shadowsong", 3_500),
    ("Pain", 3_500),
    ("Destruction", 3_500),
    ("Disenchantment", 5_500),
)


def _skill_state_condition(
    skill_name: str,
    *,
    learned: bool,
    name: str,
) -> BehaviorTree:
    """Check either the character-learned or account-unlocked skill state."""
    skill_id = int(GLOBAL_CACHE.Skill.GetID(skill_name) or 0)

    def _check() -> BehaviorTree.NodeState:
        if skill_id <= 0:
            return BehaviorTree.NodeState.FAILURE

        available = bool(
            GLOBAL_CACHE.SkillBar.IsSkillLearnt(skill_id)
            if learned
            else GLOBAL_CACHE.SkillBar.IsSkillUnlocked(skill_id)
        )
        return (
            BehaviorTree.NodeState.SUCCESS
            if available
            else BehaviorTree.NodeState.FAILURE
        )

    return BehaviorTree(
        BehaviorTree.ConditionNode(
            name=name,
            condition_fn=_check,
        )
    )


def _storage_has_model(
    model_id: int,
    quantity: int,
    name: str,
) -> BehaviorTree:
    """Succeed when storage contains at least the requested model quantity."""

    def _check() -> BehaviorTree.NodeState:
        stored_quantity = int(
            GLOBAL_CACHE.Inventory.GetModelCountInStorage(model_id) or 0
        )
        return (
            BehaviorTree.NodeState.SUCCESS
            if stored_quantity >= int(quantity)
            else BehaviorTree.NodeState.FAILURE
        )

    return BehaviorTree(
        BehaviorTree.ConditionNode(
            name=name,
            condition_fn=_check,
        )
    )


def _cast_norn_tournament_skill(
    skill_name: str,
    *,
    aftercast_delay_ms: int,
    log: bool,
) -> BehaviorTree:
    """Retry a tournament skill until its energy and recharge checks pass."""

    skill_id = int(GLOBAL_CACHE.Skill.GetID(skill_name) or 0)
    if skill_id <= 0:
        return BT.Failer(name=f"Resolve Tournament Skill Failed - {skill_name}")

    return BehaviorTree(
        BehaviorTree.RepeaterUntilSuccessNode(
            name=f"Cast Tournament Skill When Ready - {skill_name}",
            child=BT.Node(
                BT.CastSkillID(
                    skill_id=skill_id,
                    aftercast_delay_ms=aftercast_delay_ms,
                    log=log,
                )
            ),
            timeout_ms=90_000,
        )
    )


def _wait_for_xandra(
    timeout_ms: int = 20_000,
) -> BehaviorTree:
    """Wait until Xandra exists in the complete agent array."""

    def _is_xandra_present() -> BehaviorTree.NodeState:
        xandra_agent_id = int(Agent.GetAgentIDByName("Xandra") or 0)
        return (
            BehaviorTree.NodeState.SUCCESS
            if xandra_agent_id > 0
            else BehaviorTree.NodeState.FAILURE
        )

    probe = BT.Selector(
        name="Probe Xandra Presence",
        children=[
            BehaviorTree(
                BehaviorTree.ConditionNode(
                    name="Find Xandra In Agent Array",
                    condition_fn=_is_xandra_present,
                )
            ),
            BT.Sequence(
                name="Delay Before Next Xandra Probe",
                children=[
                    BT.Wait(250),
                    BT.Failer(name="Xandra Probe Failed"),
                ],
            ),
        ],
    )

    return BehaviorTree(
        BehaviorTree.RepeaterUntilSuccessNode(
            name="Wait For Xandra To Spawn",
            child=BT.Node(probe),
            timeout_ms=max(0, int(timeout_ms)),
        )
    )


def _ritualist_secondary_unlocked(log: bool = True) -> BehaviorTree:
    def _check() -> BehaviorTree.NodeState:
        player_id = int(Player.GetAgentID() or 0)
        primary_id, secondary_id = Agent.GetProfessionIDs(player_id)

        if int(primary_id) == int(Profession.Ritualist.value):
            return BehaviorTree.NodeState.SUCCESS

        world_context = GWContext.World.GetContext()
        profession_states = (
            list(world_context.party_profession_states or [])
            if world_context is not None
            else []
        )

        for profession_state in profession_states:
            if int(profession_state.agent_id or 0) != player_id:
                continue

            unlocked = bool(
                int(secondary_id) == int(Profession.Ritualist.value)
                or profession_state.IsProfessionUnlocked(
                    int(Profession.Ritualist.value)
                )
            )
            if log:
                ConsoleLog(
                    MODULE_NAME,
                    (
                        "Ritualist secondary is unlocked."
                        if unlocked
                        else "Ritualist secondary must be unlocked at GToB."
                    ),
                    log=True,
                )
            return (
                BehaviorTree.NodeState.SUCCESS
                if unlocked
                else BehaviorTree.NodeState.FAILURE
            )

        ConsoleLog(
            MODULE_NAME,
            "Unable to resolve the local profession unlock state.",
            log=True,
        )
        return BehaviorTree.NodeState.FAILURE

    return BehaviorTree(
        BehaviorTree.ConditionNode(
            name="Check Ritualist Secondary Unlock",
            condition_fn=_check,
        )
    )


def _ensure_skill_learned(skill_name: str, log: bool) -> BehaviorTree:
    skill_id = int(GLOBAL_CACHE.Skill.GetID(skill_name) or 0)

    if skill_id <= 0:
        return BT.Failer(name=f"Resolve Skill ID Failed - {skill_name}")

    def _already_learned() -> BehaviorTree.NodeState:
        return (
            BehaviorTree.NodeState.SUCCESS
            if GLOBAL_CACHE.SkillBar.IsSkillLearnt(skill_id)
            else BehaviorTree.NodeState.FAILURE
        )

    return BT.Selector(
        name=f"Ensure Skill Learned - {skill_name}",
        children=[
            BehaviorTree(
                BehaviorTree.ConditionNode(
                    name=f"Check Skill Learned - {skill_name}",
                    condition_fn=_already_learned,
                )
            ),
            RoutinesBT.Player.BuySkill(
                skill_id=skill_id,
                log=log,
            ),
        ],
    )


def _learn_signet_of_spirits_from_elite_tome(
    log: bool = True,
) -> BehaviorTree:
    """Learn Signet of Spirits with the validated native SkillTome routine."""

    skill_id = int(
        GLOBAL_CACHE.Skill.GetID(NORN_TOURNAMENT_OPTIONAL_ELITE_SKILL) or 0
    )
    if skill_id <= 0:
        return BT.Failer(name="Resolve Signet Of Spirits Failed")

    # LearnSkillFromTome performs the complete native GW flow:
    # UseItem -> select the SkillTome row with real PyMouse input ->
    # click Learn -> verify IsSkillLearnt. No SendDialog is used.
    return RoutinesBT.Player.LearnSkillFromTome(
        skill_id=skill_id,
        log=log,
    )


def _run_norn_tournament_round(
    aggressive: Callable[[], BehaviorTree],
    pacifist: Callable[[], BehaviorTree],
    log: bool = False,
) -> BehaviorTree:
    """Run one tournament round with explicit Ritualist skill control."""

    optional_signet_cast = BT.Selector(
        name="Cast Signet Of Spirits If Learned",
        children=[
            BT.Sequence(
                name="Signet Of Spirits Is Available",
                children=[
                    _skill_state_condition(
                        NORN_TOURNAMENT_OPTIONAL_ELITE_SKILL,
                        learned=True,
                        name="Check Signet Of Spirits Before Cast",
                    ),
                    _cast_norn_tournament_skill(
                        NORN_TOURNAMENT_OPTIONAL_ELITE_SKILL,
                        aftercast_delay_ms=1_500,
                        log=log,
                    ),
                ],
            ),
            BT.Succeeder(name="Continue Round Without Signet Of Spirits"),
        ],
    )

    return BT.Sequence(
        name="Manual Norn Tournament Round",
        children=[
            BT.Move(
                Tournament_Path[0],
                pause_on_combat=True,
                log=log,
                tolerance=50
            ),
            optional_signet_cast,
            *[
                _cast_norn_tournament_skill(
                    skill_name,
                    aftercast_delay_ms=aftercast_delay_ms,
                    log=log,
                )
                for skill_name, aftercast_delay_ms
                in NORN_TOURNAMENT_SPIRIT_CASTS
            ],
            BT.Move(Vec2f(18816.43, -11083.93)),
            BT.Wait(2000),
            BT.Move(
                Tournament_Path[0],
                pause_on_combat=True,
                log=log,
                tolerance=50
            ),
            BT.Wait(2000),
            BT.CastSkillID(skill_id = Painful_Bond_ID),
            aggressive(),
            BT.VanquishNode(
                Tournament_Path,
                pause_on_combat=True,
                log=True,
                            clear_area_radius=Range.Earshot.value,
            ),
            pacifist()
        ],
    )


def _activate_ritualist_secondary(log: bool = True) -> BehaviorTree:
    """Activate Ritualist as secondary profession when already unlocked."""

    ritualist_id = int(Profession.Ritualist.value)

    def _change_secondary() -> BehaviorTree.NodeState:
        player_id = int(Player.GetAgentID() or 0)
        if player_id <= 0:
            return BehaviorTree.NodeState.FAILURE

        primary_id, secondary_id = Agent.GetProfessionIDs(player_id)
        primary_id = int(primary_id or 0)
        secondary_id = int(secondary_id or 0)

        # Ritualist primary: nothing to change.
        if primary_id == ritualist_id:
            return BehaviorTree.NodeState.SUCCESS

        # Ritualist already active as secondary.
        if secondary_id == ritualist_id:
            return BehaviorTree.NodeState.SUCCESS

        changed = bool(
            PySkillbar.change_second_profession(
                ritualist_id,
                0,  # 0 = player
            )
        )

        if log:
            ConsoleLog(
                MODULE_NAME,
                (
                    "Requested Ritualist as secondary profession."
                    if changed
                    else "Failed to request Ritualist as secondary profession."
                ),
                log=True,
            )

        return (
            BehaviorTree.NodeState.SUCCESS
            if changed
            else BehaviorTree.NodeState.FAILURE
        )

    def _verify_active() -> BehaviorTree.NodeState:
        player_id = int(Player.GetAgentID() or 0)
        if player_id <= 0:
            return BehaviorTree.NodeState.FAILURE

        primary_id, secondary_id = Agent.GetProfessionIDs(player_id)

        active = bool(
            int(primary_id or 0) == ritualist_id
            or int(secondary_id or 0) == ritualist_id
        )

        if log:
            ConsoleLog(
                MODULE_NAME,
                (
                    "Ritualist profession is active."
                    if active
                    else "Ritualist profession activation verification failed."
                ),
                log=True,
            )

        return (
            BehaviorTree.NodeState.SUCCESS
            if active
            else BehaviorTree.NodeState.FAILURE
        )

    return BT.Sequence(
        name="Activate Ritualist Secondary",
        children=[
            BehaviorTree(
                BehaviorTree.ActionNode(
                    name="Change Secondary Profession To Ritualist",
                    action_fn=_change_secondary,
                    aftercast_ms=500,
                )
            ),
            BehaviorTree(
                BehaviorTree.ConditionNode(
                    name="Verify Ritualist Secondary Is Active",
                    condition_fn=_verify_active,
                )
            ),
        ],
    )


def _ensure_ritualist_secondary(
    *,
    skill_budget_gold: int = 5_000,
    log: bool = True,
) -> BehaviorTree:
    unlock_if_needed = BT.Selector(
        name="Unlock Ritualist Secondary If Needed",
        children=[
            _ritualist_secondary_unlocked(log=log),
            BT.Sequence(
                name="Unlock Ritualist Secondary At GToB",
                children=[
                    BT.Travel(target_map_id=248, log=log),
                    BT.EqualizeGold(
                        target_gold=max(0, int(skill_budget_gold)) + 500,
                        deposit_all=False,
                        log=log,
                    ),
                    BT.MoveAndDialog(Vec2f(-3071.00, -7258.00),0x884),
                    BT.Wait(2_000),
                    _ritualist_secondary_unlocked(log=log),
                    BT.LogMessage(
                        message="Ritualist secondary was unlocked at GToB.",
                        module_name=MODULE_NAME,
                    ),
                ],
            ),
        ],
    )

    return BT.Sequence(
        name="Ensure Ritualist Secondary Is Unlocked And Active",
        children=[
            unlock_if_needed,
            _activate_ritualist_secondary(log=log),
        ],
    )


def _ensure_signet_of_spirits(log: bool = True) -> BehaviorTree:
    """Learn Signet of Spirits when unlocked and a tome can be obtained."""

    skill_name = NORN_TOURNAMENT_OPTIONAL_ELITE_SKILL

    acquire_tome = BT.Selector(
        name="Acquire Elite Ritualist Tome If Available",
        children=[
            BT.HasItemQuantity(RITUALIST_ELITE_TOME_MODEL_ID, 1),
            BT.Sequence(
                name="Withdraw Stored Elite Ritualist Tome",
                children=[
                    _storage_has_model(
                        RITUALIST_ELITE_TOME_MODEL_ID,
                        1,
                        "Check Stored Elite Ritualist Tome",
                    ),
                    BT.RestockItems(
                        model_id=RITUALIST_ELITE_TOME_MODEL_ID,
                        desired_quantity=1,
                        allow_missing=False,
                    ),
                    BT.HasItemQuantity(RITUALIST_ELITE_TOME_MODEL_ID, 1),
                ],
            ),
            BT.Sequence(
                name="Buy Elite Ritualist Tome With Zaishen Coin",
                children=[
                    BT.Selector(
                        name="Check Gold Zaishen Coin Availability",
                        children=[
                            BT.HasItemQuantity(GOLD_ZAISHEN_COIN_MODEL_ID, 1),
                            _storage_has_model(
                                GOLD_ZAISHEN_COIN_MODEL_ID,
                                1,
                                "Check Stored Gold Zaishen Coin",
                            ),
                        ],
                    ),
                    BT.Travel(target_map_id=248, log=log),
                    BT.RestockItems(
                        model_id=GOLD_ZAISHEN_COIN_MODEL_ID,
                        desired_quantity=1,
                        allow_missing=False,
                    ),
                    BT.EqualizeGold(
                        target_gold=100,
                        deposit_all=False,
                        log=log,
                    ),
                    BT.TargetAgentByName(
                        agent_name="Jessie Llam",
                        log=log,
                    ),
                    BT.InteractTarget(log=log),
                    BT.Wait(1_000),
                    BT.CraftItem(
                        output_model_id=RITUALIST_ELITE_TOME_MODEL_ID,
                        trade_model_ids=[GOLD_ZAISHEN_COIN_MODEL_ID],
                        quantity_list=[1],
                        cost=100,
                        aftercast_ms=500,
                    ),
                    BT.Wait(1_000),
                    BT.HasItemQuantity(RITUALIST_ELITE_TOME_MODEL_ID, 1),
                ],
            ),
        ],
    )

    return BT.Selector(
        name="Ensure Optional Signet Of Spirits",
        children=[
            _skill_state_condition(
                skill_name,
                learned=True,
                name="Check Signet Of Spirits Learned",
            ),
            BT.Sequence(
                name="Learn Signet Of Spirits If Resources Are Available",
                children=[
                    _skill_state_condition(
                        skill_name,
                        learned=False,
                        name="Check Signet Of Spirits Account Unlock",
                    ),
                    acquire_tome,
                    _learn_signet_of_spirits_from_elite_tome(log=log),
                    _skill_state_condition(
                        skill_name,
                        learned=True,
                        name="Verify Signet Of Spirits Learned",
                    ),
                    BT.LogMessage(
                        message=(
                            "Signet of Spirits was learned from an "
                            "Elite Ritualist Tome."
                        ),
                        module_name=MODULE_NAME,
                    ),
                ],
            ),
            BT.Sequence(
                name="Skip Optional Signet Of Spirits",
                children=[
                    BT.LogMessage(
                        message=(
                            "Signet of Spirits is unavailable or no usable Elite "
                            "Ritualist Tome / Gold Zaishen Coin could be obtained; "
                            "the tournament setup continues without it."
                        ),
                        module_name=MODULE_NAME,
                    ),
                    BT.Succeeder(name="Continue Without Signet Of Spirits"),
                ],
            ),
        ],
    )


def _equip_norn_tournament_build(log: bool = True) -> BehaviorTree:
    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        player_id = int(Player.GetAgentID() or 0)
        primary_id, current_secondary_id = Agent.GetProfessionIDs(player_id)
        primary_id = int(primary_id or 0)
        skill_names: list[str] = list(NORN_TOURNAMENT_SKILLS)

        optional_elite_id = int(
            GLOBAL_CACHE.Skill.GetID(NORN_TOURNAMENT_OPTIONAL_ELITE_SKILL)
            or 0
        )
        if (
            optional_elite_id > 0
            and GLOBAL_CACHE.SkillBar.IsSkillLearnt(optional_elite_id)
        ):
            # Keep Signet of Spirits in slot 1 when available. Existing
            # explicit casts use skill IDs, so the current round logic remains
            # valid even though the other skills shift one slot to the right.
            skill_names.insert(0, NORN_TOURNAMENT_OPTIONAL_ELITE_SKILL)

        skill_ids = [
            int(GLOBAL_CACHE.Skill.GetID(skill_name) or 0)
            for skill_name in skill_names
        ]

        if (
            primary_id <= 0
            or len(skill_ids) > 8
            or any(skill_id <= 0 for skill_id in skill_ids)
        ):
            return BT.Failer(name="Resolve Norn Tournament Build Failed")

        secondary_id = (
            int(current_secondary_id or 0)
            if primary_id == int(Profession.Ritualist.value)
            else int(Profession.Ritualist.value)
        )
        template = Utils.GenerateSkillbarTemplateFrom(
            prof_primary=primary_id,
            prof_secondary=secondary_id,
            attributes={
                int(Attribute.Communing.value): 12,
                int(Attribute.ChannelingMagic.value): 12,
            },
            skills=[*skill_ids, *([0] * (8 - len(skill_ids)))],
        )

        if not template:
            return BT.Failer(name="Generate Norn Tournament Build Failed")

        def _verify() -> BehaviorTree.NodeState:
            _, loaded_secondary_id = Agent.GetProfessionIDs(player_id)
            attributes = Agent.GetAttributesDict(player_id)
            loaded_skills = [
                int(GLOBAL_CACHE.SkillBar.GetSkillIDBySlot(slot) or 0)
                for slot in range(1, len(skill_ids) + 1)
            ]
            communing_value = int(
                attributes.get(int(Attribute.Communing.value), 0) or 0
            )
            channeling_value = int(
                attributes.get(int(Attribute.ChannelingMagic.value), 0) or 0
            )

            # Attribute values requested by the template are automatically
            # reduced by Guild Wars when the character does not yet have
            # enough attribute points (for example, before level 20).
            # The build is therefore considered correctly loaded when the
            # Ritualist secondary and the expected skills are present.
            valid = bool(
                int(loaded_secondary_id) == secondary_id
                and loaded_skills == skill_ids
            )

            if not valid:
                ConsoleLog(
                    MODULE_NAME,
                    (
                        "Norn Tournament build verification failed: "
                        f"secondary={loaded_secondary_id}/{secondary_id}, "
                        f"Communing={communing_value}, "
                        f"Channeling={channeling_value}, "
                        f"skills={loaded_skills}/{skill_ids}."
                    ),
                    log=True,
                )
            elif log:
                ConsoleLog(
                    MODULE_NAME,
                    (
                        "Norn Tournament build loaded successfully: "
                        f"secondary={loaded_secondary_id}, "
                        f"Communing={communing_value}, "
                        f"Channeling={channeling_value}, "
                        f"skills={loaded_skills}."
                    ),
                    log=True,
                )
            return (
                BehaviorTree.NodeState.SUCCESS
                if valid
                else BehaviorTree.NodeState.FAILURE
            )

        return BT.Sequence(
            name="Equip Norn Tournament Build",
            children=[
                BT.LoadSkillbar(template=template, log=log),
                BT.Wait(1_000),
                BehaviorTree(
                    BehaviorTree.ConditionNode(
                        name="Verify Norn Tournament Build",
                        condition_fn=_verify,
                    )
                ),
            ],
        )

    return BT.Subtree(
        name="Generate And Equip Norn Tournament Build",
        subtree_fn=_build,
    )


def unlock_norn_tournament_skills(
    *,
    skill_budget_gold: int = 5_000,
    log: bool = True,
) -> BehaviorTree:
    return BT.Sequence(
        name="Prepare Norn Tournament Build",
        children=[
            _ensure_ritualist_secondary(
                skill_budget_gold=skill_budget_gold,
                log=log,
            ),
            _ensure_signet_of_spirits(log=log),
            BT.Travel(target_map_name="Kaineng Center", log=log),
            BT.EqualizeGold(
                target_gold=max(0, int(skill_budget_gold)),
                deposit_all=False,
                log=log,
            ),
            BT.Move(
                Vec2f(420.00, 1388.00),
                ignore_destination_obstacles=True,
                log=log,
            ),
            BT.TargetAgentByName(agent_name="Michiko", log=log),
            BT.InteractTarget(log=log),
            BT.Wait(1_000),
            *[
                _ensure_skill_learned(skill_name, log)
                for skill_name in NORN_TOURNAMENT_SKILLS
            ],
            BT.Wait(1_000),
            _equip_norn_tournament_build(log=log),
        ],
    )


def fight_norn_tournament(
    aggressive: Callable[[], BehaviorTree],
    pacifist: Callable[[], BehaviorTree],
    return_outpost_name: str = "Gunnar's Hold",
    log: bool = True,
) -> BehaviorTree:
    tournament_attempt = BT.Sequence(
        name="Norn Tournament Attempt",
        children=[
            BT.Travel(target_map_name=return_outpost_name, log=log),
            pacifist(),
            BT.MoveAndDialog(Vec2f(17944.00, -11846.00), 0x84),
            BT.Wait(12_000),
            _run_norn_tournament_round(aggressive, pacifist, log=log),
            BT.Selector(
                name="Check Second Round For Xandra",
                children=[
                    BT.Sequence(
                        name="Xandra Found",
                        children=[
                            _wait_for_xandra(timeout_ms=20_000),
                            BT.LogMessage(
                                message=(
                                    "Xandra was detected for the second round; "
                                    "finishing the tournament attempt."
                                ),
                                module_name=MODULE_NAME,
                            ),
                            BT.Wait(7000),
                            _run_norn_tournament_round(aggressive, pacifist, log=log),
                            BT.Travel(
                                target_map_name=return_outpost_name,
                                log=log,
                            ),
                            BT.LogMessage(
                                message=(
                                    "Xandra fight completed; the Norn Tournament "
                                    "retry loop is stopping."
                                ),
                                module_name=MODULE_NAME,
                            ),
                        ],
                    ),
                    BT.Sequence(
                        name="Xandra Absent",
                        children=[
                            BT.LogMessage(
                                message=(
                                    "Xandra was not detected; returning to "
                                    "Gunnar's Hold before retrying."
                                ),
                                module_name=MODULE_NAME,
                            ),
                            BT.Travel(
                                target_map_name=return_outpost_name,
                                log=log,
                            ),
                            BT.Failer(name="Retry Tournament Without Xandra"),
                        ],
                    ),
                ],
            ),
        ],
    )

    return BehaviorTree(
        BehaviorTree.RepeaterUntilSuccessNode(
            name="Repeat Norn Tournament Until Xandra",
            child=BT.Node(tournament_attempt),
            timeout_ms=0,
        )
    )
