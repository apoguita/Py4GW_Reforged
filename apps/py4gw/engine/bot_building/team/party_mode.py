"""The user's choice between playing with heroes and playing with their other accounts."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

import PyImGui

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.team.hero_team import HeroTeam

HEROES = 0
MULTIBOX = 1
SETTINGS_KEY = "use_multibox_alts"

_BLUE = (0.6, 0.9, 1.0, 1.0)
_GREEN = (0.7, 1.0, 0.7, 1.0)

NodeState = BehaviorTree.NodeState


class PartyMode:
    """Create one per bot, next to its ``HeroTeam``, and keep it at module level."""

    def __init__(
        self, settings: Settings, heroes: HeroTeam, *, section: str = "Settings", multibox: bool = False
    ) -> None:
        self._settings = settings
        self._section = section
        self._heroes = heroes
        self._mode = MULTIBOX if multibox else HEROES
        self._loaded = False
        self._formed = False

    @property
    def multibox(self) -> bool:
        """True with the user's other accounts, False with heroes."""
        return self._mode == MULTIBOX

    def load_once(self) -> None:
        if not self._loaded:
            self._mode = MULTIBOX if self._settings.get_bool(self._section, SETTINGS_KEY, self.multibox) else HEROES
            self._loaded = True

    def draw(self) -> bool:
        """Draw the choice and save it. Returns True when it changed: build a new tree then."""
        self.load_once()
        PyImGui.text("Party Mode")
        mode = PyImGui.radio_button("Single Account with Heroes", self._mode, HEROES)
        PyImGui.same_line(0, 16)
        mode = int(PyImGui.radio_button("Multiboxing", mode, MULTIBOX))
        changed = mode != self._mode
        if changed:
            self._mode = mode
            self._settings.set(self._section, SETTINGS_KEY, self.multibox)
            self.forget_party()
        if self.multibox:
            PyImGui.text_colored("Your other accounts are summoned and invited automatically.", _BLUE)
        else:
            PyImGui.text_colored("The heroes from the Heroes tab are added automatically.", _GREEN)
        return changed

    def forget_party(self) -> None:
        """Make ``form_party_once_node`` form the party again."""
        self._formed = False

    def form_party_node(self) -> BehaviorTree:
        """Behaviour-tree bots: summon and invite the accounts, or swap in the hero team."""

        def _build(_node: BehaviorTree.Node) -> BehaviorTree:
            if self.multibox:
                return BT.CreateParty(multibox_invite=True, timeout_ms=30_000, log=True)
            return self._heroes.form_party_node()

        return BT.Subtree(name="Form Party", subtree_fn=_build)

    def form_party_once_node(self) -> BehaviorTree:
        """The same, only on the first run: adding the heroes again on every run wastes time."""

        def _formed() -> bool:
            return self._formed

        def _remember() -> NodeState:
            self._formed = True
            return NodeState.SUCCESS

        return BT.Selector(
            name="Form Party Once",
            children=[
                BehaviorTree(BehaviorTree.ConditionNode(_formed, name="Party Already Formed")),
                BT.Sequence(
                    name="Form Party And Remember",
                    children=[
                        self.form_party_node(),
                        BehaviorTree(BehaviorTree.ActionNode(_remember, name="Remember Party")),
                    ],
                ),
            ],
        )

    def form_party(self, bot: Any) -> Generator[Any, Any, None]:
        """Coroutine bots: summon and invite the accounts, or swap in the hero team."""
        if self.multibox:
            yield from bot.helpers.Multibox._summon_all_accounts()
            yield from bot.Wait._coro_for_time(4000)
            yield from bot.helpers.Multibox._invite_all_accounts()
        else:
            yield from self._heroes.form_party(bot)
