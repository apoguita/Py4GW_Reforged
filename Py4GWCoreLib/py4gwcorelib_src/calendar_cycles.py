"""Read-only access to the Nicholas and Zaishen calendar rotations.

The raw schedules live in ``enums_src/Calendar_enums.py``. This module owns the
server-reset arithmetic so bots, widgets, and loot filters do not each keep a
private copy of it. Returned values are snapshots: nothing here mutates the
underlying schedule tables.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from functools import lru_cache


_ZAISHEN_RESET_HOURS = 16
_NICHOLAS_RESET_HOURS = 15


class ZaishenTrack(str, Enum):
    MISSION = "mission"
    BOUNTY = "bounty"
    VANQUISH = "vanquish"
    COMBAT = "combat"


@dataclass(frozen=True)
class ZaishenEntry:
    track: ZaishenTrack
    rotation_day: date
    index: int
    cycle_length: int
    name: str
    campaign: str | None = None


@dataclass(frozen=True)
class ZaishenDay:
    day: date
    mission: ZaishenEntry
    bounty: ZaishenEntry
    vanquish: ZaishenEntry
    combat: ZaishenEntry


@dataclass(frozen=True)
class NicholasEntry:
    week: date
    item: str
    model_id: int
    location: str
    region: str
    campaign: str
    map_url: str


def _utc(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    return now.astimezone(timezone.utc)


def get_zaishen_rotation_day(now: datetime | None = None) -> date:
    """Return the Zaishen rotation date active at ``now`` (default: current UTC)."""
    return (_utc(now) - timedelta(hours=_ZAISHEN_RESET_HOURS)).date()


def get_nicholas_rotation_week(now: datetime | None = None) -> date:
    """Return the Monday whose Nicholas rotation is active at ``now``."""
    adjusted = (_utc(now) - timedelta(hours=_NICHOLAS_RESET_HOURS)).date()
    return adjusted - timedelta(days=adjusted.weekday())


@lru_cache(maxsize=1)
def _zaishen_data() -> tuple[
    date, dict[ZaishenTrack, tuple[tuple[str, str | None], ...]]
]:
    from ..enums_src import Calendar_enums as data

    mission = tuple(
        (
            str(row["name"]),
            None if row.get("campaign") is None else str(row["campaign"]),
        )
        for row in data.ZAISHEN_MISSION
    )
    return (
        data.ZAISHEN_REFERENCE_DATE,
        {
            ZaishenTrack.MISSION: mission,
            ZaishenTrack.BOUNTY: tuple(
                (str(name), None) for name in data.ZAISHEN_BOUNTY
            ),
            ZaishenTrack.VANQUISH: tuple(
                (str(name), None) for name in data.ZAISHEN_VANQUISH
            ),
            ZaishenTrack.COMBAT: tuple(
                (str(name), None) for name in data.ZAISHEN_COMBAT
            ),
        },
    )


def get_zaishen_for_day(
    track: ZaishenTrack | str,
    day: date | None = None,
) -> ZaishenEntry:
    """Resolve one Zaishen rotation for a rotation date or the current reset day."""
    selected = ZaishenTrack(track)
    rotation_day = get_zaishen_rotation_day() if day is None else day
    reference, cycles = _zaishen_data()
    entries = cycles[selected]
    if not entries:
        raise RuntimeError(f"Zaishen {selected.value} cycle is empty")

    index = (rotation_day - reference).days % len(entries)
    name, campaign = entries[index]
    return ZaishenEntry(
        track=selected,
        rotation_day=rotation_day,
        index=index,
        cycle_length=len(entries),
        name=name,
        campaign=campaign,
    )


def get_zaishen_mission(day: date | None = None) -> ZaishenEntry:
    return get_zaishen_for_day(ZaishenTrack.MISSION, day)


def get_zaishen_bounty(day: date | None = None) -> ZaishenEntry:
    return get_zaishen_for_day(ZaishenTrack.BOUNTY, day)


def get_zaishen_vanquish(day: date | None = None) -> ZaishenEntry:
    return get_zaishen_for_day(ZaishenTrack.VANQUISH, day)


def get_zaishen_combat(day: date | None = None) -> ZaishenEntry:
    return get_zaishen_for_day(ZaishenTrack.COMBAT, day)


def get_zaishen_day(day: date | None = None) -> ZaishenDay:
    """Resolve the four Zaishen rotations for one rotation date."""
    rotation_day = get_zaishen_rotation_day() if day is None else day
    return ZaishenDay(
        day=rotation_day,
        mission=get_zaishen_mission(rotation_day),
        bounty=get_zaishen_bounty(rotation_day),
        vanquish=get_zaishen_vanquish(rotation_day),
        combat=get_zaishen_combat(rotation_day),
    )


@lru_cache(maxsize=1)
def _nicholas_cycle() -> tuple[dict, ...]:
    from ..enums_src import Calendar_enums as data

    return tuple(data.NICHOLAS_CYCLE)


def get_nicholas_for_day(day: date | None = None) -> NicholasEntry:
    """Resolve the Nicholas rotation for any date or the current reset week."""
    cycle = _nicholas_cycle()
    if not cycle:
        raise RuntimeError("Nicholas cycle is empty")

    if day is None:
        week = get_nicholas_rotation_week()
    else:
        week = day - timedelta(days=day.weekday())

    first_week = cycle[0]["week"]
    if not isinstance(first_week, date):
        raise RuntimeError("Nicholas cycle has no valid first week")

    index = ((week - first_week).days // 7) % len(cycle)
    row = cycle[index]
    return NicholasEntry(
        week=week,
        item=str(row["item"]),
        model_id=int(row["model_id"]),
        location=str(row["location"]),
        region=str(row["region"]),
        campaign=str(row["campaign"]),
        map_url=str(row["map_url"]),
    )
