"""Pure data for the auto-click-chests feature."""

from dataclasses import dataclass

from py4gw.engine.game_data.game_data_enums import Range

RANGE_MIN = 100
RANGE_MAX = 5000
RANGE_DEFAULT = 1000

# Named ranges offered in the range dropdown, from the game's own distances.
RANGE_PRESETS: tuple[tuple[str, int], ...] = (
    ("Earshot (aggro)", int(Range.Earshot.value)),
    ("Spellcast", int(Range.Spellcast.value)),
    ("Longbow", int(Range.Longbow.value)),
    ("Spirit", int(Range.Spirit.value)),
    ("Compass", int(Range.Compass.value)),
)


@dataclass
class AutoClickChestsConfig:
    enabled: bool = False
    max_range: int = RANGE_DEFAULT
    pause_bots: bool = True
