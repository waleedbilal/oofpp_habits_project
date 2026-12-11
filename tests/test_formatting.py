"""Tests for the text formatting helpers."""
import pytest

from habit_tracker.formatting import count_of, render_table
from habit_tracker.models import Periodicity


@pytest.mark.parametrize(
    "number, periodicity, expected",
    [
        (0, Periodicity.DAILY, "0 days"),
        (1, Periodicity.DAILY, "1 day"),
        (17, Periodicity.DAILY, "17 days"),
        (1, Periodicity.WEEKLY, "1 week"),
        (4, Periodicity.WEEKLY, "4 weeks"),
    ],
)
def test_count_of(number, periodicity, expected):
    assert count_of(number, periodicity) == expected


def test_render_table_aligns_columns():
    text = render_table(("Task", "N"), [("Read", 5), ("Brush teeth", 12)])
    assert text.splitlines() == [
        "Task         N",
        "-----------  --",
        "Read         5",
        "Brush teeth  12",
    ]


def test_render_table_without_rows_has_header_and_separator():
    assert render_table(("A", "B"), []).splitlines() == ["A  B", "-  -"]


def test_render_table_has_no_trailing_spaces():
    text = render_table(("Name", "X"), [("a", ""), ("bbb", "z")])
    assert all(line == line.rstrip() for line in text.splitlines())
