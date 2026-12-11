"""Core domain objects of the habit tracker: ``Periodicity`` and ``Habit``.

A habit is a task that has to be completed at least once in every period
(a day or a week). The classes in this module only *hold and protect* data.
All analysis of that data lives in the separate, purely functional
``analytics`` module.

All timestamps are local time without time zone information.
"""
from __future__ import annotations

from bisect import insort
from datetime import datetime
from enum import Enum
from typing import FrozenSet, Iterable, Optional, Tuple, Union

from .exceptions import (
    InvalidCompletionError,
    InvalidHabitError,
    InvalidPeriodicityError,
)


class Periodicity(Enum):
    """How often a habit has to be completed."""

    DAILY = "daily"
    WEEKLY = "weekly"

    @classmethod
    def from_string(cls, text: str) -> "Periodicity":
        """Convert text such as ``"Daily"`` or ``" weekly "`` to a Periodicity.

        Args:
            text: The periodicity name, in any capitalisation.

        Returns:
            The matching Periodicity member.

        Raises:
            InvalidPeriodicityError: If the text is not a known periodicity.
        """
        try:
            return cls(text.strip().lower())
        except (ValueError, AttributeError):
            allowed = ", ".join(member.value for member in cls)
            raise InvalidPeriodicityError(
                f"Unknown periodicity {text!r}. Choose one of: {allowed}."
            ) from None

    def period_key(self, when: datetime) -> int:
        """Return the number of the period that contains ``when``.

        Consecutive periods have consecutive numbers. A streak is therefore
        simply a run of numbers that each differ by exactly 1, and month or
        year boundaries need no special handling.

        * ``DAILY``: the day number (``date.toordinal()``).
        * ``WEEKLY``: the week number, counting weeks that start on Monday.
          Day number 1 (1 January, year 1) was a Monday, so
          ``(day_number - 1) // 7`` increases by one every Monday.

        Args:
            when: Any timestamp.

        Returns:
            The period number as an integer.
        """
        day_number = when.date().toordinal()
        if self is Periodicity.DAILY:
            return day_number
        return (day_number - 1) // 7


class Habit:
    """A task that has to be completed once in every period.

    The attributes are private and exposed through read-only properties, so
    a completion can only be added through :meth:`check_off`, which
    validates it first.

    Args:
        task: What has to be done, e.g. ``"Brush teeth"``.
        periodicity: A :class:`Periodicity` or its name (``"daily"``/``"weekly"``).
        created_at: When the habit was created. Defaults to now.
        completions: Already known completion timestamps (used when loading
            a habit from storage). They are stored in sorted order.

    Raises:
        InvalidHabitError: If the task is empty.
        InvalidPeriodicityError: If the periodicity name is unknown.
    """

    def __init__(
        self,
        task: str,
        periodicity: Union[Periodicity, str],
        created_at: Optional[datetime] = None,
        completions: Optional[Iterable[datetime]] = None,
    ) -> None:
        task = task.strip() if isinstance(task, str) else ""
        if not task:
            raise InvalidHabitError("A habit needs a non-empty task description.")
        if not isinstance(periodicity, Periodicity):
            periodicity = Periodicity.from_string(periodicity)

        self._task = task
        self._periodicity = periodicity
        self._created_at = created_at if created_at is not None else datetime.now()
        self._completions = sorted(completions) if completions is not None else []

    @property
    def task(self) -> str:
        """The task description."""
        return self._task

    @property
    def periodicity(self) -> Periodicity:
        """How often the task has to be completed."""
        return self._periodicity

    @property
    def created_at(self) -> datetime:
        """When the habit was created."""
        return self._created_at

    @property
    def completions(self) -> Tuple[datetime, ...]:
        """All completion timestamps, oldest first, as an immutable tuple."""
        return tuple(self._completions)

    def check_off(self, when: Optional[datetime] = None) -> datetime:
        """Record that the task was completed.

        Args:
            when: When it was completed. Defaults to now.

        Returns:
            The timestamp that was recorded.

        Raises:
            InvalidCompletionError: If ``when`` is before the habit was
                created or lies in the future.
        """
        when = when if when is not None else datetime.now()
        if when < self._created_at:
            raise InvalidCompletionError(
                "A habit cannot be checked off before it was created."
            )
        if when > datetime.now():
            raise InvalidCompletionError(
                "A habit cannot be checked off in the future."
            )
        insort(self._completions, when)
        return when

    def period_keys(self) -> FrozenSet[int]:
        """Return the numbers of all periods that contain a completion.

        Several completions inside the same period count only once, which is
        exactly what the streak calculation needs.
        """
        return frozenset(self._periodicity.period_key(c) for c in self._completions)

    def __str__(self) -> str:
        return f"{self._task} ({self._periodicity.value})"

    def __repr__(self) -> str:
        return (
            f"Habit(task={self._task!r}, periodicity={self._periodicity.value!r}, "
            f"completions={len(self._completions)})"
        )
