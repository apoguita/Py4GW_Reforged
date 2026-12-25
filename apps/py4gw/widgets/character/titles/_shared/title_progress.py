"""The Statistics tab of a title farmer: rank, points and points per hour of every character."""

from __future__ import annotations

import time
from collections.abc import Callable
from collections.abc import Sequence

import PyImGui

from py4gw.engine.bot_building.team.accounts import account_name
from py4gw.engine.bot_building.team.accounts import active_accounts
from py4gw.engine.bot_building.team.accounts import private_account_label
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.title_enums import TITLE_TIERS
from py4gw.engine.game_data.title_enums import TitleID

_GREEN = (0.4, 1.0, 0.4, 1.0)


class TitleProgress:
    """Create one per bot. Points gained count from the first time a character is seen."""

    def __init__(self, titles: Sequence[TitleID], *, all_accounts: Callable[[], bool] = lambda: True) -> None:
        self._titles = tuple(titles)
        self._all_accounts = all_accounts
        self._first_seen: dict[tuple[str, TitleID], tuple[int, float]] = {}

    def draw(self) -> None:
        own_email = Player.GetAccountEmail()
        accounts = [
            account for account in active_accounts() if self._all_accounts() or account.AccountEmail == own_email
        ]
        if not accounts:
            PyImGui.text("No account statistics available yet.")
        for account in accounts:
            for title in self._titles:
                points = int(account.TitlesData.Titles[int(title)].CurrentPoints)
                self._draw_title(account_name(account), private_account_label(account), title, points)

    def _draw_title(self, character: str, label: str, title: TitleID, points: int) -> None:
        now = time.time()
        first_points, first_time = self._first_seen.setdefault((character, title), (points, now))
        tiers = TITLE_TIERS.get(title, [])
        rank = sum(points >= tier.required for tier in tiers)
        rank_name = tiers[rank - 1].name if rank else "Unranked"

        PyImGui.separator()
        PyImGui.text(f"{label}  {title.name}: {rank_name} (Rank {rank}/{len(tiers)})")
        PyImGui.text(f"Total Points: {points:,}")
        if tiers and rank == len(tiers):
            PyImGui.progress_bar(1.0, -1, 0, "Complete")
            PyImGui.text_colored("Maximum rank achieved. Title complete.", _GREEN)
        elif tiers:
            goal = tiers[rank].required
            PyImGui.text(f"Next Rank: {goal:,}  Points To Go: {goal - points:,}")
            PyImGui.progress_bar(min(points / max(goal, 1), 1.0), -1, 0, f"{points:,} / {goal:,}")
        elapsed = now - first_time
        gained = points - first_points
        per_hour = int(gained / elapsed * 3600) if elapsed > 0 else 0
        running = time.strftime("%H:%M:%S", time.gmtime(elapsed))
        PyImGui.text(f"+{gained:,} points ({per_hour:,}/hr) in {running}")
