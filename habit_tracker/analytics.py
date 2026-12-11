"""Functional analytics for habits.

Every function in this module is *pure*: it only reads the habits it is
given, never changes them, never touches the database and returns a new
value. Time-dependent functions take the current time as an argument
(``as_of``) instead of reading the clock silently, which makes them easy to
test.

The functions are built from small pieces (``map``, ``filter``,
``itertools``, lambdas, comprehensions) instead of loops with mutable state.
"""
from __future__ import annotations

from calendar import monthrange
from collections import Counter
from datetime import date, datetime, time, timedelta
from functools import reduce
from itertools import count, groupby, takewhile
from typing import Iterable, List, Optional, Tuple

from .models import Habit, Periodicity

# Length of one period in days.
_PERIOD_DAYS = {Periodicity.DAILY: 1, Periodicity.WEEKLY: 7}


# ---------------------------------------------------------------- listing
def all_habits(habits: Iterable[Habit]) -> List[Habit]:
    """Return all habits, sorted alphabetically by task."""
    return sorted(habits, key=lambda habit: habit.task.lower())


def by_periodicity(
    habits: Iterable[Habit], periodicity: Periodicity
) -> List[Habit]:
    """Return only the habits with the given periodicity, sorted by task."""
    return all_habits(filter(lambda h: h.periodicity is periodicity, habits))


# ---------------------------------------------------------------- streaks
def run_lengths(keys: Iterable[int]) -> List[int]:
    """Return the lengths of all runs of consecutive integers in ``keys``.

    Duplicates and order do not matter. Example: ``{1, 2, 3, 7, 8}`` has two
    runs, ``[3, 2]``.

    The trick: after sorting, ``value - position`` is the same number for
    every member of one run, so grouping by it splits the numbers into runs.
    """
    ordered = sorted(set(keys))
    runs = groupby(enumerate(ordered), key=lambda pair: pair[1] - pair[0])
    return [sum(1 for _ in run) for _, run in runs]


def streak_lengths(habit: Habit) -> List[int]:
    """Return the length of every streak the habit has ever had."""
    return run_lengths(habit.period_keys())


def longest_streak(habit: Habit) -> int:
    """Return the longest streak of the habit (0 if never completed).

    A streak is the number of consecutive periods (days or weeks, depending
    on the periodicity) in which the habit was completed at least once.
    """
    return max(streak_lengths(habit), default=0)


def longest_streak_all(
    habits: Iterable[Habit],
) -> Optional[Tuple[Habit, int]]:
    """Return the habit with the longest streak and that streak's length.

    Returns:
        A ``(habit, length)`` pair, or ``None`` if there are no habits. If
        several habits are tied, the first one is returned.
    """
    ranked = map(lambda habit: (habit, longest_streak(habit)), habits)
    # Fold the pairs into the best one; ">" keeps the first habit on a tie.
    return reduce(
        lambda best, pair: pair if best is None or pair[1] > best[1] else best,
        ranked,
        None,
    )


def current_streak(habit: Habit, as_of: Optional[datetime] = None) -> int:
    """Return the streak that is still running at ``as_of``.

    The streak is alive if the habit was completed in the current period, or
    in the previous one (the current period is not over yet, so it is not
    counted as broken). Otherwise the streak is 0.

    Args:
        habit: The habit to inspect.
        as_of: The moment to look from. Defaults to now.
    """
    as_of = as_of if as_of is not None else datetime.now()
    done = habit.period_keys()
    this_period = habit.periodicity.period_key(as_of)
    newest = this_period if this_period in done else this_period - 1
    going_back = takewhile(lambda key: key in done, count(newest, -1))
    return sum(1 for _ in going_back)


# ----------------------------------------------------------------- misses
def _period_starts(periodicity: Periodicity, start: date, end: date) -> List[date]:
    """Return the first day of every period that begins within [start, end]."""
    days = (start + timedelta(days=n) for n in range((end - start).days + 1))
    if periodicity is Periodicity.DAILY:
        return list(days)
    return list(filter(lambda day: day.weekday() == 0, days))  # Mondays


def missed_periods(
    habit: Habit,
    start: date,
    end: date,
    as_of: Optional[date] = None,
) -> int:
    """Count the periods in which the habit was *not* completed.

    A period belongs to the range if it *begins* between ``start`` and
    ``end`` (a week begins on its Monday). A period is only counted if

    * it is already over at ``as_of`` (an unfinished day or week is not a
      failure yet), and
    * it is not before the period in which the habit was created.

    Args:
        habit: The habit to inspect.
        start: First day of the range.
        end: Last day of the range.
        as_of: Today's date. Defaults to the current date.
    """
    as_of = as_of if as_of is not None else date.today()
    periodicity = habit.periodicity
    last_day_offset = timedelta(days=_PERIOD_DAYS[periodicity] - 1)

    def key_of(day: date) -> int:
        """Period number of the period that starts on ``day``."""
        return periodicity.period_key(datetime.combine(day, time.min))

    done = habit.period_keys()
    first_key = periodicity.period_key(habit.created_at)
    countable = filter(
        lambda day: day + last_day_offset < as_of and key_of(day) >= first_key,
        _period_starts(periodicity, start, end),
    )
    return sum(1 for day in countable if key_of(day) not in done)


def missed_counts(
    habits: Iterable[Habit],
    start: date,
    end: date,
    as_of: Optional[date] = None,
) -> "Counter[Habit]":
    """Count the missed periods of every habit in the range.

    Returns:
        A :class:`collections.Counter` that maps each habit to the number of
        periods it missed between ``start`` and ``end`` (see
        :func:`missed_periods` for what counts as missed).
    """
    return Counter({habit: missed_periods(habit, start, end, as_of) for habit in habits})


def struggled_most(
    habits: Iterable[Habit],
    year: int,
    month: int,
    as_of: Optional[date] = None,
) -> Optional[Tuple[Habit, int]]:
    """Return the habit that was missed most often in the given month.

    Args:
        habits: The habits to compare.
        year: The year, e.g. ``2026``.
        month: The month, 1 to 12.
        as_of: Today's date. Defaults to the current date.

    Returns:
        A ``(habit, missed_periods)`` pair, or ``None`` if no habit missed
        a single period (or there are no habits). Ties go to the first habit.

    Raises:
        ValueError: If ``month`` is not between 1 and 12.
    """
    if not 1 <= month <= 12:
        raise ValueError(f"Month must be between 1 and 12, got {month}.")
    first_day = date(year, month, 1)
    last_day = date(year, month, monthrange(year, month)[1])
    worst = missed_counts(habits, first_day, last_day, as_of).most_common(1)
    return worst[0] if worst and worst[0][1] > 0 else None
