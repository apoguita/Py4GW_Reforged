"""Settings-backed persistence for auto-click-chests."""

from .model import RANGE_MAX
from .model import RANGE_MIN
from .model import AutoClickChestsConfig


DOCUMENT = "Widgets/System/Auto Click Chests.ini"
SECTION = "Auto Click Chests"


def _settings():
    try:
        from Py4GWCoreLib.py4gwcorelib_src.Settings import Settings

        return Settings(DOCUMENT, "account")
    except Exception:
        return None


def local_is_ready() -> bool:
    settings = _settings()
    if settings is None:
        return False
    try:
        return settings.is_ready()
    except Exception:
        return False


def section_values(config: AutoClickChestsConfig) -> dict[str, object]:
    return {"enabled": config.enabled, "max_range": config.max_range, "pause_bots": config.pause_bots}


def load() -> AutoClickChestsConfig:
    config = AutoClickChestsConfig()
    settings = _settings()
    if settings is None:
        return config
    config.enabled = settings.get_bool(SECTION, "enabled", config.enabled)
    config.pause_bots = settings.get_bool(SECTION, "pause_bots", config.pause_bots)
    config.max_range = max(RANGE_MIN, min(RANGE_MAX, settings.get_int(SECTION, "max_range", config.max_range)))
    return config


def save(config: AutoClickChestsConfig) -> None:
    settings = _settings()
    if settings is None:
        return
    for key, value in section_values(config).items():
        settings.set(SECTION, key, value)
