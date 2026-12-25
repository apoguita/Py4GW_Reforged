"""Data model shared by the dungeon bots and their dungeon definitions."""

from __future__ import annotations

import time
from collections.abc import Callable
from collections.abc import Mapping
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field

from Py4GWCoreLib.py4gwcorelib_src.BehaviorTree import BehaviorTree

Point = tuple[float, float]
Step = tuple[str, Callable[[], BehaviorTree]]

HERO_FIGHT = 0
HERO_GUARD = 1


@dataclass(frozen=True)
class HeroBuild:
    """One hero slot: who, which skill template, and the native behavior to run it in."""

    hero_id: int
    template: str
    behavior: int = HERO_GUARD


@dataclass(frozen=True)
class Dungeon:
    """Everything the farmer needs to run one dungeon.

    `route_map_ids` lists every map of a run in visiting order, town first. The
    step guard relies on that order to tell "already past this step" from "lost".
    `quest_id` is 0 for a dungeon without a quest, which then never shows in the log.
    """

    key: str
    name: str
    quest_id: int
    route_map_ids: tuple[int, ...]
    dungeon_map_ids: tuple[int, ...]
    heroes: Sequence[HeroBuild]
    player_templates: Mapping[str, str]
    build_steps: Callable[['Dungeon'], list[Step]]
    end_chest_gadget_id: int
    # Only for a quest handed in at the town; others are rewarded inside the dungeon.
    claim_reward_in_town: Callable[[], BehaviorTree] | None = None
    # Item of the end chest the quest giver asks for, if any.
    quest_item_model_id: int = 0
    # For a quest handed in on the way, outside the town: the town step must not abandon it once done.
    keep_finished_quest: bool = False
    # Label of the option to keep the quest item instead of handing it in; empty when the dungeon has none.
    keep_quest_item_label: str = ''
    # Escort NPCs walking with the party, which the summoning-stone service must not take for a summon.
    escort_npc_names: tuple[str, ...] = ()

    @property
    def town_map_id(self) -> int:
        return self.route_map_ids[0]


@dataclass
class Options:
    """User options, edited by the widget and read live by the steps."""

    hard_mode: bool = True
    manage_team: bool = True
    use_consets: bool = False
    use_summoning_stones: bool = False
    min_free_slots: int = 8
    # Read only by dungeons with a keep_quest_item_label.
    keep_quest_item: bool = False


@dataclass
class RunStats:
    """Session statistics of one dungeon bot."""

    successes: int = 0
    failures: int = 0
    durations_s: list[float] = field(default_factory=list)
    started_at: float | None = None

    def begin(self) -> None:
        """Open a run; a run still open at this point never reached its chest."""
        if self.started_at is not None:
            self.failures += 1
        self.started_at = time.monotonic()

    def succeed(self) -> None:
        if self.started_at is None:
            return
        self.successes += 1
        self.durations_s.append(time.monotonic() - self.started_at)
        self.started_at = None

    def abandon(self) -> None:
        """Close a run the user stopped, without counting it as a failure."""
        self.started_at = None

    def elapsed_s(self) -> float:
        return 0.0 if self.started_at is None else time.monotonic() - self.started_at


@dataclass
class RunContext:
    """Mutable state shared by the widget and the running steps."""

    options: Options = field(default_factory=Options)
    stats: RunStats = field(default_factory=RunStats)
    # Where the running step wants the heroes, or None to let them follow.
    hero_flag: Point | None = None
    hero_flag_held_in_battle: bool = False
    # True while a step keeps looting off; tells it apart from looting the user turned off.
    looting_paused: bool = False


CONTEXT = RunContext()
