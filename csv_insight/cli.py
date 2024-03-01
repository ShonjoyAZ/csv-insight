"""Command line interface for csv-insight."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .infer import DEFAULT_SAMPLE
from .profile import DatasetProfile, profile_document
from .reader import CsvError, CsvReader
from .render import render_columns, render_json, render_markdown, render_report

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


class CliError(RuntimeError):
    """A failure that ends the run with :data:`EXIT_ERROR`."""


def _non_negative(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{raw!r} is not an integer") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("must not be negative")
    return value


def _positive(raw: str) -> int:
    value = _non_negative(raw)
    if value == 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return value


def _delimiter(raw: str) -> str:
    text = raw.replace("\\t", "\t")
    if text.lower() == "tab":
        return "\t"
    if len(text) != 1:
        raise argparse.ArgumentTypeError("delimiter must be a single character (or 'tab')")
    return text


