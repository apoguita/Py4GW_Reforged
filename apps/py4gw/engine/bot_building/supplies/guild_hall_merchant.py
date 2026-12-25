"""A trip to the guild hall where every account sells its loot and buys kits. For coroutine bots.

    merchant = GuildHallMerchant(settings, "TitleBotSettings")
    bot.States.AddCustomState(lambda: merchant.visit(bot, all_accounts=party.multibox), "Guild Hall Merchant")

It does nothing until the user switches it on in the settings tab (`merchant.options.draw()`).
Behaviour-tree bots use `bag_check.BagCheck` with the MerchantRules widget instead.
"""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from typing import Any

from py4gw.engine.basics.Console import Console
from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.saved_options import Option
from py4gw.engine.bot_building.saved_options import SavedOptions
from py4gw.engine.bot_building.team.accounts import active_accounts
from py4gw.engine.bot_building.team.accounts import leave_party
from py4gw.engine.bot_building.team.accounts import send_command
from py4gw.engine.bot_building.team.accounts import wait_for_accounts_here
from py4gw.engine.bot_building.team.accounts import wait_until_done
from py4gw.engine.game.Agent import Agent
from py4gw.engine.game.AgentArray import AgentArray
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.model_enums import ModelID
from py4gw.engine.systems.accounts.multiboxing_enums import SharedCommandType

SCROLL_MODELS = (5594, 5595, 5611, 5853, 5975, 5976, 21233)
CONSET_MATERIALS = (
    ModelID.Pile_Of_Glittering_Dust.value,
    ModelID.Bone.value,
    ModelID.Iron_Ingot.value,
    ModelID.Feather.value,
    ModelID.Plant_Fiber.value,
)
NPC_RANGE = 30_000.0

Position = tuple[float, float]


@dataclass(frozen=True)
class OptionKeys:
    """The names of the options in the settings file. Never rename them."""

    enabled: str = "use_restock_kits"
    id_kits: str = "id_kits_target"
    salvage_kits: str = "salvage_kits_target"
    sell_materials: str = "merchant_sell_materials"
    sell_rare: str = "merchant_sell_rare_mats"
    store_materials: str = "merchant_store_consumable_materials"
    buy_ectos: str = "merchant_buy_ectos"
    ecto_threshold: str = "merchant_ecto_threshold"
    settle_ms: str = "merchant_alt_wait_ms"


def npc_position(name_part: str, max_distance: float = NPC_RANGE) -> Position | None:
    """Where the first NPC with this text in its name stands."""
    npcs = AgentArray.Filter.ByDistance(AgentArray.GetNPCMinipetArray(), Player.GetXY(), max_distance)
    for agent_id in npcs:
        if name_part.lower() in Agent.GetNameByID(int(agent_id)).lower():
            return Agent.GetXY(int(agent_id))
    return None


class GuildHallMerchant:
    """``rare_materials``, ``stores_materials`` and ``buys_ectos`` add an option for each of those jobs."""

    def __init__(
        self,
        settings: Settings,
        section: str,
        *,
        rare_materials: dict[int, str] | None = None,
        stores_materials: bool = False,
        buys_ectos: bool = False,
        keys: OptionKeys = OptionKeys(),
    ) -> None:
        self._keys = keys
        self._rare_models = tuple(rare_materials or ())
        rare = [
            Option(keys.sell_rare, f"Sell {' & '.join((rare_materials or {}).values())}", False, needs=keys.enabled)
        ]
        store = [
            Option(keys.store_materials, "Store conset materials instead of selling them", False, needs=keys.enabled)
        ]
        ectos = [
            Option(keys.buy_ectos, "Buy ectoplasm with spare storage gold", False, needs=keys.enabled),
            Option(keys.ecto_threshold, "Keep this much gold in storage", 800_000, needs=keys.buy_ectos),
        ]
        self.options = SavedOptions(
            settings,
            section,
            [
                Option(keys.enabled, "Guild Hall merchant on startup", False),
                Option(keys.id_kits, "ID Kits target", 2, needs=keys.enabled),
                Option(keys.salvage_kits, "Salvage Kits target", 5, needs=keys.enabled),
                *(store if stores_materials else []),
                Option(keys.sell_materials, "Sell common materials", False, needs=keys.enabled),
                *(rare if rare_materials else []),
                *(ectos if buys_ectos else []),
                Option(keys.settle_ms, "Wait afterwards (ms)", 2000, high=5000, needs=keys.enabled),
            ],
        )
        self._stores_materials = stores_materials
        self._buys_ectos = buys_ectos

    @property
    def enabled(self) -> bool:
        return self.options.on(self._keys.enabled)

    def visit(self, bot: Any, *, all_accounts: bool) -> Generator[Any, Any, None]:
        """Leave the party, go to the guild hall, sell and buy. Travel back yourself afterwards."""
        if not self.enabled:
            return
        yield from leave_party(all_accounts=all_accounts)
        if not (yield from self._travel(bot, all_accounts)):
            return

        keys, options = self._keys, self.options
        merchant = yield from self._wait_for_merchant()
        if self._stores_materials and options.on(keys.store_materials):
            materials = ",".join(str(model) for model in CONSET_MATERIALS)
            yield from self._trade((0, 0), ("deposit", materials, "", "0"), all_accounts)
        if options.on(keys.sell_materials):
            yield from self._trade(npc_position("Material Trader"), ("sell", "", "", ""), all_accounts)
            yield from self._trade(merchant, ("sell_merchant_leftovers", "", "10", ""), all_accounts)
        yield from self._trade(merchant, ("sell_nonsalvageable_golds", "", "", ""), all_accounts)
        scrolls = ",".join(str(model) for model in SCROLL_MODELS)
        yield from self._trade(merchant, ("sell_scrolls", scrolls, "", ""), all_accounts)
        yield from self._buy_kits(merchant, all_accounts)
        if self._rare_models and options.on(keys.sell_rare):
            rare = ",".join(str(model) for model in self._rare_models)
            yield from self._trade(npc_position("Rare"), ("sell_rare_mats", rare, "", ""), all_accounts)
        if self._buys_ectos and options.on(keys.buy_ectos):
            keep = options.number(keys.ecto_threshold)
            yield from self._trade(npc_position("Rare"), ("buy_ectoplasm", "1", "0", ""), all_accounts, (keep, keep))
        yield from Routines.Yield.wait(options.number(keys.settle_ms))

    def _travel(self, bot: Any, all_accounts: bool) -> Generator[Any, Any, bool]:
        count = len(active_accounts()) if all_accounts else 1
        if all_accounts:
            sent = send_command(SharedCommandType.TravelToGuildHall)
            yield from wait_until_done(sent, SharedCommandType.TravelToGuildHall, timeout_ms=10_000)
        if not Map.IsGuildHall():
            Map.TravelGH()
        yield from bot.Wait._coro_until_on_outpost()
        for _ in range(60):
            if Map.IsGuildHall():
                yield from wait_for_accounts_here(count)
                return True
            yield from Routines.Yield.wait(500)
        ConsoleLog(bot.bot_name, "Could not reach the guild hall; skipping the merchant.", Console.MessageType.Warning)
        return False

    @staticmethod
    def _wait_for_merchant() -> Generator[Any, Any, Position | None]:
        for _ in range(40):
            position = npc_position("Merchant")
            if position is not None:
                return position
            yield from Routines.Yield.wait(500)
        return None

    @staticmethod
    def _everyone(
        command: SharedCommandType,
        params: tuple[float, float, float, float],
        extra_data: tuple[str, str, str, str],
        all_accounts: bool,
    ) -> Generator[Any, Any, None]:
        """This account sends itself the command too, so everyone runs the same code in the Messaging widget."""
        emails = None if all_accounts else [Player.GetAccountEmail()]
        sent = send_command(command, params, extra_data, emails=emails, include_self=True)
        yield from wait_until_done(sent, command, timeout_ms=120_000)

    def _trade(
        self,
        npc: Position | None,
        extra_data: tuple[str, str, str, str],
        all_accounts: bool,
        limits: tuple[int, int] = (0, 0),
    ) -> Generator[Any, Any, None]:
        if npc is not None:
            yield from self._everyone(SharedCommandType.MerchantMaterials, (*npc, *limits), extra_data, all_accounts)

    def _buy_kits(self, merchant: Position | None, all_accounts: bool) -> Generator[Any, Any, None]:
        if merchant is not None:
            targets = (self.options.number(self._keys.id_kits), self.options.number(self._keys.salvage_kits))
            yield from self._everyone(
                SharedCommandType.MerchantItems, (*merchant, *targets), ("", "", "", ""), all_accounts
            )
