"""Column type inference.

A value is tested against five types, from tightest to loosest: ``boolean``,
``integer``, ``float``, ``date`` and ``string``. Detection is incremental
(:class:`TypeDetector`), so a column can be typed while the file streams past.

Roughly:

* ``boolean`` — ``true/false``, ``yes/no``, ``y/n``, ``t/f`` (any case); ``0``
  and ``1`` are deliberately *not* booleans, they are integers.
* ``integer`` — optional sign followed by digits.
* ``float`` — anything :func:`float` accepts, as long as it is finite; a
  column that also contains integers is promoted from ``integer`` to ``float``.
* ``date`` — ISO-8601 dates and datetimes, plus a few common unambiguous
  layouts (``2026/01/31``, ``31 Jan 2026``, ``Jan 31, 2026``).
* ``string`` — everything else.

Empty and whitespace-only cells count as nulls and never decide a type.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

DEFAULT_SAMPLE = 500

_INTEGER_RE = re.compile(r"^[+-]?\d+$")
_TRUE_VALUES = frozenset({"true", "yes", "y", "t"})
_FALSE_VALUES = frozenset({"false", "no", "n", "f"})
_BOOLEANS = _TRUE_VALUES | _FALSE_VALUES

DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%d %H:%M:%S%z",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
)


class ColumnType(str, Enum):
    """The types ``csv-insight`` can infer."""

    BOOLEAN = "boolean"
    INTEGER = "integer"
    FLOAT = "float"
    DATE = "date"
    STRING = "string"

    @property
    def is_numeric(self) -> bool:
        """True for ``integer`` and ``float``."""
        return self in {ColumnType.INTEGER, ColumnType.FLOAT}


TYPE_ORDER = (ColumnType.BOOLEAN, ColumnType.INTEGER, ColumnType.FLOAT, ColumnType.DATE, ColumnType.STRING)


@dataclass(frozen=True, slots=True)
class TypeGuess:
    """The inferred type of a column plus how much of the data supports it."""

    type: ColumnType
    confidence: float
    matched: int
    checked: int
    sampled: bool = False

    @property
    def null_only(self) -> bool:
        return self.checked == 0


def is_null(value: str | None) -> bool:
    """True for ``None``, empty and whitespace-only cells."""
    return value is None or not value.strip()


def parse_boolean(value: str) -> bool | None:
    """Parse a textual boolean, or return ``None`` when it is not one."""
    text = value.strip().lower()
    if text in _TRUE_VALUES:
        return True
    if text in _FALSE_VALUES:
        return False
    return None


def parse_integer(value: str) -> int | None:
    """Parse an integer cell, or return ``None``."""
    text = value.strip()
    if not _INTEGER_RE.match(text):
        return None
    try:
        return int(text)
    except ValueError:  # pragma: no cover - guards against absurd digit counts
        return None


def parse_float(value: str) -> float | None:
    """Parse a finite float cell, or return ``None``."""
    text = value.strip()
    if not text:
        return None
    try:
        number = float(text.replace("_", ""))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def parse_date(value: str) -> datetime | None:
    """Parse a date/datetime cell using the supported layouts."""
    text = value.strip()
    if not text:
        return None
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    return None


def matches(value: str, column_type: ColumnType) -> bool:
    """True when ``value`` parses as ``column_type``."""
    if column_type is ColumnType.BOOLEAN:
        return parse_boolean(value) is not None
    if column_type is ColumnType.INTEGER:
        return parse_integer(value) is not None
    if column_type is ColumnType.FLOAT:
        return parse_float(value) is not None
    if column_type is ColumnType.DATE:
        return parse_date(value) is not None
    return True


