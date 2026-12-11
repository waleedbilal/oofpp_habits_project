"""Tests for the predefined habits and their example data."""
from datetime import date, datetime

import pytest

from habit_tracker.fixtures import (
    EXAMPLE_DAYS,
    build_example_habits,
    example_start,
)
from habit_tracker.models import Periodicity

# A Monday. The example data then covers Mon 26 Oct - Sun 22 Nov 2026.
ANCHOR = date(2026, 11, 23)


@pytest.fixture
def habits():
    return build_example_habits(ANCHOR)


def test_five_habits_three_daily_two_weekly(habits):
    assert len(habits) == 5
    daily = [h for h in habits if h.periodicity is Periodicity.DAILY]
    weekly = [h for h in habits if h.periodicity is Periodicity.WEEKLY]
    assert len(daily) == 3
    assert len(weekly) == 2


def test_task_names(habits):
    assert [h.task for h in habits] == [
        "Brush teeth",
        "Drink 2 litres of water",
        "Read 20 pages",
        "Clean the room",
        "Call family",
    ]


def test_number_of_completions(habits):
    counts = {h.task: len(h.completions) for h in habits}
    assert counts == {
        "Brush teeth": EXAMPLE_DAYS - 2,
        "Drink 2 litres of water": EXAMPLE_DAYS - 6,
        "Read 20 pages": EXAMPLE_DAYS - 15,
        "Clean the room": 3,
        "Call family": 4,
    }


@pytest.mark.parametrize(
    "today",
    [date(2026, 11, 23), date(2026, 12, 2), date(2026, 12, 6), date(2027, 1, 1)],
)
def test_example_period_is_four_full_weeks_before_this_week(today):
    start = example_start(today)
    assert start.weekday() == 0  # a Monday
    this_monday = date.fromordinal(today.toordinal() - today.weekday())
    assert (this_monday - start).days == 28


def test_data_starts_on_the_anchor_monday_and_ends_on_sunday(habits):
    brush = habits[0]
    assert brush.completions[0].date() == date(2026, 10, 26)
    assert brush.completions[-1].date() == date(2026, 11, 22)


def test_weekly_habits_are_completed_on_fixed_weekdays(habits):
    clean, call = habits[3], habits[4]
    assert {c.weekday() for c in clean.completions} == {5}  # Saturday
    assert {c.weekday() for c in call.completions} == {6}  # Sunday


def test_all_completions_lie_in_the_past(habits):
    assert all(c < datetime.now() for h in habits for c in h.completions)


def test_no_completion_before_creation(habits):
    assert all(c >= h.created_at for h in habits for c in h.completions)


def test_default_reference_day_is_today():
    habits = build_example_habits()
    assert len(habits) == 5
    assert habits[0].created_at.date() == example_start()
