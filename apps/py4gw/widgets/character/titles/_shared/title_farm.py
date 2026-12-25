"""Everything a title farmer has besides its route: party mode, heroes, supplies, merchant, statistics.

    def routine(bot):
        start = bot.States.AddHeader("Prepare For Farm")
        farm.prepare(OUTPOST)
        combat = bot.States.AddHeader("Start Combat")
        farm.restart_after_wipe(combat)
        farm.fight_everything()
        farm.use_supplies()
        farm.dialog(1234, 5678, 0x84)  # Take the blessing.
        bot.Move.FollowAutoPath(ROUTE)
        farm.return_to(OUTPOST)
        bot.States.JumpToStepName(start)

    bot = Botting("My Title Farm")
    farm = TitleFarm(bot, routine, titles=[TitleID.Asuran])
    main = farm.main

See `apps/py4gw/widgets/character/titles/deldrimor/title_farm` for a complete example.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from collections.abc import Generator
from collections.abc import Sequence
from typing import Any

import PyImGui
import PySystem

from py4gw.engine.basics.Console import ConsoleLog
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting.Botting import BottingClass as Botting
from py4gw.engine.bot_building.Routines import Routines
from py4gw.engine.bot_building.saved_options import Option
from py4gw.engine.bot_building.saved_options import SavedOptions
from py4gw.engine.bot_building.supplies.guild_hall_merchant import GuildHallMerchant
from py4gw.engine.bot_building.supplies.team_supplies import Supplies
from py4gw.engine.bot_building.team.accounts import leave_party
from py4gw.engine.bot_building.team.accounts import let_hero_ai_fight
from py4gw.engine.bot_building.team.hero_team import HeroTeam
from py4gw.engine.bot_building.team.party_mode import PartyMode
from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.title_enums import TitleID
from py4gw.widgets.character.titles._shared.title_progress import TitleProgress

ICON = os.path.join(PySystem.Console.get_projects_path(), "apps", "py4gw", "engine", "basics", "assets", "textures", "Reforged_Icon.png")
TAB_SIZE = (500, 620)
RANDOM_DISTRICT = "randomize_district"

Steps = Generator[Any, Any, None]


def bot_settings(bot: Botting) -> Settings:
    """The settings file the Botting window already uses for this bot."""
    name = bot.config.bot_name
    return Settings(f"BottingClass/bot_{name}/bot_{name}.ini", "account")


class TitleFarm:
    """``section`` is where the bot's options are saved, so never change it for an existing bot."""

    def __init__(
        self,
        bot: Botting,
        routine: Callable[[Botting], None],
        *,
        titles: Sequence[TitleID],
        section: str = "TitleBotSettings",
        supplies: Supplies | None = None,
        merchant: GuildHallMerchant | None = None,
        random_district: bool = True,
        looting: bool = True,
        multibox_by_default: bool = False,
        draw_more_settings: Callable[[], object] = lambda: None,
        icon: str = ICON,
    ) -> None:
        settings = bot_settings(bot)
        self.bot = bot
        self.heroes = HeroTeam(document=f"Widgets/Bots/{bot.config.bot_name}/Heroes.json")
        self.party = PartyMode(settings, self.heroes, section=section, multibox=multibox_by_default)
        self.supplies = supplies
        self.merchant = merchant
        self._progress = TitleProgress(titles, all_accounts=lambda: self.multibox)
        self._travel = SavedOptions(settings, section, [Option(RANDOM_DISTRICT, "Randomize EU District", True)])
        self._offers_random_district = random_district
        self._looting = looting
        self._draw_more_settings = draw_more_settings
        self._icon = icon
        bot.SetMainRoutine(routine)
        bot.UI.override_draw_config(self._draw_settings)

    @property
    def multibox(self) -> bool:
        """True when playing with the user's other accounts, False with heroes."""
        self.party.load_once()
        return self.party.multibox

    # region Steps to add in the routine

    def prepare(self, outpost_map: int, *, visit_merchant: bool = True) -> None:
        """Sell and restock in the guild hall, travel, form the party, restock supplies and set hard mode."""
        add_step = self.bot.States.AddCustomState
        if visit_merchant:
            self.visit_merchant()
        add_step(lambda: leave_party(all_accounts=self.multibox), "Leave Party")
        add_step(lambda: self.travel_now(outpost_map), "Travel To Outpost")
        add_step(self._form_party_now, "Form Party")
        supplies = self.supplies
        if supplies is not None:
            add_step(lambda: supplies.restock(all_accounts=self.multibox), "Restock Supplies")
        self.bot.Party.SetHardMode(True)

    def visit_merchant(self) -> None:
        merchant = self.merchant
        if merchant is not None:
            self.bot.States.AddCustomState(
                lambda: merchant.visit(self.bot, all_accounts=self.multibox), "Guild Hall Merchant"
            )

    def restart_after_wipe(self, step_name: str | Callable[[], str], *, regroup: bool = True, **options: Any) -> None:
        """Go to ``step_name`` after a wipe. ``regroup``: also wait for members who fall behind or die."""
        self.bot.Events.OnPartyWipeRestartAt(step_name, **options)
        if regroup:
            routines = self.bot.Templates.Routines
            self.bot.Events.OnPartyMemberBehindCallback(lambda: routines.OnPartyMemberBehind())
            self.bot.Events.OnPartyMemberInDangerCallback(lambda: routines.OnPartyMemberInDanger())
            self.bot.Events.OnPartyMemberDeadBehindCallback(lambda: routines.OnPartyMemberDeathBehind())

    def fight_everything(self) -> None:
        """Let HeroAI fight, on every account when multiboxing."""
        if self.multibox:
            self.bot.Templates.Multibox_Aggressive()
        else:
            self.bot.Templates.Aggressive()
        if not self._looting:
            self.bot.Properties.Disable("auto_loot")
        self.bot.Properties.Enable("auto_inventory_management")
        self.bot.States.AddCustomState(self._start_fighting_now, "Switch HeroAI On")

    def use_supplies(self) -> None:
        supplies = self.supplies
        if supplies is not None:
            self.bot.States.AddCustomState(lambda: supplies.use(all_accounts=self.multibox), "Use Supplies")

    def dialog(self, x: float, y: float, *dialog_ids: int, every_account: bool = True) -> None:
        """Walk to an NPC and give these answers in order, on every account when multiboxing."""
        self.bot.States.AddCustomState(
            lambda: self._dialog_now(x, y, dialog_ids, self.multibox and every_account), f"Dialog At {x:.0f}, {y:.0f}"
        )

    def return_to(self, outpost_map: int) -> None:
        """Every account resigns; a party of heroes simply travels."""
        if self.multibox:
            self.bot.Multibox.ResignParty()
        else:
            self.bot.Map.Travel(target_map_id=outpost_map)
        self.bot.Wait.UntilOnOutpost()

    # endregion

    # region Coroutines, for a bot's own steps

    def travel_now(self, map_id: int) -> Steps:
        if self._offers_random_district and self._travel.on(RANDOM_DISTRICT):
            yield from self.bot.Map._coro_travel_random_district(map_id, change_district=True)
        else:
            yield from self.bot.Map._coro_travel(map_id)

    def _form_party_now(self) -> Steps:
        if self.multibox:
            let_hero_ai_fight(looting=self._looting)
        yield from self.party.form_party(self.bot)

    def _start_fighting_now(self) -> Steps:
        self.bot.Properties.ApplyNow("auto_loot", "active", self._looting)
        self.bot.ResetHeroAICombatState(looting=self._looting)
        if self.multibox:
            let_hero_ai_fight(looting=self._looting)
        yield from Routines.Yield.wait(500)

    def _dialog_now(self, x: float, y: float, dialog_ids: tuple[int, ...], every_account: bool) -> Steps:
        move = self.bot.Move
        if every_account:
            yield from move._coro_xy_and_interact_npc(x, y)
            yield from Routines.Yield.wait(1500)
            for dialog_id in dialog_ids:
                yield from self.bot.helpers.Multibox._send_dialog_with_target(dialog_id)
                yield from Routines.Yield.wait(1500)
            # Answering pauses HeroAI on the followers.
            let_hero_ai_fight(looting=self._looting)
            return
        yield from move._coro_xy_and_dialog(x, y, dialog_ids[0])
        yield from Routines.Yield.wait(500)
        for dialog_id in dialog_ids[1:]:
            Player.SendDialog(dialog_id)
            yield from Routines.Yield.wait(500)

    # endregion

    def main(self) -> None:
        self.heroes.load_once()
        if Map.IsMapLoading():
            return
        self.bot.Update()
        self.bot.UI.draw_window(
            icon_path=self._icon, extra_tabs=[("Statistics", self._draw_statistics), ("Heroes", self._draw_heroes)]
        )

    def _draw_settings(self) -> None:
        if self.party.draw() and not self.bot.RebuildRoutine():
            ConsoleLog(self.bot.bot_name, "Stop the bot and start it again to use the new party mode.")
        if self._offers_random_district:
            self._travel.draw()
        PyImGui.separator()
        if self.supplies is not None:
            self.supplies.draw()
        if self.merchant is not None:
            PyImGui.separator()
            self.merchant.options.draw()
        self._draw_more_settings()

    def _draw_statistics(self) -> None:
        if PyImGui.begin_child("StatisticsTab", TAB_SIZE, False):
            self._progress.draw()
        PyImGui.end_child()

    def _draw_heroes(self) -> None:
        self.heroes.draw_tab("HeroesTab", TAB_SIZE)
