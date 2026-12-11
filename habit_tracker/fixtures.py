"""The five predefined habits and four weeks of example data.

The data is built relative to a reference day (normally today), so the
example always looks recent: it covers the four complete Monday-to-Sunday
weeks before the week of the reference day. Every habit has deliberate gaps,
so streaks, broken streaks and "struggled most" all have something to show.

Gap design (``slot`` = day 0..27 for daily habits, week 0..3 for weekly ones):

=====================  ========  =====================================  ========
Habit                  Period    Missed slots                           Longest
=====================  ========  =====================================  ========
Brush teeth            daily     9, 10                                  17
Drink 2 litres...      daily     3, 4, 5, 13, 20, 21                    7
Read 20 pages          daily     1-4, 8-10, 15-18, 22-25                4
Clean the room         weekly    2                                      2
Call family            weekly    (none)                                 4
=====================  ========  =====================================  ========
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import FrozenSet, List, NamedTuple, Optional

from .exceptions import DuplicateHabitError
from .models import Habit, Periodicity

EXAMPLE_WEEKS = 4
EXAMPLE_DAYS = EXAMPLE_WEEKS * 7


class _Spec(NamedTuple):
    """Recipe for one predefined habit."""

    task: str
    periodicity: Periodicity
    at: time  # time of day the habit is usually completed
    skipped: FrozenSet[int]  # slots (days or weeks) that were missed
    weekday_offset: int = 0  # weekly habits only: 0 = Monday ... 6 = Sunday


PREDEFINED_SPECS = (
    _Spec("Brush teeth", Periodicity.DAILY, time(7, 30), frozenset({9, 10})),
    _Spec(
        "Drink 2 litres of water",
        Periodicity.DAILY,
        time(20, 0),
        frozenset({3, 4, 5, 13, 20, 21}),
    ),
    _Spec(
        "Read 20 pages",
        Periodicity.DAILY,
        time(21, 30),
        frozenset({1, 2, 3, 4, 8, 9, 10, 15, 16, 17, 18, 22, 23, 24, 25}),
    ),
    _Spec("Clean the room", Periodicity.WEEKLY, time(10, 0), frozenset({2}), 5),
    _Spec("Call family", Periodicity.WEEKLY, time(18, 0), frozenset(), 6),
)


def example_start(today: Optional[date] = None) -> date:
    """Return the Monday on which the four weeks of example data begin."""
    today = today if today is not None else date.today()
    this_monday = today - timedelta(days=today.weekday())
    return this_monday - timedelta(weeks=EXAMPLE_WEEKS)


def _completions(spec: _Spec, start: date) -> List[datetime]:
    """Build the completion timestamps described by one spec."""
    daily = spec.periodicity is Periodicity.DAILY
    slots = range(EXAMPLE_DAYS if daily else EXAMPLE_WEEKS)
    step = 1 if daily else 7
    return [
        datetime.combine(
            start + timedelta(days=step * slot + spec.weekday_offset), spec.at
        )
        for slot in slots
        if slot not in spec.skipped
    ]


def seed_example_habits(repository, today: Optional[date] = None) -> int:
    """Store the predefined habits in a repository.

    Habits that already exist (same task name) are left untouched, so
    seeding twice is harmless.

    Args:
        repository: A :class:`~habit_tracker.repository.HabitRepository`.
        today: Reference day, see :func:`build_example_habits`.

    Returns:
        How many habits were newly added.
    """
    added = 0
    for habit in build_example_habits(today):
        try:
            repository.add(habit)
            added += 1
        except DuplicateHabitError:
            pass
    return added


def build_example_habits(today: Optional[date] = None) -> List[Habit]:
    """Create the five predefined habits with four weeks of example data.

    Args:
        today: Reference day. The data covers the four full weeks before the
            week that contains this day. Defaults to the current date.

    Returns:
        Five new :class:`Habit` objects (three daily, two weekly), all
        created at the start of the example period.
    """
    start = example_start(today)
    created_at = datetime.combine(start, time.min)
    return [
        Habit(spec.task, spec.periodicity, created_at, _completions(spec, start))
        for spec in PREDEFINED_SPECS
    ]
