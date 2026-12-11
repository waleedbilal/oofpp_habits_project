"""Tests for the functional analytics module."""
from collections import Counter
from datetime import date, datetime

import pytest

from habit_tracker.analytics import (
    all_habits,
    by_periodicity,
    current_streak,
    longest_streak,
    longest_streak_all,
    missed_counts,
    missed_periods,
    run_lengths,
    streak_lengths,
    struggled_most,
)
from habit_tracker.fixtures import build_example_habits
from habit_tracker.models import Habit, Periodicity

# A Monday: example data covers Mon 26 Oct - Sun 22 Nov 2026.
ANCHOR = date(2026, 11, 23)
CREATED = datetime(2026, 1, 1)


@pytest.fixture
def habits():
    return build_example_habits(ANCHOR)


@pytest.fixture
def by_task(habits):
    return {h.task: h for h in habits}


def daily(*days):
    """A daily habit completed on the given (month, day) pairs of 2026."""
    return Habit(
        "Test", "daily", CREATED, [datetime(2026, m, d, 9) for m, d in days]
    )


# ------------------------------------------------------------ run_lengths
def test_run_lengths_empty():
    assert run_lengths([]) == []


def test_run_lengths_single_value():
    assert run_lengths([5]) == [1]


def test_run_lengths_splits_at_gaps():
    assert run_lengths([1, 2, 3, 7, 8]) == [3, 2]


def test_run_lengths_ignores_order_and_duplicates():
    assert run_lengths([8, 1, 3, 2, 7, 2, 1]) == [3, 2]


def test_run_lengths_all_separate():
    assert run_lengths([1, 3, 5]) == [1, 1, 1]


# -------------------------------------------------------------- listing
def test_all_habits_sorted_alphabetically(habits):
    assert [h.task for h in all_habits(habits)] == [
        "Brush teeth",
        "Call family",
        "Clean the room",
        "Drink 2 litres of water",
        "Read 20 pages",
    ]


def test_all_habits_empty():
    assert all_habits([]) == []


def test_by_periodicity_daily(habits):
    result = by_periodicity(habits, Periodicity.DAILY)
    assert [h.task for h in result] == [
        "Brush teeth",
        "Drink 2 litres of water",
        "Read 20 pages",
    ]


def test_by_periodicity_weekly(habits):
    result = by_periodicity(habits, Periodicity.WEEKLY)
    assert [h.task for h in result] == ["Call family", "Clean the room"]


def test_by_periodicity_no_match():
    assert by_periodicity([daily((1, 1))], Periodicity.WEEKLY) == []


# -------------------------------------------------------------- streaks
@pytest.mark.parametrize(
    "task, expected",
    [
        ("Brush teeth", 17),
        ("Drink 2 litres of water", 7),
        ("Read 20 pages", 4),
        ("Clean the room", 2),
        ("Call family", 4),
    ],
)
def test_longest_streak_of_example_habits(by_task, task, expected):
    assert longest_streak(by_task[task]) == expected


def test_streak_lengths_in_order(by_task):
    assert streak_lengths(by_task["Brush teeth"]) == [9, 17]
    assert streak_lengths(by_task["Drink 2 litres of water"]) == [3, 7, 6, 6]
    assert streak_lengths(by_task["Clean the room"]) == [2, 1]


def test_longest_streak_without_completions_is_zero():
    assert longest_streak(Habit("Empty", "daily", CREATED)) == 0


def test_two_check_offs_on_one_day_count_once():
    habit = Habit(
        "Twice",
        "daily",
        CREATED,
        [datetime(2026, 3, 1, 8), datetime(2026, 3, 1, 20), datetime(2026, 3, 2, 8)],
    )
    assert longest_streak(habit) == 2


def test_streak_continues_across_month_end():
    habit = daily((1, 30), (1, 31), (2, 1), (2, 2))
    assert longest_streak(habit) == 4


def test_streak_continues_across_year_end():
    habit = Habit(
        "New year",
        "daily",
        datetime(2025, 1, 1),
        [datetime(2025, 12, 31, 9), datetime(2026, 1, 1, 9)],
    )
    assert longest_streak(habit) == 2


def test_weekly_streak_across_year_end():
    # Mon 22 Dec 2025, Mon 29 Dec 2025 and Mon 5 Jan 2026 are consecutive weeks.
    habit = Habit(
        "Weekly",
        "weekly",
        datetime(2025, 1, 1),
        [datetime(2025, 12, 22, 9), datetime(2025, 12, 29, 9), datetime(2026, 1, 5, 9)],
    )
    assert longest_streak(habit) == 3


def test_weekly_streak_two_checkoffs_in_one_week_count_once():
    habit = Habit(
        "Weekly",
        "weekly",
        CREATED,
        [datetime(2026, 3, 2, 9), datetime(2026, 3, 6, 9), datetime(2026, 3, 9, 9)],
    )
    assert longest_streak(habit) == 2


def test_weekly_streak_sunday_and_monday_are_different_weeks():
    habit = Habit(
        "Weekly",
        "weekly",
        CREATED,
        [datetime(2026, 3, 8, 9), datetime(2026, 3, 9, 9)],  # Sun, Mon
    )
    assert longest_streak(habit) == 2


# ----------------------------------------------------- longest_streak_all
def test_longest_streak_all(habits):
    habit, length = longest_streak_all(habits)
    assert habit.task == "Brush teeth"
    assert length == 17


def test_longest_streak_all_without_habits_is_none():
    assert longest_streak_all([]) is None


def test_longest_streak_all_tie_returns_first():
    first = Habit("First", "daily", CREATED, [datetime(2026, 3, 1, 9)])
    second = Habit("Second", "daily", CREATED, [datetime(2026, 3, 5, 9)])
    assert longest_streak_all([first, second]) == (first, 1)


# -------------------------------------------------------- current_streak
def test_current_streak_still_alive_when_today_not_done_yet(by_task):
    now = datetime(2026, 11, 23, 12, 0)  # Monday, nothing done yet today
    assert current_streak(by_task["Brush teeth"], now) == 17
    assert current_streak(by_task["Drink 2 litres of water"], now) == 6
    assert current_streak(by_task["Read 20 pages"], now) == 2
    assert current_streak(by_task["Clean the room"], now) == 1
    assert current_streak(by_task["Call family"], now) == 4


def test_current_streak_counts_today_when_done():
    habit = daily((3, 1), (3, 2), (3, 3))
    assert current_streak(habit, datetime(2026, 3, 3, 23, 0)) == 3


def test_current_streak_is_zero_after_a_missed_period(by_task):
    assert current_streak(by_task["Brush teeth"], datetime(2026, 12, 6)) == 0


def test_current_streak_without_completions_is_zero():
    assert current_streak(Habit("Empty", "daily", CREATED), datetime(2026, 3, 1)) == 0


# ------------------------------------------------------ missed_periods
def test_missed_periods_whole_example_period(by_task):
    start, end = date(2026, 10, 26), date(2026, 11, 22)
    assert missed_periods(by_task["Brush teeth"], start, end, ANCHOR) == 2
    assert missed_periods(by_task["Drink 2 litres of water"], start, end, ANCHOR) == 6
    assert missed_periods(by_task["Read 20 pages"], start, end, ANCHOR) == 15
    assert missed_periods(by_task["Clean the room"], start, end, ANCHOR) == 1
    assert missed_periods(by_task["Call family"], start, end, ANCHOR) == 0


def test_missed_periods_ignores_days_before_creation():
    habit = Habit("New", "daily", datetime(2026, 3, 10), [datetime(2026, 3, 10, 9)])
    assert missed_periods(habit, date(2026, 3, 1), date(2026, 3, 12), date(2026, 3, 20)) == 2


def test_missed_periods_does_not_count_unfinished_period():
    habit = daily((3, 1))
    # today is 4 March: 2 and 3 March were missed, 4 March is not over yet
    assert missed_periods(habit, date(2026, 3, 1), date(2026, 3, 31), date(2026, 3, 4)) == 2


def test_missed_week_is_only_counted_after_it_is_over():
    habit = Habit("W", "weekly", datetime(2026, 3, 2), [])
    # week of Mon 2 Mar ends Sun 8 Mar
    assert missed_periods(habit, date(2026, 3, 1), date(2026, 3, 31), date(2026, 3, 8)) == 0
    assert missed_periods(habit, date(2026, 3, 1), date(2026, 3, 31), date(2026, 3, 9)) == 1


def test_missed_periods_does_not_change_the_habit(by_task):
    habit = by_task["Brush teeth"]
    before = habit.completions
    missed_periods(habit, date(2026, 10, 26), date(2026, 11, 22), ANCHOR)
    assert habit.completions == before


# ----------------------------------------------------- struggled_most
def test_struggled_most_in_november(habits):
    habit, missed = struggled_most(habits, 2026, 11, ANCHOR)
    assert habit.task == "Read 20 pages"
    assert missed == 11


def test_struggled_most_in_october_only_counts_tracked_days(habits):
    habit, missed = struggled_most(habits, 2026, 10, ANCHOR)
    assert habit.task == "Read 20 pages"
    assert missed == 4  # 27-30 October; creation was 26 October


def test_struggled_most_before_any_habit_existed_is_none(habits):
    assert struggled_most(habits, 2026, 9, ANCHOR) is None


def test_struggled_most_without_habits_is_none():
    assert struggled_most([], 2026, 11, ANCHOR) is None


def test_struggled_most_when_nothing_was_missed_is_none():
    perfect = daily((3, 1), (3, 2), (3, 3))
    assert struggled_most([perfect], 2026, 3, date(2026, 3, 4)) is None


def test_struggled_most_picks_the_habit_with_most_misses():
    often = daily((3, 1))
    rarely = daily((3, 1), (3, 2), (3, 3))
    habit, missed = struggled_most([rarely, often], 2026, 3, date(2026, 3, 4))
    assert habit is often
    assert missed == 2


@pytest.mark.parametrize("month", [0, 13, -1])
def test_struggled_most_rejects_invalid_month(habits, month):
    with pytest.raises(ValueError):
        struggled_most(habits, 2026, month, ANCHOR)


def test_functions_do_not_modify_their_input(habits):
    snapshot = [(h.task, h.completions) for h in habits]
    all_habits(habits)
    by_periodicity(habits, Periodicity.DAILY)
    longest_streak_all(habits)
    struggled_most(habits, 2026, 11, ANCHOR)
    assert [(h.task, h.completions) for h in habits] == snapshot


# --------------------------------------------------------- missed_counts
def test_missed_counts_is_a_counter_with_every_habit(habits):
    counts = missed_counts(habits, date(2026, 10, 26), date(2026, 11, 22), ANCHOR)
    assert isinstance(counts, Counter)
    assert len(counts) == 5


def test_missed_counts_of_example_habits(habits):
    counts = missed_counts(habits, date(2026, 10, 26), date(2026, 11, 22), ANCHOR)
    assert {h.task: n for h, n in counts.items()} == {
        "Brush teeth": 2,
        "Drink 2 litres of water": 6,
        "Read 20 pages": 15,
        "Clean the room": 1,
        "Call family": 0,
    }


def test_missed_counts_keeps_habits_with_the_same_name_apart():
    first, second = daily((3, 1)), daily((3, 1), (3, 2))
    counts = missed_counts([first, second], date(2026, 3, 1), date(2026, 3, 31), date(2026, 3, 4))
    assert counts[first] == 2 and counts[second] == 1


def test_missed_counts_without_habits_is_empty():
    assert missed_counts([], date(2026, 3, 1), date(2026, 3, 31), date(2026, 3, 4)) == Counter()


def test_struggled_most_tie_goes_to_the_first_habit():
    first, second = daily((3, 1)), daily((3, 1))
    assert struggled_most([first, second], 2026, 3, date(2026, 3, 4)) == (first, 2)


def test_longest_streak_all_when_nobody_has_checked_off():
    first = Habit("A", "daily", CREATED)
    second = Habit("B", "weekly", CREATED)
    assert longest_streak_all([first, second]) == (first, 0)
