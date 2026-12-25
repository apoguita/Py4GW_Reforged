"""The titles of an account by category, with a progress bar to the next tier."""

from __future__ import annotations

import PyImGui

from py4gw.engine.basics.Color import ColorPalette
from py4gw.engine.game.Player import Player
from py4gw.engine.game_data.title_enums import TITLE_CATEGORIES
from py4gw.engine.game_data.title_enums import TITLE_NAME
from py4gw.engine.game_data.title_enums import TITLE_TIERS


class TitleData:
    """Fill `points` and `active_title_id` yourself to show the titles of another account."""

    def __init__(self) -> None:
        self.points: dict[int, int] = {}  # by title id
        self.active_title_id: int | None = None

    def update(self) -> None:
        """Read this account's titles."""
        titles = {title_id: Player.GetTitle(title_id) for title_id in Player.GetTitleArray()}
        self.points = {title_id: title.current_points for title_id, title in titles.items() if title}
        self.active_title_id = Player.GetActiveTitleID()

    def draw_content(self) -> None:
        if self.active_title_id:
            name = TITLE_NAME.get(self.active_title_id, f"Unknown ({self.active_title_id})")
            PyImGui.text(f"Active Title: {name}")
            PyImGui.separator()
        for category, title_ids in TITLE_CATEGORIES.items():
            titles = sorted((title_id for title_id in title_ids if title_id in self.points), key=self._completion)
            if titles and PyImGui.collapsing_header(category, PyImGui.TreeNodeFlags.NoFlag):
                for title_id in reversed(titles):
                    self._draw_title(title_id)

    def _completion(self, title_id: int) -> float:
        tiers = TITLE_TIERS.get(title_id, [])
        return self.points[title_id] / tiers[-1].required if tiers and tiers[-1].required else 0.0

    def _draw_title(self, title_id: int) -> None:
        points = self.points[title_id]
        tiers = TITLE_TIERS.get(title_id, [])
        reached = [tier for tier in tiers if points >= tier.required]
        following = next((tier for tier in tiers if points < tier.required), None)
        start = reached[-1].required if reached else 0
        if reached:
            PyImGui.text(f"{reached[-1].name} ({reached[-1].tier})" + ("" if following else " [MAX]"))
        else:
            PyImGui.text(f"{TITLE_NAME.get(title_id, f'Unknown ({title_id})')} (0)")

        progress = (points - start) / (following.required - start) if following else 1.0
        label = f"{points:,} / {following.required:,}" if following else f"{points:,} / MAX"
        violet = ColorPalette.GetColor("midnight_violet").to_tuple_normalized()
        PyImGui.push_style_color(PyImGui.ImGuiCol.PlotHistogram, violet)
        PyImGui.progress_bar(progress, PyImGui.get_content_region_avail()[0], 0, label)
        PyImGui.pop_style_color(1)
        PyImGui.separator()
