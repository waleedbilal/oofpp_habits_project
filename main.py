"""Convenience entry point: ``python main.py <command>``.

This is the same as ``python -m habit_tracker <command>``.
"""
from habit_tracker.cli import cli

if __name__ == "__main__":
    cli()
