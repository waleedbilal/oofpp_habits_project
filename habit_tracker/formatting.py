"""Small pure helpers that turn data into text for the command line."""
from __future__ import annotations

from typing import Iterable, Sequence

from .models import Periodicity

_UNITS = {Periodicity.DAILY: "day", Periodicity.WEEKLY: "week"}


def count_of(number: int, periodicity: Periodicity) -> str:
    """Return e.g. ``"1 day"``, ``"17 days"`` or ``"2 weeks"``."""
    unit = _UNITS[periodicity]
    return f"{number} {unit}" if number == 1 else f"{number} {unit}s"


def render_table(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """Render rows as a plain-text table with aligned columns.

    Args:
        headers: The column titles.
        rows: The table rows; every cell is converted with ``str``.

    Returns:
        The table as one multi-line string (no trailing spaces).
    """
    table = [[str(cell) for cell in row] for row in [headers, *rows]]
    widths = [max(len(row[i]) for row in table) for i in range(len(headers))]

    def line(row: Sequence[str]) -> str:
        """Join one row's cells, padded to the column widths."""
        return "  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip()

    separator = "  ".join("-" * width for width in widths)
    return "\n".join([line(table[0]), separator, *map(line, table[1:])])
