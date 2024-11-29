"""Shared helpers for the csv-insight test suite."""

from __future__ import annotations

from pathlib import Path

DATA = Path(__file__).parent / "data"


def data_path(name: str) -> Path:
    """Absolute path of a fixture file."""
    path = DATA / name
    if not path.exists():  # pragma: no cover - guards against typos in tests
        raise FileNotFoundError(f"missing fixture: {path}")
    return path


