# Habit Tracker

A command line habit tracker written in Python. You define habits that have to
be completed every **day** or every **week**, check them off, and analyse your
streaks. Everything is stored in a local SQLite database.

Built for the IU portfolio *Object Oriented and Functional Programming with
Python* (DLBDSOOFPP01).

## Features

- Create daily and weekly habits and delete them again
- Check off a habit now, or at a time in the past
- List all habits (optionally only daily or only weekly) with current and
  longest streak
- Analyse: longest streak of all habits, longest streak of one habit, and the
  habit you struggled with most in a given month
- Five predefined habits with four weeks of example data, so the analysis can
  be tried immediately
- Data is kept between runs in a SQLite file

## Requirements

- Python 3.8 or newer
- The packages in `requirements.txt` (`click`, `pytest`)

## Installation

1. Open a terminal (Command Prompt on Windows) and go to the project folder
   (the folder that contains this README):

   ```
   cd path/to/oofpp_habits_project
   ```

2. (Optional but recommended) create a virtual environment:

   ```
   python -m venv .venv
   .venv\Scripts\activate          # Windows
   source .venv/bin/activate       # macOS / Linux
   ```

3. Install the packages:

   ```
   pip install -r requirements.txt
   ```

   If `pip` is not recognised, use `python -m pip install -r requirements.txt`.
   On macOS / Linux use `python3` and `pip3` if `python` points to Python 2.

## Quick start

Run all commands from the project folder.

```
python -m habit_tracker seed
python -m habit_tracker list
python -m habit_tracker analyse
```

`python main.py` does exactly the same as `python -m habit_tracker`, so
`python main.py list` works too.

`seed` loads the five example habits. The first run creates the database file
`habits.db` in the current folder.

## Commands

| Command | What it does |
|---|---|
| `create TASK PERIOD` | Create a habit. `PERIOD` is `daily` or `weekly`. It can also be written `create TASK --period PERIOD`. |
| `checkoff TASK [--at TIME]` | Mark a habit as done now, or at `TIME` (`"2026-11-20 08:30"` or `"2026-11-20"`). |
| `list [--period daily\|weekly]` | Show all habits with current streak, longest streak and number of check-offs. |
| `analyse [--habit TASK] [--month YYYY-MM]` | Without options: longest streak of all habits and the habit missed most in the month (default: this month). With `--habit`: details of one habit. |
| `delete TASK [--yes]` | Delete a habit and its check-offs. Asks for confirmation unless `--yes` is given. |
| `seed` | Add the five example habits (existing ones are kept). |

Put a task name that contains spaces in quotes. Task names are not case
sensitive (`read` and `Read` are the same habit).

Options for every command (written before the command name):

| Option | Meaning |
|---|---|
| `--db FILE` | Use another database file (default `habits.db`; can also be set with the environment variable `HABIT_TRACKER_DB`). |
| `--help` | Show help. Also works after a command, e.g. `checkoff --help`. |
| `--version` | Show the version. |

### Example session

```
> python -m habit_tracker create "Meditate" daily
Created habit 'Meditate' (daily).

> python -m habit_tracker checkoff "Meditate"
Checked off 'Meditate' at 2026-12-06 20:23.
Current streak: 1 day.

> python -m habit_tracker list --period daily
Task           Period  Current streak  Longest streak  Check-offs
-------------  ------  --------------  --------------  ----------
Meditate       daily   1 day           1 day           1
...

> python -m habit_tracker analyse --habit "Read 20 pages"
Read 20 pages
  Periodicity     daily
  Created         2026-11-02
  Check-offs      13
  Current streak  0 days
  Longest streak  4 days
  Missed so far   21 days
  Streaks so far  1, 3, 4, 3, 2
```

Errors are shown as one short line, for example
`Error: There is no habit called 'Nothing'.`, and the program exits with
status 1.

## How streaks are counted

A **streak** is the number of consecutive periods in which a habit was
completed at least once.

- A **daily** habit has to be done every calendar day.
- A **weekly** habit has to be done in every calendar week (Monday to Sunday).
- Checking a habit off several times in one period counts once.
- The **current streak** is still alive if the habit was completed in the
  current period *or* the one before it (the current period is not over yet).
- A period counts as **missed** once it is over without a check-off. Periods
  before the habit was created are never counted as missed.

All times are local time without time zones.

## Project structure

```
habit_tracker/
    models.py        Periodicity (enum) and Habit (class)         - object oriented
    repository.py    HabitRepository: all SQLite access           - storage
    analytics.py     pure functions: streaks, filters, misses     - functional
    fixtures.py      five predefined habits + four weeks of data
    cli.py           click commands (no business logic)
    __main__.py      makes `python -m habit_tracker` work
    formatting.py    text helpers for the output
    exceptions.py    the project's own error classes
main.py              shortcut: `python main.py` = `python -m habit_tracker`
tests/               pytest tests for every module
requirements.txt
```

The design follows the split described in the concept: classes hold and
protect the **state** (a habit and its completions), while the analysis is a
set of **pure functions** that only read that state and never change it. They
use `map`, `filter`, `reduce`, `lambda`, comprehensions, `itertools`
(`groupby`, `takewhile`, `count`) and `collections.Counter`.

### Database

Two tables, created automatically on first start:

```
habit      (id, task UNIQUE, periodicity, created_at)
completion (id, habit_id -> habit.id ON DELETE CASCADE, completed_at)
```

All SQL uses `?` placeholders, so user input is never inserted into a query
as text.

## Running the tests

```
python -m pytest
```

All tests use temporary or in-memory databases and never touch `habits.db`.

## Using the code from Python

```python
from datetime import datetime
from habit_tracker.models import Habit
from habit_tracker.repository import HabitRepository
from habit_tracker.analytics import longest_streak

with HabitRepository("habits.db") as repo:
    repo.add(Habit("Read", "daily"))
    repo.check_off("Read")
    print(longest_streak(repo.get("Read")))
```
