"""Profiled map-load callback for automatic reputation-title selection."""

from typing import Optional

from py4gw.engine.game.Map import Map
from py4gw.engine.game.Player import Player
from py4gw.engine.game.Quest import Quest
from py4gw.engine.systems.game_checks.Checks import Checks
from py4gw.engine.systems.system_settings.frame_controller import FrameController

from . import model
from . import persistence


class TitleOnMapLoadController(FrameController):
    """Apply one configured reputation title after each supported map load."""

    CALLBACK_NAME = "Title On Map Load"

    def __init__(self) -> None:
        self.config = persistence.load()
        self._settings_account_email = ""
        self._last_map_id = 0
        self._title_applied = False

    def set_enabled(self, enabled: bool) -> None:
        self.config.enabled = bool(enabled)
        persistence.save(self.config)
        self._title_applied = False

    def reload_account_settings(self) -> bool:
        self.config = persistence.load()
        self._title_applied = False
        return True

    def _refresh_local_config_after_bind(self) -> bool:
        try:
            account_email = str(Player.GetAccountEmail() or "").strip()
        except Exception:
            return False
        if not account_email:
            return False
        if account_email == self._settings_account_email:
            return True
        if not persistence.local_is_ready():
            return False
        self.config = persistence.load()
        self._settings_account_email = account_email
        self._title_applied = False
        return True

    @staticmethod
    def _title_for_map(map_name: str, map_id: int) -> Optional[model.TitleID]:
        try:
            quest_ids = set(Quest.GetQuestLogIds())
            for quest_id, title_id in model.QUEST_TITLE_OVERRIDES.items():
                if quest_id in quest_ids:
                    return title_id
        except Exception:
            pass

        for entry in model.TITLE_MAP_ENTRIES:
            if map_name in entry.map_names or map_id in entry.map_ids:
                return entry.title_id
        return None

    def _reset_for_unready_map(self) -> None:
        self._last_map_id = 0
        self._title_applied = False

    def _apply(self) -> None:
        if not self._refresh_local_config_after_bind() or not self.config.enabled:
            return

        try:
            if not Checks.Map.MapValid() or not Map.IsExplorable():
                self._reset_for_unready_map()
                return

            map_id = int(Map.GetMapID() or 0)
            if map_id != self._last_map_id:
                self._last_map_id = map_id
                self._title_applied = False
            if self._title_applied:
                return

            title_id = self._title_for_map(str(Map.GetMapName() or ""), map_id)
            if title_id is not None:
                Player.SetActiveTitle(int(title_id))
            self._title_applied = True
        except Exception as exc:
            self.log("title update error: %s" % exc)


_controller: Optional[TitleOnMapLoadController] = None


def get_controller() -> TitleOnMapLoadController:
    """Return the process-wide title-on-map-load controller."""

    global _controller
    if _controller is None:
        _controller = TitleOnMapLoadController()
    return _controller
