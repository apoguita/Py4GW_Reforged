"""Steps of the Eye of the North storyline."""

from __future__ import annotations

from collections.abc import Callable
from collections.abc import Mapping
from collections.abc import Sequence

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as RoutinesBT
from py4gw.engine.game.frame_tree.frame import Frame
from py4gw.engine.game.Map import Map
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.game_data_enums import Range
from py4gw.engine.game_data.hero_enums import HeroType
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

KAINENG_CENTER_MAP_ID = 194
MODULE_NAME = "EotN Storyline BT"
path_to_eotn = [
    (766,-20764),
    (-4234,-15585),
    (-6020,-13621),
    (-4145,-10496),
    (3266,-14782),
    (6838,-15585),
    (6302,-9960),
    (1391,-3442),
    (3802,-495),
    (1128,882),
]
STORY_HEROES: dict[HeroType, str] = {
    HeroType.Vekk: "OgljgwMpZO0iwB5Qp5N0h14dMA",
    HeroType.Ogden: "OwUTMwmCZaj4upB8ioLKDoHghAA",
    HeroType.Gwen: "OQhkAsC8gFKCNM95gpLDDRGcxA",
    HeroType.MOX: "OgejkqrMLOfb2Luj7Ku72jbzLA",
}


def prepare_hero_party(builds: Mapping[HeroType, str], henchmen: Sequence[int] = ()) -> BehaviorTree:
    """A party of the heroes in ``builds``, each with that skill template, filled up with ``henchmen``."""
    return BT.Sequence(
        name="Prepare Standard EotN Party",
        children=[
            BT.CreateParty(
                hero_ids=[hero.value for hero in builds],
                henchman_ids=list(henchmen),
                multibox_invite=False,
                log=True,
            ),
            *[
                BT.LoadHeroSkillbar(index, template, log=True)
                for index, template in enumerate(builds.values(), start=1)
            ],
        ],
    )


def prepare_standard_party() -> BehaviorTree:
    return prepare_hero_party(STORY_HEROES, henchmen=(1, 3, 6, 9))


def prepare_justice_party() -> BehaviorTree:
    """The heroes everyone has by then, with the henchmen for "All For One And One For Justice"."""
    return prepare_hero_party(STORY_HEROES, henchmen=(4, 6, 12))


def use_bear_skill_4() -> BehaviorTree:
    return BT.Selector(
        name="Use Bear Skill 4 If Ready",
        children=[
            RoutinesBT.Skills.CastSkillSlot(
                slot=4,
                aftercast_delay=250,
                log=True,
            ),
            BT.Succeeder(name="Skip Bear Skill 4 If Unavailable"),
        ],
    )


def select_and_equip_reward_skill(slot: int = 8) -> BehaviorTree:
    def _select() -> BehaviorTree.NodeState:
        reward_window = Frame.from_hash(792099697)

        if not reward_window.is_usable:
            ConsoleLog(
                MODULE_NAME,
                "Skill reward window was not found; continuing.",
                log=True,
            )
            return BehaviorTree.NodeState.SUCCESS

        skill_frame = reward_window.find_child(8 + int(slot))

        if skill_frame is None or not skill_frame.is_usable:
            ConsoleLog(
                MODULE_NAME,
                f"Skill reward slot {slot} was not found; continuing.",
                log=True,
            )
            return BehaviorTree.NodeState.SUCCESS


        skill_frame.mouse_action(5)

        return BehaviorTree.NodeState.SUCCESS

    def _equip() -> BehaviorTree.NodeState:
        equip_button = Frame.from_hash(1725534410)

        if not equip_button.is_usable:
            ConsoleLog(
                MODULE_NAME,
                "Reward skill equip button was not found; continuing.",
                log=True,
            )
            return BehaviorTree.NodeState.SUCCESS

        equip_button.click()
        return BehaviorTree.NodeState.SUCCESS

    return BT.Sequence(
        name=f"Select And Equip Reward Skill Slot {slot}",
        children=[
            BehaviorTree(
                BehaviorTree.ActionNode(
                    name=f"Select Reward Skill Slot {slot}",
                    action_fn=_select,
                    aftercast_ms=300,
                )
            ),
            BehaviorTree(
                BehaviorTree.ActionNode(
                    name="Equip Selected Reward Skill",
                    action_fn=_equip,
                    aftercast_ms=300,
                )
            ),
        ],
    )


def pixel_stack() -> BehaviorTree:
    """Request distant multibox party members to stack on the leader."""

    def _build(_node: BehaviorTree.Node) -> BehaviorTree:
        sender_email = Player.GetAccountEmail()
        current_map = Map.GetMapID()
        party_id = int(GLOBAL_CACHE.Party.GetPartyID() or 0)
        x, y = Player.GetXY()
        recipients: list[str] = []

        for account in GLOBAL_CACHE.ShMem.GetAllAccountData():
            if not account or account.AccountEmail == sender_email:
                continue
            if int(account.AgentData.Map.MapID or 0) != current_map:
                continue
            if int(account.AgentPartyData.PartyID or 0) != party_id:
                continue

            dx = float(x) - float(account.AgentData.Pos.x)
            dy = float(y) - float(account.AgentData.Pos.y)
            if dx * dx + dy * dy <= float(Range.Earshot.value) ** 2:
                continue

            recipients.append(str(account.AccountEmail))

        return RoutinesBT.Shared.SendCommand(
            command=SharedCommandType.PixelStack,
            params=(float(x), float(y), 0.0, 0.0),
            recipients=recipients,
            include_self=False,
            refs_blackboard_key="eotn_pixel_stack_refs",
            log=True,
        )

    return BT.Subtree(
        name="Pixel Stack Multibox Accounts",
        subtree_fn=_build,
    )


def ObtainStoryBook() -> BehaviorTree:
    return BT.Sequence(
        name="Obtain Story Book",
        map_id_or_name="Eye of the North outpost",
        children=[
            BT.MoveAndDialog(Vec2f(-1998.0, 2797.0), 0x1006912),
            BT.SendDialog(0x80)
        ],
    )


def is_kaineng_center_unlocked(log: bool = True) -> BehaviorTree:
    """Succeed only when Kaineng Center is unlocked for this character."""

    def _check() -> BehaviorTree.NodeState:
        unlocked = bool(Map.IsMapUnlocked(KAINENG_CENTER_MAP_ID))

        if log:
            ConsoleLog(
                MODULE_NAME,
                (
                    "Kaineng Center is unlocked; preparing the Xandra tournament."
                    if unlocked
                    else "Kaineng Center is not unlocked; skipping the Xandra tournament setup."
                ),
                log=True,
            )

        return (
            BehaviorTree.NodeState.SUCCESS
            if unlocked
            else BehaviorTree.NodeState.FAILURE
        )

    return BehaviorTree(
        BehaviorTree.ConditionNode(
            name="Check Kaineng Center Unlock",
            condition_fn=_check,
        )
    )


def CompleteOptionalXandraTournament(
    return_outpost_name: str = "Gunnar's Hold",
    log: bool = True,
) -> BehaviorTree:
    """Run every Xandra-tournament preparation step only with Kaineng unlocked."""

    return BT.Selector(
        name="Optional Xandra Tournament",
        children=[
            BT.Sequence(
                name="Run Xandra Tournament With Kaineng",
                children=[
                    is_kaineng_center_unlocked(log=log),
                    
                ],
            ),
            BT.Sequence(
                name="Skip Xandra Tournament Without Kaineng",
                children=[
                    BT.LogMessage(
                        message=(
                            "Kaineng Center is unavailable for this character. "
                            "Ritualist profession setup, skill purchases and the "
                            "Norn Tournament are skipped."
                        ),
                        module_name=MODULE_NAME,
                    ),
                    BT.Travel(
                        target_map_name=return_outpost_name,
                        log=log,
                    ),
                    BT.Succeeder(name="Continue Norn Story Without Xandra"),
                ],
            ),
        ],
    )


def hero_is_unlocked(hero: HeroType, name: str, log: bool = True) -> BehaviorTree:
    """Try to add the hero to the party, which only works for a hero the account has."""
    hero_id = int(hero.value)

    def _request_add() -> BehaviorTree.NodeState:
        GLOBAL_CACHE.Party.Heroes.AddHero(hero_id)
        return BehaviorTree.NodeState.SUCCESS

    def _check_added() -> BehaviorTree.NodeState:
        heroes = GLOBAL_CACHE.Party.GetHeroes() or []
        player_login = int(Player.GetLoginNumber() or 0)
        unlocked = any(
            int(getattr(party_hero, "hero_id", 0) or 0) == hero_id
            and int(getattr(party_hero, "owner_player_id", 0) or 0) == player_login
            for party_hero in heroes
        )

        if log:
            ConsoleLog(
                MODULE_NAME,
                f"{name} is already unlocked." if unlocked else f"{name} is not unlocked.",
                log=True,
            )

        return (
            BehaviorTree.NodeState.SUCCESS
            if unlocked
            else BehaviorTree.NodeState.FAILURE
        )

    def _remove_test_hero() -> BehaviorTree.NodeState:
        GLOBAL_CACHE.Party.Heroes.KickHero(hero_id)
        return BehaviorTree.NodeState.SUCCESS

    return BT.Sequence(
        name=f"Check {name} Unlock",
        children=[
            BT.LeaveParty(),
            BehaviorTree(
                BehaviorTree.ActionNode(
                    name=f"Attempt To Add {name}",
                    action_fn=_request_add,
                    aftercast_ms=750,
                )
            ),
            BT.Wait(1_000),
            BehaviorTree(
                BehaviorTree.ConditionNode(
                    name=f"Verify {name} Joined Party",
                    condition_fn=_check_added,
                )
            ),
            BehaviorTree(
                BehaviorTree.ActionNode(
                    name=f"Remove {name} After Unlock Check",
                    action_fn=_remove_test_hero,
                    aftercast_ms=500,
                )
            ),
        ],
    )


def ensure_hero_unlocked(
    hero: HeroType,
    name: str,
    unlock: Callable[[], BehaviorTree],
    log: bool = True,
) -> BehaviorTree:
    """Skip the route that unlocks a hero when the account already has them."""
    return BT.Selector(
        name=f"Ensure {name} Is Unlocked",
        children=[
            BT.Sequence(
                name=f"{name} Already Unlocked",
                children=[
                    hero_is_unlocked(hero, name, log),
                    BT.LogMessage(
                        message=f"{name} is already unlocked; skipping the unlock route.",
                        module_name=MODULE_NAME,
                    ),
                ],
            ),
            BT.Sequence(
                name=f"Unlock {name} If Missing",
                children=[
                    BT.LogMessage(message=f"{name} is missing; starting the unlock route.", module_name=MODULE_NAME),
                    unlock(),
                    BT.LogMessage(message=f"{name} unlock route completed.", module_name=MODULE_NAME),
                ],
            ),
        ],
    )


def UnlockMOX(log: bool = True) -> BehaviorTree:
    return BT.Sequence(
        name="Unlock MOX",
        children=[
            BT.Travel(target_map_id=KAINENG_CENTER_MAP_ID, log=log),
            BT.MoveAndExitMap(
                Vec2f(3243.0, -4911.0),
                target_map_name="Bukdek Byway",
                log=log,
            ),
            BT.MoveAndDialog(
                Vec2f(-5803.48, 18951.70),
                0x85,
                log=log,
            ),
            BT.Wait(1_000),
        ],
    )
