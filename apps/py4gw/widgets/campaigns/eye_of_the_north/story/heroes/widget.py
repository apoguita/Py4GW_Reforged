from __future__ import annotations

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.game.native.internals.types import Vec2f
from py4gw.engine.game_data.hero_enums import HeroType
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import KAINENG_CENTER_MAP_ID
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import MODULE_NAME
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import STORY_HEROES
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import CompleteOptionalXandraTournament
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import UnlockMOX
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import ensure_hero_unlocked
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import prepare_hero_party
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import prepare_justice_party
from py4gw.widgets.campaigns.eye_of_the_north._shared.eye_of_the_north import prepare_standard_party
from py4gw.widgets.campaigns.eye_of_the_north.minigames.norn_fighting_tournament._shared.norn_tournament import (
    fight_norn_tournament,
)
from py4gw.widgets.campaigns.eye_of_the_north.minigames.norn_fighting_tournament._shared.norn_tournament import (
    unlock_norn_tournament_skills,
)
from py4gw.widgets.campaigns.eye_of_the_north.story._shared.eye_of_the_north_story import EyeOfTheNorthStory

OLIAS_HEROES = {**STORY_HEROES, HeroType.Olias: "OAhjUwGpYOyhqAVANUVxYezLGA"}
XANDRA_HEROES = {**OLIAS_HEROES, HeroType.Xandra: "OAOjAyhDJPYTnp17xFOhmtkLGA"}


def _prepare_standard_party_olias() -> BehaviorTree:
    return prepare_hero_party(OLIAS_HEROES, henchmen=(3, 6, 1, 4, 2))


def _prepare_standard_party_xandra() -> BehaviorTree:
    return prepare_hero_party(XANDRA_HEROES, henchmen=(3,))


def Unlock_Xandra() -> BehaviorTree:
    return BT.Sequence(
        name="Talk to Gunnar",
        map_id_or_name="Gunnar's Hold",
        children=[
            BT.MoveAndDialog(Vec2f(24078.0, -7512.0), 0x832804),
        ],
    )


def PrepareXandraTournament(
    return_outpost_name: str = "Gunnar's Hold",
    log: bool = True,
) -> BehaviorTree:
    """Prepare the build and unlock tournament access once before retries."""

    return BT.Sequence(
        name="Prepare Xandra Tournament",
        children=[
            unlock_norn_tournament_skills(log=log),
            BT.Travel(target_map_name=return_outpost_name, log=log),
            BT.MoveAndDialog(Vec2f(17763.00, -11467.00), 0x834A01),
        ],
    )


def ToKamadanForOlias(log: bool = True) -> BehaviorTree:
    return BT.Sequence(
        name="Sunspears In Cantha - Reach Kamadan",
        children=[
            BT.Travel(target_map_id=KAINENG_CENTER_MAP_ID, log=log),
            _prepare_standard_party_olias(),
            BT.VanquishNode([
                (3049.35, -2020.75),
                (2739.30, -3710.67),
                (-648.30, -3493.72),
                (-1661.91, -636.09),
            ], log=log),
            BT.MoveAndDialog(Vec2f(-1131.99, 818.35), 0x82D401, log=log),
            BT.MoveAndExitMap(Vec2f(-2439.0, 1732.0), target_map_id=290, log=log),
            BT.VanquishNode([
                (-2995.68, 2077.20),
                (-6938.10, 4286.61),
                (-6064.40, 5300.26),
                (-2396.20, 5260.67),
                (-5031.77, 6001.52),
                (-5899.57, 7240.19),
            ], log=log),
            BT.TargetAgentByModelIDAndSendDialog(4914, 0x82D404, log=log),
            BT.Wait(500),
            BT.SendDialog(0x87, log=log),
            BT.WaitForMapLoad(map_id=400),
            story.aggressive(),
            BT.VanquishNode([
                (-1712.16, -700.23),
                (-907.97, -2862.29),
                (742.42, -4167.73),
                (1352.94, -3694.75)]),
            BT.Wait(5000),
            BT.VanquishNode([    
                (1786, -1448)]),
            BT.Wait(5000),
            BT.VanquishNode([
                (2651.48, -3750.63),
                (3355.63, -2151.82),
                (4347, -1682),]),
            BT.Wait(5000),
            BT.VanquishNode([    
                (279, 811)
            ], pause_on_combat=True, log=log),
            BT.WaitForMapLoad(map_id=290, timeout_ms=60000),
            BT.TargetAgentByModelIDAndSendDialog(4914, 0x84, log=log),
            BT.SendDialog(0x85),
            BT.WaitForMapLoad(map_id=543),
            BT.Wait(2_000),
            BT.TargetAgentByModelIDAndSendDialog(4829, 0x82D407, log=log),
        ],
    )


def ToConsulateDocksForOlias(log: bool = True) -> BehaviorTree:
    return BT.Sequence(
        name="Unlock Consulate Docks",
        children=[
            BT.Travel(target_map_id=KAINENG_CENTER_MAP_ID, log=log),
            BT.LeaveParty(),
            BT.Travel(target_map_id=449, log=log),
            BT.Move(Vec2f(-8075.89, 14592.47), log=log),
            BT.Move(Vec2f(-6743.29, 16663.21), log=log),
            BT.Move(Vec2f(-5271.00, 16740.00), log=log),
            BT.WaitForMapLoad(map_id=429),
            BT.MoveAndDialog(Vec2f(-4631.86, 16711.79), 0x85, log=log),
            BT.WaitForMapLoad(map_id=493),
        ],
    )

def ToLionsArch() -> BehaviorTree:
    return BT.Sequence(
        "To Lion's Arch",
        children=[
            BT.Travel(KAINENG_CENTER_MAP_ID),

            BT.VanquishNode([
                    (3049.35, -2020.75),
                    (2739.30, -3710.67),
                    (-648.30, -3493.72),
                    (-1661.91, -636.09),
                ]),

            BT.MoveAndDialog(Vec2f(-1006.97,-817.63),0x81DF01),
            BT.MoveAndExitMap((-2439,1732),target_map_id=290),
            BT.VanquishNode(
                [
                    (-2995.68, 2077.20),
                    (-6938.10, 4286.61),
                    (-6064.40, 5300.26),
                    (-2396.20, 5260.67),
                    (-5031.77, 6001.52),
                ],
            ),
            BT.MoveAndDialog(Vec2f(-5626.17, 7017.33),0x81DF04),
            BT.MoveAndDialog(Vec2f(-4661.13, 7479.86),0x84),
            BT.WaitForMapLoad(map_name="Lion's Gate"),
            BT.MoveAndDialog(Vec2f(-1181, 1038),0x85),
            BT.Travel(55),
            BT.MoveAndDialog(Vec2f(328.00,9594.00),0x81DF07),

        ],
    )

def CompleteOliasUnlock(log: bool = True) -> BehaviorTree:
    return BT.Sequence(
        name="All For One And One For Justice",
        children=[
            ToLionsArch(),
            BT.LeaveParty(),
            prepare_justice_party(),
            BT.MoveAndDialog(Vec2f(-1137.00, 2501.00), 0x84, log=log),
            BT.WaitForMapLoad(map_id=471),
            BT.Wait(3_000),
            BT.MoveAndDialog(Vec2f(5117.00, 10515.00), 0x830E04, log=log),
            story.aggressive(),
            # Completing the quest teleports the party to Lion's Arch, often
            # before this route is done. Stop the route there: its remaining
            # moves would fail inside Lion's Arch and restart the whole step.
            BT.RunUntilMapLoad(
                BT.VanquishNode(
                    [
                        (8518.10, 9309.66),
                        (8067.40, 5703.23),
                        (5657.20, 4485.55),
                        (4461.65, -710.88),
                        (10750.0, 2100.0),
                    ],
                    pause_on_combat=True,
                    log=log,
                ),
                map_id=55,
                timeout_ms=120000,
            ),
            BT.WaitForMapLoad(map_id=55, timeout_ms=30000),
            BT.LeaveParty(),
            BT.Travel(target_map_id=449, log=log),
            BT.Move(Vec2f(-8149.02, 14900.65), log=log),
            BT.MoveAndDialog(Vec2f(-6480.00, 16331.00), 0x830E07, log=log),
        ],
    )


def UnlockOlias() -> BehaviorTree:
    return BT.Sequence(
        name="Unlock Olias",
        children=[ToKamadanForOlias(), ToConsulateDocksForOlias(), CompleteOliasUnlock()],
    )


story = EyeOfTheNorthStory(
    MODULE_NAME,
    account_isolation=True,
    first_party=prepare_standard_party,
    gunnars_hold_party=_prepare_standard_party_olias,
    norn_party=_prepare_standard_party_xandra,
)
story.set_steps(
    [
        *story.opening_steps(),
        ("Ensure MOX Unlocked", lambda: ensure_hero_unlocked(HeroType.MOX, "MOX", UnlockMOX)),
        ("Ensure Olias Unlocked", lambda: ensure_hero_unlocked(HeroType.Olias, "Olias", UnlockOlias)),
        story.gunnars_hold_step(),
        ("Talk To Gunnar", Unlock_Xandra),
        ("Optional Xandra Tournament", CompleteOptionalXandraTournament),
        ("PrepareXandraTournament", PrepareXandraTournament),
        ("Fight Sequence", lambda: fight_norn_tournament(story.aggressive, story.pacifist)),
        *story.story_steps(),
    ]
)


def main() -> None:
    story.main()


if __name__ == "__main__":
    main()
