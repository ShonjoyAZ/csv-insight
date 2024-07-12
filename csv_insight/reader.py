"""Reading CSV files: encoding, delimiter sniffing, headers and rows.

Everything here is tolerant: an unreadable delimiter falls back to a comma, a
malformed encoding falls back to ``latin-1``, short rows are padded and long
rows are truncated, and each of those decisions is reported so the profile can
show the file as it really is.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from .infer import parse_date, parse_float

SAMPLE_CHARS = 64 * 1024
DELIMITERS = ",;\t|"
DEFAULT_DELIMITER = ","
DEFAULT_QUOTE = '"'
BOM_UTF8 = "\ufeff"

_DELIMITER_NAMES = {
    ",": "comma",
    ";": "semicolon",
    "\t": "tab",
    "|": "pipe",
}


class CsvError(RuntimeError):
    """Raised when a file cannot be read as CSV at all."""


