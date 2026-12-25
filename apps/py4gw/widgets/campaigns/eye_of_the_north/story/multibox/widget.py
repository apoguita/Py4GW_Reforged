"""The Eye of the North story with a party of the user's own accounts, without heroes or henchmen."""

from __future__ import annotations

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.steps.behaviour_trees.BehaviourTrees import BT as RoutinesBT
from py4gw.widgets.campaigns.eye_of_the_north.story._shared.eye_of_the_north_story import EyeOfTheNorthStory

# Every account has to load the map first, so this waits longer than the library does.
INVITE_TIMEOUT_MS = 30_000
TRAVEL_TIMEOUT_MS = 60_000


def _party_of_accounts(refs_key: str) -> BehaviorTree:
    """Bring the other accounts to this outpost and invite them. ``refs_key`` keeps their replies apart."""
    return BT.Sequence(
        name="Prepare Multibox Party",
        children=[
            story.pacifist(),
            RoutinesBT.Shared.SummonAllAccounts(
                refs_blackboard_key=f"{refs_key}_travel",
                timeout_ms=TRAVEL_TIMEOUT_MS,
                poll_interval_ms=250,
                log=True,
            ),
            RoutinesBT.Shared.InviteAllAccounts(
                refs_blackboard_key=f"{refs_key}_invite",
                timeout_ms=INVITE_TIMEOUT_MS,
                poll_interval_ms=250,
                log=True,
            ),
        ],
    )


story = EyeOfTheNorthStory(
    "EotN Storyline BT - Multibox",
    account_isolation=False,
    first_party=lambda: _party_of_accounts("eotn_party_default"),
    gunnars_hold_party=lambda: _party_of_accounts("eotn_party_eotn"),
    norn_party=lambda: _party_of_accounts("eotn_party_norn"),
)
story.set_steps([*story.opening_steps(), story.gunnars_hold_step(), *story.story_steps()])


def main() -> None:
    story.main()


if __name__ == "__main__":
    main()
