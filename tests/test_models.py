"""Unit tests for habit_tracker.models (Periodicity and Habit)."""
from datetime import datetime, timedelta

import pytest

from habit_tracker.exceptions import (
    InvalidCompletionError,
    InvalidHabitError,
    InvalidPeriodicityError,
)
from habit_tracker.models import Habit, Periodicity

CREATED = datetime(2026, 1, 1, 0, 0)


# --------------------------------------------------------------------------
# Periodicity.from_string
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text, expected",
    [
        ("daily", Periodicity.DAILY),
        ("WEEKLY", Periodicity.WEEKLY),
        ("  Daily  ", Periodicity.DAILY),
    ],
)
def test_from_string_accepts_any_capitalisation_and_spaces(text, expected):
    assert Periodicity.from_string(text) is expected


@pytest.mark.parametrize("bad", ["monthly", "", "every day", None, 5])
def test_from_string_rejects_unknown_values(bad):
    with pytest.raises(InvalidPeriodicityError):
        Periodicity.from_string(bad)


# --------------------------------------------------------------------------
# Periodicity.period_key
# --------------------------------------------------------------------------
def test_daily_key_is_the_same_within_one_day():
    morning = datetime(2026, 3, 10, 0, 0)
    night = datetime(2026, 3, 10, 23, 59)
    assert Periodicity.DAILY.period_key(morning) == Periodicity.DAILY.period_key(night)


def test_daily_keys_of_neighbouring_days_differ_by_one():
    key = Periodicity.DAILY.period_key
    assert key(datetime(2026, 3, 11)) - key(datetime(2026, 3, 10)) == 1


def test_daily_keys_are_consecutive_across_month_and_year_boundaries():
    key = Periodicity.DAILY.period_key
    assert key(datetime(2026, 2, 1)) - key(datetime(2026, 1, 31)) == 1
    assert key(datetime(2027, 1, 1)) - key(datetime(2026, 12, 31)) == 1


def test_weekly_key_is_the_same_from_monday_to_sunday():
    key = Periodicity.WEEKLY.period_key
    monday = datetime(2026, 3, 9)
    sunday = datetime(2026, 3, 15, 23, 59)
    assert monday.weekday() == 0 and sunday.weekday() == 6
    assert key(monday) == key(sunday)


def test_weekly_key_changes_on_monday():
    key = Periodicity.WEEKLY.period_key
    sunday = datetime(2026, 3, 15, 23, 59)
    next_monday = datetime(2026, 3, 16, 0, 0)
    assert key(next_monday) - key(sunday) == 1


def test_weekly_keys_are_consecutive_across_the_year_boundary():
    key = Periodicity.WEEKLY.period_key
    last_monday_2026 = datetime(2026, 12, 28)
    first_monday_2027 = datetime(2027, 1, 4)
    assert last_monday_2026.weekday() == 0 and first_monday_2027.weekday() == 0
    assert key(first_monday_2027) - key(last_monday_2026) == 1


# --------------------------------------------------------------------------
# Habit creation
# --------------------------------------------------------------------------
def test_new_habit_stores_its_data():
    habit = Habit("Brush teeth", Periodicity.DAILY, created_at=CREATED)
    assert habit.task == "Brush teeth"
    assert habit.periodicity is Periodicity.DAILY
    assert habit.created_at == CREATED
    assert habit.completions == ()


def test_periodicity_can_be_given_as_text():
    assert Habit("Call family", "Weekly").periodicity is Periodicity.WEEKLY


def test_created_at_defaults_to_now():
    before = datetime.now()
    habit = Habit("Read", "daily")
    assert before <= habit.created_at <= datetime.now()


def test_task_is_stripped():
    assert Habit("  Read  ", "daily").task == "Read"


@pytest.mark.parametrize("bad_task", ["", "   ", None])
def test_empty_task_is_rejected(bad_task):
    with pytest.raises(InvalidHabitError):
        Habit(bad_task, "daily")


def test_unknown_periodicity_is_rejected():
    with pytest.raises(InvalidPeriodicityError):
        Habit("Read", "monthly")


def test_given_completions_are_stored_sorted():
    later, earlier = datetime(2026, 1, 5, 9), datetime(2026, 1, 2, 9)
    habit = Habit("Read", "daily", created_at=CREATED, completions=[later, earlier])
    assert habit.completions == (earlier, later)


# --------------------------------------------------------------------------
# Habit.check_off
# --------------------------------------------------------------------------
def test_check_off_records_the_given_time():
    habit = Habit("Read", "daily", created_at=CREATED)
    when = datetime(2026, 1, 3, 20, 15)
    assert habit.check_off(when) == when
    assert habit.completions == (when,)


def test_check_off_defaults_to_now():
    habit = Habit("Read", "daily", created_at=CREATED)
    before = datetime.now()
    recorded = habit.check_off()
    assert before <= recorded <= datetime.now()
    assert habit.completions == (recorded,)


def test_check_off_keeps_completions_sorted_even_when_backdated():
    habit = Habit("Read", "daily", created_at=CREATED)
    habit.check_off(datetime(2026, 1, 10))
    habit.check_off(datetime(2026, 1, 4))
    habit.check_off(datetime(2026, 1, 7))
    assert list(habit.completions) == sorted(habit.completions)
    assert len(habit.completions) == 3


def test_check_off_before_creation_is_rejected():
    habit = Habit("Read", "daily", created_at=datetime(2026, 3, 1))
    with pytest.raises(InvalidCompletionError):
        habit.check_off(datetime(2026, 2, 28))
    assert habit.completions == ()


def test_check_off_in_the_future_is_rejected():
    habit = Habit("Read", "daily", created_at=CREATED)
    with pytest.raises(InvalidCompletionError):
        habit.check_off(datetime.now() + timedelta(days=1))
    assert habit.completions == ()


def test_completions_cannot_be_changed_from_outside():
    habit = Habit("Read", "daily", created_at=CREATED)
    habit.check_off(datetime(2026, 1, 2))
    assert isinstance(habit.completions, tuple)
    with pytest.raises(AttributeError):
        habit.completions = ()  # read-only property


# --------------------------------------------------------------------------
# Habit.period_keys
# --------------------------------------------------------------------------
def test_period_keys_count_several_completions_in_one_period_once():
    habit = Habit("Read", "daily", created_at=CREATED)
    habit.check_off(datetime(2026, 1, 2, 8))
    habit.check_off(datetime(2026, 1, 2, 21))
    habit.check_off(datetime(2026, 1, 3, 9))
    assert len(habit.period_keys()) == 2


def test_weekly_period_keys_group_days_of_the_same_week():
    habit = Habit("Clean room", "weekly", created_at=CREATED)
    habit.check_off(datetime(2026, 1, 5))   # Monday
    habit.check_off(datetime(2026, 1, 11))  # Sunday of the same week
    habit.check_off(datetime(2026, 1, 12))  # Monday of the next week
    assert len(habit.period_keys()) == 2


def test_period_keys_of_a_habit_without_completions_is_empty():
    assert Habit("Read", "daily").period_keys() == frozenset()


# --------------------------------------------------------------------------
# Text representation
# --------------------------------------------------------------------------
def test_str_shows_task_and_periodicity():
    assert str(Habit("Brush teeth", "daily")) == "Brush teeth (daily)"
