"""Run times and chest drops of a multibox dungeon bot: measuring, saving and the Statistics tab."""

from __future__ import annotations

import time
from collections.abc import Callable
from collections.abc import Collection
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field

import PyImGui
import PySystem

from py4gw.engine.basics.BehaviorTree import BehaviorTree
from py4gw.engine.basics.Color import Color
from py4gw.engine.basics.storage.Settings import Settings
from py4gw.engine.bot_building.botting_tree.steps import wrappers as BT
from py4gw.engine.bot_building.team.accounts import account_key
from py4gw.engine.bot_building.team.accounts import active_accounts
from py4gw.engine.bot_building.team.accounts import display_email
from py4gw.engine.game.Player import Player
from py4gw.engine.systems.global_cache import GLOBAL_CACHE
from py4gw.engine.systems.system_settings.name_obfuscation.resolve import display_account_name

SECTION = "Statistics"
NAMES_SECTION = "Character Names"
# Very old files saved counts under "local" when the email was not known yet. It is not an account.
NOT_AN_ACCOUNT = "local"

GOLD = Color(255, 210, 80, 255).to_tuple_normalized()
CYAN = Color(80, 210, 255, 255).to_tuple_normalized()
LIVE = Color(100, 180, 255, 255).to_tuple_normalized()
HEADER_COLOR = 26 | (38 << 8) | (51 << 16) | (255 << 24)
COLUMN_WIDTH = 80.0
ROW_HEIGHT = 22.0

MessageType = PySystem.Console.MessageType


@dataclass
class TrackedDrop:
    """An item to count. Saved under ``<section> Drops``, ``<section> Snapshot`` and ``<section> Run``."""

    section: str
    model_min: int
    # The last model when the item has a range of skins.
    model_max: int = 0
    label: str = ""
    # Key in the Statistics section that holds a total from before drops were saved per account.
    total_key: str = ""
    all_time: dict[str, int] = field(default_factory=dict)
    session: dict[str, int] = field(default_factory=dict)
    unassigned: int = 0

    def __post_init__(self) -> None:
        self.model_max = self.model_max or self.model_min
        self.label = self.label or self.section

    @property
    def total(self) -> int:
        return self.unassigned + sum(self.all_time.values())


@dataclass
class RunTimer:
    """The times of one part of the run. The key names are what the settings file uses."""

    label: str
    total_key: str
    best_key: str
    worst_key: str
    # Where the number of measured times is saved. Without it, the number of runs is used.
    count_key: str = ""
    # Older key names to read when the new ones are not in the file yet.
    old_keys: tuple[str, str, str] | None = None
    total: float = 0.0
    best: float = 0.0
    worst: float = 0.0
    count: int = 0
    last: float = 0.0
    started_at: float = 0.0

    @property
    def running(self) -> bool:
        return self.started_at > 0.0

    @property
    def current(self) -> float:
        return time.monotonic() - self.started_at if self.running else self.last

    def start(self) -> None:
        self.started_at = time.monotonic()
        self.last = 0.0

    def stop(self) -> None:
        if self.running:
            self.last = self.current
            self.started_at = 0.0

    def record(self) -> None:
        """Add the last measured time to the totals."""
        self.total += self.last
        self.best = min(self.best, self.last) if self.best > 0.0 else self.last
        self.worst = max(self.worst, self.last)
        self.count += 1

    def reset_totals(self) -> None:
        self.total = self.best = self.worst = self.last = 0.0
        self.count = 0

    def load(self, settings: Settings) -> None:
        old_total, old_best, old_worst = (
            (settings.get_float(SECTION, key, 0.0) for key in self.old_keys) if self.old_keys else (0.0, 0.0, 0.0)
        )
        self.total = settings.get_float(SECTION, self.total_key, old_total)
        self.best = settings.get_float(SECTION, self.best_key, old_best)
        self.worst = settings.get_float(SECTION, self.worst_key, old_worst)
        if self.count_key:
            self.count = settings.get_int(SECTION, self.count_key, 0)

    def save(self, settings: Settings) -> None:
        settings.set(SECTION, self.total_key, self.total)
        settings.set(SECTION, self.best_key, self.best)
        settings.set(SECTION, self.worst_key, self.worst)
        if self.count_key:
            settings.set(SECTION, self.count_key, self.count)


def run_timer(old_keys: tuple[str, str, str] | None = None) -> RunTimer:
    return RunTimer("Overall", "total_run_time", "fastest_run", "slowest_run", old_keys=old_keys)


def floor_timers(count: int) -> tuple[RunTimer, ...]:
    return tuple(
        RunTimer(f"Floor {n}", f"l{n}_total_time", f"l{n}_fastest", f"l{n}_slowest") for n in range(1, count + 1)
    )


class RunStatistics:
    """Use these steps in the route, in this order::

        stats.start_run()        entering floor 1
        stats.count_before()     before the chest: remember what everyone carries
        stats.start_floor(2)     entering floor 2, 3, ...
        stats.finish_run()       the dungeon is done
        stats.count_after()      after the chest: the difference is the drop
    """

    def __init__(
        self,
        bot_name: str,
        title: str,
        settings: Settings,
        *,
        floors: Sequence[RunTimer],
        drops: Sequence[TrackedDrop],
        overall: RunTimer | None = None,
        side_timers: Sequence[RunTimer] = (),
        runs_key: str = "total_runs",
        old_runs_key: str = "",
    ) -> None:
        self._bot_name = bot_name
        self._title = title
        self._settings = settings
        self._overall = overall or run_timer()
        self._floors = tuple(floors)
        self._side_timers = tuple(side_timers)
        self._drops = tuple(drops)
        self._runs_key = runs_key
        self._old_runs_key = old_runs_key
        self._names: dict[str, str] = {}
        self._runs = 0
        self._session_runs = 0
        self._run_recorded = False
        self._loaded = False
        self._confirm_reset = False

    @property
    def _timers(self) -> tuple[RunTimer, ...]:
        return (self._overall, *self._floors, *self._side_timers)

    # region Saving

    def load_once(self) -> None:
        if self._loaded:
            return
        settings = self._settings
        old_runs = settings.get_int(SECTION, self._old_runs_key, 0) if self._old_runs_key else 0
        self._runs = settings.get_int(SECTION, self._runs_key, old_runs)
        for timer in self._timers:
            timer.load(settings)
        for drop in self._drops:
            for suffix in ("Snapshot", "Run"):
                for key in self._saved_accounts(f"{drop.section} {suffix}"):
                    drop.all_time.setdefault(key, 0)
            for key in self._saved_accounts(f"{drop.section} Drops"):
                drop.all_time[key] = settings.get_int(f"{drop.section} Drops", key, 0)
            if drop.total_key:
                drop.unassigned = max(0, settings.get_int(SECTION, drop.total_key, 0) - drop.total)
        for key in self._saved_accounts(NAMES_SECTION):
            name = str(settings.get_str(NAMES_SECTION, key, "") or "").strip()
            if name:
                self._names[key] = name
        self._loaded = True

    def save(self) -> None:
        settings = self._settings
        settings.set(SECTION, self._runs_key, self._runs)
        for timer in self._timers:
            timer.save(settings)
        for drop in self._drops:
            for key, count in drop.all_time.items():
                settings.set(f"{drop.section} Drops", key, count)
            if drop.total_key:
                settings.set(SECTION, drop.total_key, drop.total)
        for key, name in self._names.items():
            settings.set(NAMES_SECTION, key, name)

    def reset(self) -> None:
        """Forget all-time and session numbers. Names and a run in progress are kept."""
        self._runs = self._session_runs = 0
        for timer in self._timers:
            timer.reset_totals()
        for drop in self._drops:
            drop.all_time = dict.fromkeys(drop.all_time, 0)
            drop.session = {}
            drop.unassigned = 0
        self.save()
        self._log("All statistics reset to zero.", MessageType.Success)

    def _saved_accounts(self, section: str) -> list[str]:
        return [key for key in self._settings.items(section) if key and key != NOT_AN_ACCOUNT]

    def _refresh_names(self) -> bool:
        before = dict(self._names)
        for account in active_accounts(include_isolated=True):
            name = str(account.AgentData.CharacterName or "").strip()
            if name:
                self._names[account_key(str(account.AccountEmail))] = name
        return before != self._names

    # endregion

    # region Steps

    def start_run(self) -> BehaviorTree:
        def _start() -> None:
            for timer in (self._overall, *self._floors):
                timer.started_at = timer.last = 0.0
            self._run_recorded = False
            self._overall.start()
            if self._floors:
                self._floors[0].start()

        return self._step("Start Run Timer", _start)

    def start_floor(self, number: int) -> BehaviorTree:
        def _start() -> None:
            floor = self._floors[number - 1]
            # A repeated step must not restart the floor's clock.
            if self._overall.running and not floor.running:
                self._floors[number - 2].stop()
                floor.start()

        return self._step(f"Start Floor {number} Timer", _start)

    def finish_run(self) -> BehaviorTree:
        def _finish() -> None:
            # After a wipe the bot can repeat this step. The run still counts once.
            if self._run_recorded:
                return
            self._run_recorded = True
            self.load_once()
            if self._overall.running:
                self._overall.stop()
                self._overall.record()
                for floor in self._floors:
                    floor.stop()
                # A run resumed halfway has no reliable floor times.
                if all(floor.last > 0.0 for floor in self._floors):
                    for floor in self._floors:
                        floor.record()
                times = " | ".join(f"{timer.label} {timer.last:.0f}s" for timer in (self._overall, *self._floors))
                self._log(f"Run complete - {times}", MessageType.Success)
            self._runs += 1
            self._session_runs += 1
            self.save()

        return self._step("Record Successful Run", _finish)

    def start_timer(self, timer: RunTimer) -> BehaviorTree:
        return self._step(f"Start {timer.label} Timer", timer.start)

    def finish_timer(self, timer: RunTimer) -> BehaviorTree:
        def _finish() -> None:
            self.load_once()
            if timer.running:
                timer.stop()
                timer.record()
                self.save()
                self._log(f"{timer.label}: {timer.last:.0f}s", MessageType.Success)

        return self._step(f"Record {timer.label} Time", _finish)

    def count_before(self) -> BehaviorTree:
        def _count() -> None:
            accounts = self._count_items("Snapshot")
            self.save()
            self._log(f"Counted the tracked items of {accounts} account(s).", MessageType.Info)

        return self._step("Count Tracked Items Before Chest", _count)

    def count_after(self, settle_ms: int = 3_000) -> BehaviorTree:
        """Wait until the other clients have shared their new bags, then add the difference as drops."""

        def _count() -> None:
            self._count_items("Run")
            for drop in self._drops:
                for key in list(drop.all_time):
                    before = self._settings.get_int(f"{drop.section} Snapshot", key, -1)
                    after = self._settings.get_int(f"{drop.section} Run", key, -1)
                    if 0 <= before < after:
                        drop.all_time[key] += after - before
                        drop.session[key] = drop.session.get(key, 0) + after - before
                        self._log(f"{self._label(key)}: {drop.label} +{after - before}", MessageType.Success)
            self.save()
            totals = " | ".join(f"{drop.label} {sum(drop.session.values())}" for drop in self._drops)
            self._log(f"Chest recorded - this session: {totals}", MessageType.Success)

        return BT.Sequence(
            name="Record Chest Drops",
            children=[BT.Wait(settle_ms), self._step("Count Tracked Items After Chest", _count)],
        )

    def _count_items(self, suffix: str) -> int:
        """Save how many of each tracked item every account carries now."""
        self.load_once()
        self._refresh_names()
        own_email = str(Player.GetAccountEmail() or "").strip()
        emails = {str(account.AccountEmail) for account in active_accounts(include_isolated=True)} | {own_email}
        emails.discard("")
        for drop in self._drops:
            section = f"{drop.section} {suffix}"
            # An account that is gone must not be compared with an old count.
            for key in self._saved_accounts(section):
                self._settings.set(section, key, -1)
            for email in emails:
                key = account_key(email)
                drop.all_time.setdefault(key, 0)
                self._settings.set(section, key, _carried(email, drop, is_self=email == own_email))
        return len(emails)

    def _step(self, name: str, action: Callable[[], None]) -> BehaviorTree:
        """Statistics never stop a run: a failure is logged and the bot goes on."""

        def _run(_node: BehaviorTree.Node) -> BehaviorTree.NodeState:
            try:
                action()
            except Exception as exc:
                self._log(f"{name} failed: {exc}", MessageType.Warning)
            return BehaviorTree.NodeState.SUCCESS

        return BehaviorTree(BehaviorTree.ActionNode(name=name, action_fn=_run, aftercast_ms=0))

    def _log(self, message: str, kind: MessageType) -> None:
        PySystem.Console.Log(self._bot_name, f"[Statistics] {message}", kind)

    # endregion

    # region Tab

    def draw(self) -> None:
        self.load_once()
        if self._refresh_names():
            self.save()

        PyImGui.text_colored(f"{self._title} Statistics", GOLD)
        PyImGui.separator()
        labels = [drop.label for drop in self._drops]
        _table("Session Overview", ("Runs", *labels), [self._overview(self._session_runs, session=True)])
        _table("Total Overview", ("Runs", *labels), [self._overview(self._runs, session=False)])
        self._draw_timings()
        self._draw_reset()
        for drop in self._drops:
            self._draw_drop(drop)

    def _overview(self, runs: int, *, session: bool) -> tuple[str, ...]:
        counts = [sum(drop.session.values()) if session else drop.total for drop in self._drops]
        return (str(runs), *(f"{count} ({_drop_rate(count, runs)})" for count in counts))

    def _draw_timings(self) -> None:
        rows: list[tuple[str, ...]] = []
        for timer in self._timers:
            count = timer.count if timer.count_key else self._runs
            average = timer.total / count if count else 0.0
            rows.append((timer.label, *(_clock(value) for value in (timer.current, average, timer.best, timer.worst))))
        live = {(row, 1) for row, timer in enumerate(self._timers) if timer.running}
        _table("Run Timings", ("Floor", "Current", "Avg", "Best", "Worst"), rows, highlight=live, color=LIVE)

    def _draw_drop(self, drop: TrackedDrop) -> None:
        def _row(name: str, session: int, total: int) -> tuple[str, ...]:
            return name, str(session), str(total), _drop_rate(total, self._runs)

        keys = sorted(set(drop.session) | set(drop.all_time))
        rows = [_row(self._label(key), drop.session.get(key, 0), drop.all_time.get(key, 0)) for key in keys]
        rows.append(_row("Total", sum(drop.session.values()), drop.total))
        _table(
            f"{drop.label} Drops",
            ("Account", "Session", "All Time", "Drop Rate"),
            rows,
            highlight={(len(rows) - 1, column) for column in range(4)},
            color=GOLD,
        )

    def _draw_reset(self) -> None:
        PyImGui.spacing()
        if not self._confirm_reset:
            if PyImGui.button("Reset Statistics"):
                self._confirm_reset = True
            return
        PyImGui.text_colored("Reset all runs, drops and timings?", GOLD)
        if PyImGui.button("Confirm Reset"):
            self.reset()
            self._confirm_reset = False
        PyImGui.same_line(0.0, 8.0)
        if PyImGui.button("Cancel"):
            self._confirm_reset = False

    def _label(self, key: str) -> str:
        return display_account_name(self._names.get(key), display_email(key))

    # endregion


def _carried(email: str, drop: TrackedDrop, *, is_self: bool) -> int:
    """How many of this item the account carries, or -1 when that is unknown."""
    if is_self:
        models = range(drop.model_min, drop.model_max + 1)
        return sum(int(GLOBAL_CACHE.Inventory.GetModelCount(model_id)) for model_id in models)
    entries = GLOBAL_CACHE.ShMem.GetAccountInventoryEntries(email)
    if not entries:
        # Nobody runs with truly empty bags: this client has not shared its inventory yet.
        return -1
    return sum(quantity for _bag, _slot, model_id, quantity in entries if drop.model_min <= model_id <= drop.model_max)


def _drop_rate(drops: int, runs: int) -> str:
    return f"{drops / runs * 100.0:.1f}%" if drops > 0 and runs > 0 else "-"


def _clock(seconds: float) -> str:
    if seconds <= 0.0:
        return "--:--"
    minutes, rest = divmod(int(seconds), 60)
    return f"{minutes:02d}:{rest:02d}"


def _table(
    title: str,
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    highlight: Collection[tuple[int, int]] = (),
    color: tuple[float, float, float, float] = GOLD,
) -> None:
    """Draw one titled table. ``highlight`` holds the (row, column) cells to colour."""
    PyImGui.spacing()
    PyImGui.text_colored(title, CYAN)
    flags = (
        PyImGui.TableFlags.Borders
        | PyImGui.TableFlags.RowBg
        | PyImGui.TableFlags.SizingFixedFit
        | PyImGui.TableFlags.NoHostExtendX
    )
    if not PyImGui.begin_table(f"##dungeon_{title}", len(header), flags):
        return
    for label in header:
        PyImGui.table_setup_column(label, PyImGui.TableColumnFlags.WidthFixed, 0.0 if label == "Account" else COLUMN_WIDTH)
    PyImGui.table_next_row(0, ROW_HEIGHT)
    PyImGui.table_set_bg_color(2, HEADER_COLOR, -1)
    for column, label in enumerate(header):
        PyImGui.table_set_column_index(column)
        PyImGui.text(label)
    for row, values in enumerate(rows):
        PyImGui.table_next_row(0, ROW_HEIGHT)
        for column, value in enumerate(values):
            PyImGui.table_set_column_index(column)
            if (row, column) in highlight:
                PyImGui.text_colored(value, color)
            else:
                PyImGui.text(value)
    PyImGui.end_table()
