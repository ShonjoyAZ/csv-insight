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


def detect_encoding(path: str | Path) -> str:
    """Guess a text encoding from the file's first bytes.

    A BOM wins outright; otherwise UTF-8 is tried strictly and ``latin-1`` is
    the last resort (it decodes any byte sequence).
    """
    with Path(path).open("rb") as handle:
        sample = handle.read(SAMPLE_CHARS)

    if sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if sample.startswith(b"\xff\xfe") or sample.startswith(b"\xfe\xff"):
        return "utf-16"
    if not sample:
        return "utf-8"

    try:
        sample.decode("utf-8")
    except UnicodeDecodeError as error:
        # A multi-byte character cut in half by the sample window is not a
        # decoding failure of the file itself.
        cut_by_window = error.start >= len(sample) - 3 and len(sample) >= SAMPLE_CHARS
        if cut_by_window or "unexpected end" in error.reason:
            return "utf-8"
        return "latin-1"
    return "utf-8"


def sniff_dialect(sample: str, *, default: Dialect | None = None) -> Dialect:
    """Detect the delimiter and header presence of a CSV sample."""
    fallback = default or Dialect()
    if not sample.strip():
        return fallback
    sniffer = csv.Sniffer()
    try:
        found = sniffer.sniff(sample, delimiters=DELIMITERS)
    except csv.Error:
        # Sniffing fails on irregular files; fall back to counting separators
        # and the header rule of thumb.
        delimiter = _guess_delimiter(sample) or fallback.delimiter
        return Dialect(
            delimiter=delimiter,
            quotechar=fallback.quotechar,
            has_header=looks_like_header(_parse_sample(sample, delimiter, fallback.quotechar)),
        )

    delimiter = found.delimiter or fallback.delimiter
    quotechar = found.quotechar or fallback.quotechar
    try:
        has_header = sniffer.has_header(sample)
    except csv.Error:
        has_header = False
    if not has_header:
        has_header = looks_like_header(_parse_sample(sample, delimiter, quotechar))
    return Dialect(delimiter=delimiter, quotechar=quotechar, has_header=has_header)


def _parse_sample(sample: str, delimiter: str, quotechar: str, *, limit: int = 25) -> list[list[str]]:
    """Parse the first rows of the sample for header inspection."""
    try:
        reader = csv.reader(io.StringIO(sample), delimiter=delimiter, quotechar=quotechar)
        rows = [row for _, row in zip(range(limit), reader) if row]
    except csv.Error:  # pragma: no cover - defensive
        return []
    return rows


def looks_like_header(rows: Sequence[Sequence[str]]) -> bool:
    """Decide whether the first row is a heading row.

    ``csv.Sniffer`` is unreliable on short files, so it is backed up by a rule
    of thumb: a first row that contains a number or a date is data. Everything
    else is treated as a header — override with ``--no-header`` for the rare
    header-less file whose first row is entirely text.
    """
    if not rows:
        return True
    first = rows[0]
    if len(rows) == 1:
        return True
    if not any(cell.strip() for cell in first):
        return False
    return not any(
        parse_float(cell) is not None or parse_date(cell) is not None for cell in first
    )


def _guess_delimiter(sample: str) -> str | None:
    """Pick the delimiter that splits the sample into the most even columns."""
    lines = [line for line in sample.splitlines() if line.strip()][:20]
    if not lines:
        return None
    best: tuple[int, str] | None = None
    for candidate in DELIMITERS:
        widths = {line.count(candidate) + 1 for line in lines}
        if len(widths) == 1:
            width = widths.pop()
            if width > 1 and (best is None or width > best[0]):
                best = (width, candidate)
    return best[1] if best else None


def normalize_headers(raw: Sequence[str]) -> tuple[str, ...]:
    """Clean, de-duplicate and fill in header names.

    Strips the BOM, collapses whitespace, replaces blanks with ``column_N`` and
    suffixes repeats with ``_2``, ``_3``, … so every column has a unique name.
    """
    headers: list[str] = []
    seen: dict[str, int] = {}
    for index, value in enumerate(raw, start=1):
        name = (value or "").replace("\r\n", " ").replace("\n", " ").strip()
        if index == 1:
            name = name.lstrip(BOM_UTF8)
        name = " ".join(name.split())
        if not name:
            name = f"column_{index}"
        key = name.lower()
        if key in seen:
            seen[key] += 1
            name = f"{name}_{seen[key]}"
        else:
            seen[key] = 1
        headers.append(name)
    return tuple(headers)


