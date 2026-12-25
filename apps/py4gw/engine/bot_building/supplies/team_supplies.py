"""Restock and use consets, food (PCons) and summoning stones, alone or on every account. For coroutine bots.

    supplies = Supplies(bot, settings, "TitleBotSettings")
    bot.States.AddCustomState(lambda: supplies.restock(all_accounts=party.multibox), "Restock Consumables")
    bot.States.AddCustomState(lambda: supplies.use(all_accounts=party.multibox), "Use Consumables")

The items are listed in `apps/py4gw/engine/game_data/consumables.py`.
"""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.saved_options import Option
from py4gw.engine.bot_building.saved_options import SavedOptions
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.consumables import CONSET
from py4gw.engine.game_data.consumables import CONSET_MODELS
from py4gw.engine.game_data.consumables import PCON_RESTOCK_MODELS
from py4gw.engine.game_data.consumables import PCONS
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.global_cache import GLOBAL_CACHE

FULL_MORALE = 110
UPKEEP_MS = 15_000


def eat_for_morale(model_id: int, times: int = 1) -> Generator[Any, Any, None]:
    """Eat morale food such as honeycomb, at most `times`, while anyone in the party is below full morale."""
    for _ in range(times):
        morale = [int(value) for _agent, value in GLOBAL_CACHE.Party.GetPartyMorale() or [] if int(value or 0) > 0]
        item_id = GLOBAL_CACHE.Inventory.GetFirstModelID(model_id)
        if not item_id or min(morale or [int(Player.GetMorale() or FULL_MORALE)]) >= FULL_MORALE:
            return
        GLOBAL_CACHE.Inventory.UseItem(item_id)
        yield from Routines.Yield.wait(250)


class Supplies:
    def __init__(
        self,
        bot: Botting,
        settings: Settings,
        section: str,
        *,
        summoning_stones: bool = True,
        on_by_default: bool = False,
    ) -> None:
        self._bot = bot
        self._has_stones = summoning_stones
        stones = [
            Option("use_summoning_stones", "Restock & use Summoning Stones", on_by_default),
            Option("summoning_stones_restock_target", "Summoning Stones target", 10, high=999),
        ]
        self.options = SavedOptions(
            settings,
            section,
            [
                Option("use_conset", "Restock & use Conset", on_by_default),
                Option("conset_restock_target", "Conset target", 250, high=999),
                Option("use_pcons", "Restock & use Pcons", on_by_default),
                Option("pcon_restock_target", "Pcons target", 250, high=999),
                *(stones if summoning_stones else []),
            ],
        )

    @property
    def use_conset(self) -> bool:
        return self.options.on("use_conset")

    @property
    def use_pcons(self) -> bool:
        return self.options.on("use_pcons")

    @property
    def use_stones(self) -> bool:
        return self._has_stones and self.options.on("use_summoning_stones")

    def draw(self) -> None:
        self.options.draw()
        self.apply()

    def apply(self) -> None:
        """Tell the bot's own upkeep which items this account should keep active."""
        for item in CONSET:
            self._bot.Properties.ApplyNow(item.property_name, "active", self.use_conset)
        for name in (*(item.property_name for item in PCONS), "honeycomb"):
            self._bot.Properties.ApplyNow(name, "active", self.use_pcons)
        self._bot.Properties.ApplyNow("summoning_stone", "active", self.use_stones)

    def restock(self, *, all_accounts: bool) -> Generator[Any, Any, None]:
        """Take items from storage until the bags hold the target amounts."""
        self.apply()
        multibox = self._bot.helpers.Multibox
        conset, pcons = self.options.number("conset_restock_target"), self.options.number("pcon_restock_target")
        if self.use_conset:
            if all_accounts:
                yield from multibox._restock_conset_message(conset)
            else:
                yield from self._restock_here(CONSET_MODELS, conset)
        if self.use_pcons:
            if all_accounts:
                yield from multibox._restock_all_pcons_message(pcons)
            else:
                yield from self._restock_here(PCON_RESTOCK_MODELS, pcons)
        if self.use_stones:
            stones = self.options.number("summoning_stones_restock_target")
            if all_accounts:
                yield from multibox._restock_summoning_stones_message(stones)
            else:
                yield from self._bot.helpers.Restock._restock_summoning_stones_impl(stones)

    def use(self, *, all_accounts: bool) -> Generator[Any, Any, None]:
        """Use every chosen item whose effect is not active yet."""
        self.apply()
        items = [*(CONSET if self.use_conset else ()), *(PCONS if self.use_pcons else ())]
        if all_accounts:
            multibox = self._bot.helpers.Multibox
            for item in items:
                effect = GLOBAL_CACHE.Skill.GetID(item.effect_name)
                yield from multibox._use_consumable_message((item.model_id, effect, 0, 0))
            if self.use_pcons:
                yield from multibox._use_consumable_message((ModelID.Honeycomb.value, 0, 0, 0))
            if self.use_stones:
                yield from multibox._use_summoning_stone_message()
            return
        if items:
            yield from Routines.Yield.Items.UseConsumables([(item.model_id, item.effect_name) for item in items])
        if self.use_pcons:
            yield from eat_for_morale(ModelID.Honeycomb.value, times=4)
        if self.use_stones:
            yield from self._bot.helpers.Items._use_summoning_stone()

    def keep_in_use(self, *, all_accounts: bool) -> Generator[Any, Any, None]:
        """Run as a managed coroutine: use the items again whenever they wear off outside town."""
        while True:
            yield from self._bot.Wait._coro_for_time(UPKEEP_MS)
            if Routines.Checks.Map.MapValid() and not Routines.Checks.Map.IsOutpost():
                yield from self.use(all_accounts=all_accounts)

    @staticmethod
    def _restock_here(models: tuple[int, ...], quantity: int) -> Generator[Any, Any, None]:
        for model_id in models:
            yield from Routines.Yield.Items.RestockItems(model_id, quantity)
