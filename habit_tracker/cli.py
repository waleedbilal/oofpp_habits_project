"""Command line interface of the habit tracker (built with ``click``).

Every action is a single one-line command, for example::

    python -m habit_tracker create "Meditate" daily
    python -m habit_tracker checkoff "Meditate"
    python -m habit_tracker list
    python -m habit_tracker analyse

The CLI contains no business logic. It parses the input, calls the
repository (storage) or the analytics functions, and prints the result.
"""
from __future__ import annotations

import functools
import sqlite3
from datetime import date, datetime, timedelta

import click

from . import __version__
from .analytics import (
    all_habits,
    by_periodicity,
    current_streak,
    longest_streak,
    longest_streak_all,
    missed_periods,
    streak_lengths,
    struggled_most,
)
from .exceptions import HabitTrackerError
from .fixtures import PREDEFINED_SPECS, seed_example_habits
from .formatting import count_of, render_table
from .models import Habit, Periodicity
from .repository import DEFAULT_DB_PATH, HabitRepository

PERIOD_CHOICE = click.Choice([p.value for p in Periodicity], case_sensitive=False)
TIME_FORMATS = ["%Y-%m-%d %H:%M", "%Y-%m-%d"]


def handle_errors(command):
    """Turn the project's own errors into a short message instead of a traceback.

    ``HabitTrackerError`` (and any subclass, e.g. ``HabitNotFoundError``) is
    printed as ``Error: <message>`` and the program exits with status 1.
    """

    @functools.wraps(command)
    def wrapper(*args, **kwargs):
        """Run the command and convert expected errors to a clean message."""
        try:
            return command(*args, **kwargs)
        except HabitTrackerError as error:
            raise click.ClickException(str(error))
        except sqlite3.Error as error:
            raise click.ClickException(f"Database problem: {error}")

    return wrapper


@click.group(help="Track daily and weekly habits and analyse your streaks.")
@click.option(
    "--db",
    envvar="HABIT_TRACKER_DB",
    default=DEFAULT_DB_PATH,
    show_default=True,
    type=click.Path(dir_okay=False),
    help="Database file to use (created if it does not exist).",
)
@click.version_option(__version__, prog_name="habit-tracker")
@click.pass_context
def cli(ctx: click.Context, db: str) -> None:
    """Open the database for the chosen command and close it afterwards."""
    try:
        repository = HabitRepository(db)
    except sqlite3.Error as error:
        raise click.ClickException(f"Cannot open database {db!r}: {error}")
    ctx.call_on_close(repository.close)  # runs even if the command fails
    ctx.obj = repository


# ---------------------------------------------------------------- create
@cli.command(
    help="Create a new habit. Give the period as 'daily' or 'weekly', "
    "either after the task or with --period."
)
@click.argument("task")
@click.argument("period_arg", metavar="[PERIOD]", required=False, type=PERIOD_CHOICE)
@click.option(
    "--period", "period_opt", type=PERIOD_CHOICE, default=None,
    help="The period (same as the PERIOD argument).",
)
@click.pass_obj
@handle_errors
def create(repo: HabitRepository, task: str, period_arg, period_opt) -> None:
    """Create a habit and store it."""
    if period_arg and period_opt and period_arg != period_opt:
        raise click.UsageError("Give the period only once: PERIOD or --period.")
    period = period_opt or period_arg
    if period is None:
        raise click.UsageError(
            "Missing period. Use 'daily' or 'weekly', for example: "
            'create "Read" --period daily'
        )
    habit = Habit(task, period)
    repo.add(habit)
    click.echo(f"Created habit {habit.task!r} ({habit.periodicity.value}).")


# -------------------------------------------------------------- checkoff
@cli.command(help="Check off a habit as completed (now, or at a past time).")
@click.argument("task")
@click.option(
    "--at",
    "when",
    type=click.DateTime(formats=TIME_FORMATS),
    default=None,
    help="When it was done, e.g. '2026-11-20 08:30' or '2026-11-20'. Default: now.",
)
@click.pass_obj
@handle_errors
def checkoff(repo: HabitRepository, task: str, when) -> None:
    """Record a completion and show the resulting streak."""
    stored = repo.check_off(task, when)
    habit = repo.get(task)
    streak = current_streak(habit, datetime.now())
    click.echo(f"Checked off {habit.task!r} at {stored:%Y-%m-%d %H:%M}.")
    click.echo(f"Current streak: {count_of(streak, habit.periodicity)}.")


# ------------------------------------------------------------------ list
@cli.command(name="list", help="List all habits with their streaks.")
@click.option(
    "--period",
    type=PERIOD_CHOICE,
    default=None,
    help="Only show habits with this periodicity.",
)
@click.pass_obj
@handle_errors
def list_habits(repo: HabitRepository, period) -> None:
    """Print a table of all habits, optionally filtered by periodicity."""
    habits = repo.list_all()
    if period is not None:
        habits = by_periodicity(habits, Periodicity.from_string(period))
    habits = all_habits(habits)
    if not habits:
        click.echo("No habits found. Create one with: create \"Task\" daily")
        return

    now = datetime.now()
    rows = [
        (
            habit.task,
            habit.periodicity.value,
            count_of(current_streak(habit, now), habit.periodicity),
            count_of(longest_streak(habit), habit.periodicity),
            len(habit.completions),
        )
        for habit in habits
    ]
    headers = ("Task", "Period", "Current streak", "Longest streak", "Check-offs")
    click.echo(render_table(headers, rows))


# --------------------------------------------------------------- analyse
@cli.command(help="Analyse all habits, or one habit with --habit.")
@click.option("--habit", "task", default=None, help="Show details of one habit.")
@click.option(
    "--month",
    type=click.DateTime(formats=["%Y-%m"]),
    default=None,
    help="Month for 'struggled most', as YYYY-MM. Default: this month.",
)
@click.pass_obj
@handle_errors
def analyse(repo: HabitRepository, task, month) -> None:
    """Show the overall analysis, or the details of one habit."""
    if task is not None:
        _show_one(repo.get(task))
    else:
        _show_overview(repo.list_all(), month if month is not None else datetime.now())


def _show_overview(habits, month: datetime) -> None:
    """Print the analysis of all habits."""
    if not habits:
        click.echo("No habits to analyse yet.")
        return

    habit, length = longest_streak_all(habits)
    if length == 0:
        click.echo("No check-offs recorded yet.")
    else:
        click.echo(
            f"Longest streak of all habits: {habit.task} "
            f"({count_of(length, habit.periodicity)})"
        )

    rows = [
        (h.task, h.periodicity.value, count_of(longest_streak(h), h.periodicity))
        for h in all_habits(habits)
    ]
    click.echo()
    click.echo(render_table(("Task", "Period", "Longest streak"), rows))

    label = month.strftime("%B %Y")
    worst = struggled_most(habits, month.year, month.month)
    click.echo()
    if worst is None:
        click.echo(f"No habit missed a period in {label}.")
    else:
        worst_habit, missed = worst
        click.echo(
            f"Struggled most in {label}: {worst_habit.task} "
            f"(missed {count_of(missed, worst_habit.periodicity)})."
        )


def _show_one(habit: Habit) -> None:
    """Print the details of a single habit."""
    now = datetime.now()
    created = habit.created_at.date()
    first_monday = created - timedelta(days=created.weekday())
    unit = habit.periodicity
    details = [
        ("Periodicity", unit.value),
        ("Created", f"{created:%Y-%m-%d}"),
        ("Check-offs", str(len(habit.completions))),
        ("Current streak", count_of(current_streak(habit, now), unit)),
        ("Longest streak", count_of(longest_streak(habit), unit)),
        (
            "Missed so far",
            count_of(missed_periods(habit, first_monday, now.date()), unit),
        ),
        ("Streaks so far", ", ".join(map(str, streak_lengths(habit))) or "none yet"),
    ]
    click.echo(habit.task)
    for label, value in details:
        click.echo(f"  {label:<16}{value}")


# ---------------------------------------------------------------- delete
@cli.command(help="Delete a habit and all of its check-offs.")
@click.argument("task")
@click.option("--yes", "-y", is_flag=True, help="Do not ask for confirmation.")
@click.pass_obj
@handle_errors
def delete(repo: HabitRepository, task: str, yes: bool) -> None:
    """Delete a habit after asking for confirmation (unless --yes)."""
    habit = repo.get(task)  # fails early if the habit does not exist
    if not yes:
        click.confirm(
            f"Delete {habit.task!r} and its {len(habit.completions)} check-offs?",
            abort=True,
        )
    repo.delete(task)
    click.echo(f"Deleted habit {habit.task!r}.")


# ------------------------------------------------------------------ seed
@cli.command(help="Add the 5 example habits with 4 weeks of data.")
@click.pass_obj
@handle_errors
def seed(repo: HabitRepository) -> None:
    """Load the predefined example habits into the database."""
    added = seed_example_habits(repo)
    skipped = len(PREDEFINED_SPECS) - added
    click.echo(f"Added {added} example habits ({skipped} already existed).")
