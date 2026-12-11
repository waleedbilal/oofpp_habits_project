"""Storage of habits and their completions in a SQLite database.

``HabitRepository`` is the only place in the project that talks to the
database. It hands out and accepts plain :class:`~habit_tracker.models.Habit`
objects, so the rest of the code never sees SQL.

Database layout::

    habit      (id, task UNIQUE, periodicity, created_at)
    completion (id, habit_id -> habit.id ON DELETE CASCADE, completed_at)

Timestamps are stored as ISO 8601 text (``2026-11-23T07:30:00``), local time,
rounded down to whole seconds. All SQL uses ``?`` placeholders, so user input
is never pasted into a query string.
"""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple, Union

from .exceptions import DuplicateHabitError, HabitNotFoundError
from .models import Habit

DEFAULT_DB_PATH = "habits.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS habit (
    id          INTEGER PRIMARY KEY,
    task        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    periodicity TEXT NOT NULL CHECK (periodicity IN ('daily', 'weekly')),
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS completion (
    id           INTEGER PRIMARY KEY,
    habit_id     INTEGER NOT NULL REFERENCES habit (id) ON DELETE CASCADE,
    completed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_completion_habit ON completion (habit_id);
"""

# (id, task, periodicity, created_at) as returned by SELECT on the habit table.
_HabitRow = Tuple[int, str, str, str]


def _to_text(moment: datetime) -> str:
    """Convert a datetime to the text stored in the database."""
    return moment.isoformat(timespec="seconds")


def _from_text(text: str) -> datetime:
    """Convert stored text back to a datetime."""
    return datetime.fromisoformat(text)


class HabitRepository:
    """Saves and loads habits using SQLite.

    Task names are unique and case-insensitive: ``"read"`` and ``"Read"``
    are the same habit.

    Args:
        path: Database file, or ``":memory:"`` for a throw-away database
            (used in the tests). The file is created if it does not exist.

    Can be used as a context manager, which closes the connection at the end::

        with HabitRepository("habits.db") as repo:
            repo.add(Habit("Read", "daily"))
    """

    def __init__(self, path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
        self._conn = sqlite3.connect(str(path))
        # SQLite ignores foreign keys unless this is switched on per connection.
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(_SCHEMA)

    # ------------------------------------------------------------ lifecycle
    def close(self) -> None:
        """Close the database connection."""
        self._conn.close()

    def __enter__(self) -> "HabitRepository":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # --------------------------------------------------------------- create
    def add(self, habit: Habit) -> None:
        """Store a new habit together with all of its completions.

        Raises:
            DuplicateHabitError: If a habit with this task already exists.
        """
        try:
            with self._conn:  # one transaction: all rows or none
                cursor = self._conn.execute(
                    "INSERT INTO habit (task, periodicity, created_at) "
                    "VALUES (?, ?, ?)",
                    (habit.task, habit.periodicity.value, _to_text(habit.created_at)),
                )
                self._conn.executemany(
                    "INSERT INTO completion (habit_id, completed_at) VALUES (?, ?)",
                    [(cursor.lastrowid, _to_text(c)) for c in habit.completions],
                )
        except sqlite3.IntegrityError:
            raise DuplicateHabitError(
                f"A habit called {habit.task!r} already exists."
            ) from None

    def check_off(self, task: str, when: Optional[datetime] = None) -> datetime:
        """Record that a habit was completed.

        The rules (not before creation, not in the future) are enforced by
        :meth:`Habit.check_off`; nothing is stored if they are broken.

        Args:
            task: Name of the habit.
            when: When it was completed. Defaults to now.

        Returns:
            The stored timestamp (rounded down to whole seconds).

        Raises:
            HabitNotFoundError: If there is no habit with this task.
            InvalidCompletionError: If ``when`` is impossible.
        """
        row = self._find_row(task)
        when = (when if when is not None else datetime.now()).replace(microsecond=0)
        self._build(row).check_off(when)  # validates, raises on bad input
        with self._conn:
            self._conn.execute(
                "INSERT INTO completion (habit_id, completed_at) VALUES (?, ?)",
                (row[0], _to_text(when)),
            )
        return when

    # ----------------------------------------------------------------- read
    def get(self, task: str) -> Habit:
        """Load one habit with all of its completions.

        Raises:
            HabitNotFoundError: If there is no habit with this task.
        """
        return self._build(self._find_row(task))

    def list_all(self) -> List[Habit]:
        """Load every habit (oldest first) using two queries in total."""
        rows = self._conn.execute(
            "SELECT id, task, periodicity, created_at FROM habit ORDER BY id"
        ).fetchall()
        completions = defaultdict(list)
        for habit_id, text in self._conn.execute(
            "SELECT habit_id, completed_at FROM completion"
        ):
            completions[habit_id].append(_from_text(text))
        return [
            Habit(task, periodicity, _from_text(created), completions[habit_id])
            for habit_id, task, periodicity, created in rows
        ]

    # --------------------------------------------------------------- delete
    def delete(self, task: str) -> None:
        """Delete a habit. Its completions are deleted with it (cascade).

        Raises:
            HabitNotFoundError: If there is no habit with this task.
        """
        row = self._find_row(task)
        with self._conn:
            self._conn.execute("DELETE FROM habit WHERE id = ?", (row[0],))

    # -------------------------------------------------------------- helpers
    def _find_row(self, task: str) -> _HabitRow:
        """Return the habit row for ``task`` or raise HabitNotFoundError."""
        row = self._conn.execute(
            "SELECT id, task, periodicity, created_at FROM habit WHERE task = ?",
            (task.strip(),),
        ).fetchone()
        if row is None:
            raise HabitNotFoundError(f"There is no habit called {task!r}.")
        return row

    def _build(self, row: _HabitRow) -> Habit:
        """Turn a habit row plus its completions into a Habit object."""
        habit_id, task, periodicity, created = row
        completions = [
            _from_text(text)
            for (text,) in self._conn.execute(
                "SELECT completed_at FROM completion WHERE habit_id = ?",
                (habit_id,),
            )
        ]
        return Habit(task, periodicity, _from_text(created), completions)
