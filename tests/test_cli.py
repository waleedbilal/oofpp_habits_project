"""Tests for the command line interface, using click's CliRunner."""
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from click.testing import CliRunner

from habit_tracker.cli import cli
from habit_tracker.fixtures import seed_example_habits
from habit_tracker.repository import HabitRepository

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "test.db")


@pytest.fixture
def run(db):
    """Run a CLI command against the temporary database."""
    runner = CliRunner()

    def _run(*args, **kwargs):
        return runner.invoke(cli, ["--db", db, *args], **kwargs)

    return _run


@pytest.fixture
def seeded(db):
    """A database holding the example habits (data of Oct 26 - Nov 22, 2026)."""
    with HabitRepository(db) as repo:
        seed_example_habits(repo, date(2026, 11, 23))
    return db


# ---------------------------------------------------------------- basics
def test_runs_as_main_script():
    result = subprocess.run(
        [sys.executable, "main.py", "--help"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "checkoff" in result.stdout


def test_help_lists_all_commands(run):
    result = run("--help")
    assert result.exit_code == 0
    for command in ["create", "checkoff", "list", "analyse", "delete", "seed"]:
        assert command in result.output


def test_runs_as_module():
    result = subprocess.run(
        [sys.executable, "-m", "habit_tracker", "--help"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "checkoff" in result.stdout


# ---------------------------------------------------------------- create
def test_create_habit(run):
    result = run("create", "Meditate", "daily")
    assert result.exit_code == 0
    assert "Created habit 'Meditate' (daily)" in result.output


def test_create_accepts_period_in_any_case(run):
    assert run("create", "Meditate", "WEEKLY").exit_code == 0
    assert "weekly" in run("list").output


def test_create_with_period_option(run):
    result = run("create", "Meditate", "--period", "weekly")
    assert result.exit_code == 0
    assert "Created habit 'Meditate' (weekly)" in result.output


def test_create_with_period_given_twice_but_equal_is_fine(run):
    assert run("create", "Meditate", "daily", "--period", "daily").exit_code == 0


def test_create_with_conflicting_periods_fails(run):
    result = run("create", "Meditate", "daily", "--period", "weekly")
    assert result.exit_code == 2
    assert "only once" in result.output


def test_create_without_any_period_fails(run):
    result = run("create", "Meditate")
    assert result.exit_code == 2
    assert "Missing period" in result.output
    assert "Traceback" not in result.output


def test_create_duplicate_fails_with_message(run):
    run("create", "Meditate", "daily")
    result = run("create", "meditate", "weekly")
    assert result.exit_code == 1
    assert "already exists" in result.output
    assert "Traceback" not in result.output


def test_create_rejects_unknown_period(run):
    result = run("create", "Meditate", "monthly")
    assert result.exit_code == 2
    assert "daily" in result.output and "weekly" in result.output


def test_create_rejects_empty_task(run):
    result = run("create", "   ", "daily")
    assert result.exit_code == 1
    assert "non-empty" in result.output


# -------------------------------------------------------------- checkoff
def test_checkoff_now_starts_a_streak(run):
    run("create", "Meditate", "daily")
    result = run("checkoff", "Meditate")
    assert result.exit_code == 0
    assert "Checked off 'Meditate'" in result.output
    assert "Current streak: 1 day." in result.output


def test_checkoff_is_case_insensitive_and_shows_stored_name(run):
    run("create", "Meditate", "daily")
    assert "Checked off 'Meditate'" in run("checkoff", "meditate").output


def test_checkoff_unknown_habit_fails(run):
    result = run("checkoff", "Nothing")
    assert result.exit_code == 1
    assert "no habit called" in result.output


def test_checkoff_in_the_past_is_not_before_creation_when_creation_is_older(seeded, run):
    result = run("checkoff", "Brush teeth", "--at", "2026-11-23 07:30")
    assert result.exit_code == 0
    assert "2026-11-23 07:30" in result.output


def test_checkoff_before_creation_fails(seeded, run):
    result = run("checkoff", "Brush teeth", "--at", "2026-01-01")
    assert result.exit_code == 1
    assert "before it was created" in result.output


def test_checkoff_in_the_future_fails(seeded, run):
    future = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d %H:%M")
    result = run("checkoff", "Brush teeth", "--at", future)
    assert result.exit_code == 1
    assert "future" in result.output


def test_checkoff_rejects_bad_date_format(seeded, run):
    result = run("checkoff", "Brush teeth", "--at", "yesterday")
    assert result.exit_code == 2


# ------------------------------------------------------------------ list
def test_list_without_habits_shows_hint(run):
    result = run("list")
    assert result.exit_code == 0
    assert "No habits found" in result.output


def test_list_shows_all_habits_sorted(seeded, run):
    lines = run("list").output.splitlines()
    tasks = [line.split("  ")[0] for line in lines[2:]]
    assert tasks == [
        "Brush teeth",
        "Call family",
        "Clean the room",
        "Drink 2 litres of water",
        "Read 20 pages",
    ]


def test_list_shows_longest_streaks(seeded, run):
    output = run("list").output
    assert "17 days" in output  # Brush teeth
    assert "4 weeks" in output  # Call family


def test_list_filters_by_period(seeded, run):
    weekly = run("list", "--period", "weekly").output
    assert "Call family" in weekly and "Clean the room" in weekly
    assert "Brush teeth" not in weekly
    daily = run("list", "--period", "daily").output
    assert "Brush teeth" in daily and "Call family" not in daily


def test_list_filter_with_no_match(run):
    run("create", "Meditate", "daily")
    assert "No habits found" in run("list", "--period", "weekly").output


# --------------------------------------------------------------- analyse
def test_analyse_overview(seeded, run):
    result = run("analyse", "--month", "2026-11")
    assert result.exit_code == 0
    assert "Longest streak of all habits: Brush teeth (17 days)" in result.output
    assert "Struggled most in November 2026: Read 20 pages" in result.output


def test_analyse_month_without_misses(seeded, run):
    result = run("analyse", "--month", "2020-01")
    assert "No habit missed a period in January 2020." in result.output


def test_analyse_rejects_bad_month(seeded, run):
    assert run("analyse", "--month", "November").exit_code == 2


def test_analyse_without_habits(run):
    assert "No habits to analyse" in run("analyse").output


def test_analyse_without_checkoffs(run):
    run("create", "Meditate", "daily")
    assert "No check-offs recorded yet." in run("analyse").output


def test_analyse_one_habit(seeded, run):
    result = run("analyse", "--habit", "read 20 pages")
    assert result.exit_code == 0
    assert "Read 20 pages" in result.output
    assert "Longest streak  4 days" in result.output
    assert "Check-offs      13" in result.output
    assert "Streaks so far  1, 3, 4, 3, 2" in result.output


def test_analyse_unknown_habit_fails(seeded, run):
    result = run("analyse", "--habit", "Nothing")
    assert result.exit_code == 1
    assert "no habit called" in result.output


# ---------------------------------------------------------------- delete
def test_delete_with_yes_flag(seeded, run):
    result = run("delete", "Call family", "--yes")
    assert result.exit_code == 0
    assert "Deleted habit 'Call family'" in result.output
    assert "Call family" not in run("list").output


def test_delete_asks_for_confirmation(seeded, run):
    result = run("delete", "Call family", input="y\n")
    assert result.exit_code == 0
    assert "Delete 'Call family' and its 4 check-offs?" in result.output
    assert "Call family" not in run("list").output


def test_delete_can_be_cancelled(seeded, run):
    result = run("delete", "Call family", input="n\n")
    assert result.exit_code == 1
    assert "Call family" in run("list").output


def test_delete_unknown_habit_fails(run):
    result = run("delete", "Nothing", "--yes")
    assert result.exit_code == 1
    assert "no habit called" in result.output


# ------------------------------------------------------------------ seed
def test_seed_adds_example_habits(run):
    assert "Added 5 example habits (0 already existed)." in run("seed").output
    assert "Brush teeth" in run("list").output


def test_seed_twice_does_not_duplicate(run):
    run("seed")
    assert "Added 0 example habits (5 already existed)." in run("seed").output


# --------------------------------------------------------------- database
def test_data_is_kept_between_commands(run):
    run("create", "Meditate", "daily")
    run("checkoff", "Meditate")
    assert "Meditate" in run("list").output


def test_unusable_database_path_gives_clean_error(tmp_path):
    result = CliRunner().invoke(cli, ["--db", str(tmp_path / "missing" / "x.db"), "list"])
    assert result.exit_code == 1
    assert "Cannot open database" in result.output
