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


@dataclass(frozen=True, slots=True)
class Dialect:
    """The parts of a CSV dialect this tool cares about."""

    delimiter: str = DEFAULT_DELIMITER
    quotechar: str = DEFAULT_QUOTE
    has_header: bool = True

    @property
    def delimiter_name(self) -> str:
        """Human-readable name for the delimiter, e.g. ``comma``."""
        return _DELIMITER_NAMES.get(self.delimiter, repr(self.delimiter))


@dataclass(frozen=True, slots=True)
class CsvDocument:
    """A parsed CSV file, header normalized and rows padded to the header."""

    path: Path
    encoding: str
    dialect: Dialect
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    ragged_rows: int = 0
    widest_row: int = 0
    truncated: bool = False

    @property
    def row_count(self) -> int:
        return len(self.rows)

    @property
    def column_count(self) -> int:
        return len(self.headers)

    @property
    def is_empty(self) -> bool:
        return not self.headers and not self.rows


