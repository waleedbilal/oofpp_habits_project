"""Tests for the SQLite repository (in-memory databases, plus one real file)."""
import sqlite3
from datetime import date, datetime, timedelta

import pytest

from habit_tracker.exceptions import (
    DuplicateHabitError,
    HabitNotFoundError,
    InvalidCompletionError,
)
from habit_tracker.fixtures import seed_example_habits
from habit_tracker.models import Habit, Periodicity
from habit_tracker.repository import HabitRepository

CREATED = datetime(2026, 1, 1, 8, 0, 0)


@pytest.fixture
def repo():
    repository = HabitRepository(":memory:")
    yield repository
    repository.close()


def count_rows(repo, table):
    return repo._conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# ------------------------------------------------------------ add / get
def test_add_and_get_roundtrip(repo):
    habit = Habit(
        "Read",
        "daily",
        CREATED,
        [datetime(2026, 1, 2, 21, 0, 0), datetime(2026, 1, 3, 21, 30, 0)],
    )
    repo.add(habit)
    loaded = repo.get("Read")
    assert loaded.task == "Read"
    assert loaded.periodicity is Periodicity.DAILY
    assert loaded.created_at == CREATED
    assert loaded.completions == habit.completions


def test_weekly_periodicity_is_stored(repo):
    repo.add(Habit("Clean", "weekly", CREATED))
    assert repo.get("Clean").periodicity is Periodicity.WEEKLY


def test_get_is_case_insensitive_and_ignores_spaces(repo):
    repo.add(Habit("Brush teeth", "daily", CREATED))
    assert repo.get("  brush TEETH ").task == "Brush teeth"


def test_add_duplicate_raises(repo):
    repo.add(Habit("Read", "daily", CREATED))
    with pytest.raises(DuplicateHabitError):
        repo.add(Habit("Read", "weekly", CREATED))


def test_add_duplicate_ignoring_case_raises(repo):
    repo.add(Habit("Read", "daily", CREATED))
    with pytest.raises(DuplicateHabitError):
        repo.add(Habit("READ", "daily", CREATED))


def test_failed_duplicate_add_stores_nothing_extra(repo):
    repo.add(Habit("Read", "daily", CREATED))
    with pytest.raises(DuplicateHabitError):
        repo.add(Habit("read", "daily", CREATED, [datetime(2026, 1, 2, 9)]))
    assert count_rows(repo, "habit") == 1
    assert count_rows(repo, "completion") == 0


def test_get_unknown_habit_raises(repo):
    with pytest.raises(HabitNotFoundError):
        repo.get("Nothing")


# ------------------------------------------------------------- list_all
def test_list_all_empty(repo):
    assert repo.list_all() == []


def test_list_all_returns_every_habit_with_its_own_completions(repo):
    repo.add(Habit("A", "daily", CREATED, [datetime(2026, 1, 2, 9)]))
    repo.add(Habit("B", "weekly", CREATED, [datetime(2026, 1, 3, 9), datetime(2026, 1, 10, 9)]))
    repo.add(Habit("C", "daily", CREATED))
    loaded = {h.task: len(h.completions) for h in repo.list_all()}
    assert loaded == {"A": 1, "B": 2, "C": 0}


def test_list_all_keeps_insertion_order(repo):
    for name in ["Zeta", "Alpha", "Mid"]:
        repo.add(Habit(name, "daily", CREATED))
    assert [h.task for h in repo.list_all()] == ["Zeta", "Alpha", "Mid"]


# ------------------------------------------------------------ check_off
def test_check_off_stores_and_returns_timestamp(repo):
    repo.add(Habit("Read", "daily", CREATED))
    when = datetime(2026, 1, 5, 20, 15, 0)
    assert repo.check_off("Read", when) == when
    assert repo.get("Read").completions == (when,)


def test_check_off_defaults_to_now_in_whole_seconds(repo):
    repo.add(Habit("Read", "daily", datetime.now() - timedelta(days=1)))
    stored = repo.check_off("Read")
    assert stored.microsecond == 0
    assert abs(datetime.now() - stored) < timedelta(seconds=5)
    assert repo.get("Read").completions == (stored,)


def test_check_off_unknown_habit_raises(repo):
    with pytest.raises(HabitNotFoundError):
        repo.check_off("Nothing", datetime(2026, 1, 5, 9))


def test_check_off_before_creation_raises_and_stores_nothing(repo):
    repo.add(Habit("Read", "daily", CREATED))
    with pytest.raises(InvalidCompletionError):
        repo.check_off("Read", CREATED - timedelta(days=1))
    assert count_rows(repo, "completion") == 0


def test_check_off_in_the_future_raises_and_stores_nothing(repo):
    repo.add(Habit("Read", "daily", CREATED))
    with pytest.raises(InvalidCompletionError):
        repo.check_off("Read", datetime.now() + timedelta(days=1))
    assert count_rows(repo, "completion") == 0


def test_check_off_twice_keeps_both_completions(repo):
    repo.add(Habit("Read", "daily", CREATED))
    repo.check_off("Read", datetime(2026, 1, 5, 8))
    repo.check_off("Read", datetime(2026, 1, 5, 20))
    assert len(repo.get("Read").completions) == 2


# --------------------------------------------------------------- delete
def test_delete_removes_the_habit(repo):
    repo.add(Habit("Read", "daily", CREATED))
    repo.delete("Read")
    with pytest.raises(HabitNotFoundError):
        repo.get("Read")


def test_delete_cascades_to_completions(repo):
    repo.add(Habit("Read", "daily", CREATED, [datetime(2026, 1, 2, 9), datetime(2026, 1, 3, 9)]))
    repo.add(Habit("Other", "daily", CREATED, [datetime(2026, 1, 2, 9)]))
    assert count_rows(repo, "completion") == 3
    repo.delete("Read")
    assert count_rows(repo, "completion") == 1  # only Other's row is left
    assert len(repo.get("Other").completions) == 1


def test_delete_unknown_habit_raises(repo):
    with pytest.raises(HabitNotFoundError):
        repo.delete("Nothing")


def test_name_can_be_reused_after_delete(repo):
    repo.add(Habit("Read", "daily", CREATED, [datetime(2026, 1, 2, 9)]))
    repo.delete("Read")
    repo.add(Habit("Read", "daily", CREATED))
    assert repo.get("Read").completions == ()


# ------------------------------------------------- database-level safety
def test_foreign_keys_are_enforced(repo):
    with pytest.raises(sqlite3.IntegrityError):
        repo._conn.execute(
            "INSERT INTO completion (habit_id, completed_at) VALUES (999, '2026-01-01T09:00:00')"
        )


def test_sql_injection_attempt_is_stored_as_plain_text(repo):
    nasty = "x'); DROP TABLE habit; --"
    repo.add(Habit(nasty, "daily", CREATED))
    assert repo.get(nasty).task == nasty
    assert count_rows(repo, "habit") == 1


def test_get_with_injection_text_finds_nothing(repo):
    repo.add(Habit("Read", "daily", CREATED))
    with pytest.raises(HabitNotFoundError):
        repo.get("' OR '1'='1")


# ---------------------------------------------------------- persistence
def test_data_survives_closing_and_reopening(tmp_path):
    db_file = tmp_path / "habits.db"
    with HabitRepository(db_file) as first:
        first.add(Habit("Read", "daily", CREATED))
        first.check_off("Read", datetime(2026, 1, 5, 20, 0, 0))
    with HabitRepository(db_file) as second:
        habit = second.get("Read")
    assert habit.completions == (datetime(2026, 1, 5, 20, 0, 0),)


def test_context_manager_closes_the_connection():
    with HabitRepository(":memory:") as repository:
        pass
    with pytest.raises(sqlite3.ProgrammingError):
        repository.list_all()


# ----------------------------------------------------------------- seed
def test_seed_adds_the_five_example_habits(repo):
    assert seed_example_habits(repo, date(2026, 11, 23)) == 5
    habits = repo.list_all()
    assert len(habits) == 5
    assert len(repo.get("Brush teeth").completions) == 26


def test_seeding_twice_does_not_duplicate(repo):
    seed_example_habits(repo, date(2026, 11, 23))
    assert seed_example_habits(repo, date(2026, 11, 23)) == 0
    assert len(repo.list_all()) == 5


def test_seed_keeps_habits_the_user_already_has(repo):
    repo.add(Habit("Read 20 pages", "weekly", CREATED))
    assert seed_example_habits(repo, date(2026, 11, 23)) == 4
    assert repo.get("Read 20 pages").periodicity is Periodicity.WEEKLY
