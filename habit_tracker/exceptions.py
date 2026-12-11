"""Custom exceptions for the habit tracker.

Every error that this project raises on purpose inherits from
:class:`HabitTrackerError`. The command line interface can therefore catch
that single class and show a friendly message instead of a traceback.
"""


class HabitTrackerError(Exception):
    """Base class for every error the habit tracker raises on purpose."""


class InvalidHabitError(HabitTrackerError):
    """Raised when a habit is defined with unusable data (e.g. an empty task)."""


class InvalidPeriodicityError(HabitTrackerError):
    """Raised when a periodicity other than ``daily`` or ``weekly`` is given."""


class InvalidCompletionError(HabitTrackerError):
    """Raised when a habit is checked off at an impossible time."""


class HabitNotFoundError(HabitTrackerError):
    """Raised when no habit with the given task name exists."""


class DuplicateHabitError(HabitTrackerError):
    """Raised when a habit with the same task name already exists."""
