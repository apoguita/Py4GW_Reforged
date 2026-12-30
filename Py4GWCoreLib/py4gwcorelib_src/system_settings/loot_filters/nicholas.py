"""Nicholas the Traveller -- resolving the scheduled trophy for a week.

**Default is the current week.** A user who never configures this gets this week's item and nothing
else. Beyond that they enter the dates they want to monitor; several may be active at once.

Resolution is delegated to the shared calendar-cycle reader. The schedule is read-only: it is
140 consecutive Mondays, so any date resolves by modular arithmetic and nothing is ever appended.

*(The Calendar widget itself is an **event** calendar and is unrelated to this feature.)*

Resolution is **cached**, because the answer changes at most once a week. The cache is invalidated by
exactly two things: the week turning over, and the selection changing.
"""

from dataclasses import dataclass
from datetime import date
from datetime import timedelta


@dataclass(frozen=True)
class NicholasSelection:
    """One wanted week.

    ``week`` is ``None`` for the rolling current week -- the default -- and a specific Monday for a
    date the user entered.
    """

    week: date | None = None

    @staticmethod
    def current_week() -> "NicholasSelection":
        return NicholasSelection(None)

    @staticmethod
    def on(day: date) -> "NicholasSelection":
        """A date the user entered. Normalised to its Monday, so any day of the week works."""
        return NicholasSelection(monday_of(day))


def monday_of(day: date) -> date:
    """The Monday that starts the given day's week. The schedule is weekly and Monday-aligned."""
    return day - timedelta(days=day.weekday())


def entry_for_week(week: date) -> dict | None:
    """Compatibility dict for existing consumers -- any date, past or far future.

    New code should use ``calendar_cycles.get_nicholas_for_day`` directly.
    """
    from Py4GWCoreLib.py4gwcorelib_src.calendar_cycles import get_nicholas_for_day

    entry = get_nicholas_for_day(week)
    return {
        "week": entry.week,
        "item": entry.item,
        "model_id": entry.model_id,
        "location": entry.location,
        "region": entry.region,
        "campaign": entry.campaign,
        "map_url": entry.map_url,
    }


def entry_for_day(day: date) -> dict | None:
    return entry_for_week(monday_of(day))


def resolve(selections, today: date) -> set[int]:
    """Model ids wanted for a set of selections on a given day."""
    from Py4GWCoreLib.py4gwcorelib_src.calendar_cycles import get_nicholas_for_day

    wanted: set[int] = set()
    for selection in selections:
        week = monday_of(today) if selection.week is None else selection.week
        entry = get_nicholas_for_day(week)
        wanted.add(entry.model_id)
    return wanted


class NicholasCache:
    """Caches the resolved ids; recomputes only when the answer can actually differ."""

    def __init__(self) -> None:
        self._monday: date | None = None
        self._key: tuple = ()
        self._model_ids: set[int] = set()

    def model_ids(self, selections, today: date) -> set[int]:
        monday = monday_of(today)
        key = tuple(sorted((s.week.isoformat() if s.week else "") for s in selections))
        if monday != self._monday or key != self._key:
            self._monday, self._key = monday, key
            self._model_ids = resolve(selections, today)
        return self._model_ids

    def invalidate(self) -> None:
        self._monday = None
        self._key = ()
