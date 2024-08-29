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


class CsvReader:
    """Streams rows from a CSV file with detection and padding built in."""

    def __init__(
        self,
        path: str | Path,
        *,
        encoding: str | None = None,
        delimiter: str | None = None,
        has_header: bool | None = None,
    ) -> None:
        self.path = Path(path)
        if not self.path.exists():
            raise CsvError(f"no such file: {self.path}")
        if not self.path.is_file():
            raise CsvError(f"not a regular file: {self.path}")
        self._encoding_override = encoding
        self._delimiter_override = delimiter
        self._has_header_override = has_header
        self._encoding: str | None = None
        self._dialect: Dialect | None = None

    # -- detection ---------------------------------------------------------

    @property
    def encoding(self) -> str:
        if self._encoding is None:
            self._encoding = self._encoding_override or detect_encoding(self.path)
        return self._encoding

    def _open_text(self, encoding: str | None = None) -> io.TextIOBase:
        return self.path.open("r", encoding=encoding or self.encoding, newline="")

    def _sample(self) -> str:
        with self._open_text() as handle:
            return handle.read(SAMPLE_CHARS)

    @property
    def dialect(self) -> Dialect:
        if self._dialect is None:
            detected = sniff_dialect(self._sample())
            delimiter = self._delimiter_override or detected.delimiter
            has_header = (
                detected.has_header if self._has_header_override is None else self._has_header_override
            )
            self._dialect = Dialect(
                delimiter=delimiter,
                quotechar=detected.quotechar or DEFAULT_QUOTE,
                has_header=has_header,
            )
        return self._dialect

    # -- rows --------------------------------------------------------------

    def _raw_rows(self) -> Iterator[list[str]]:
        dialect = self.dialect
        try:
            with self._open_text() as handle:
                reader = csv.reader(
                    handle, delimiter=dialect.delimiter, quotechar=dialect.quotechar
                )
                for row in reader:
                    if not row or (len(row) == 1 and not row[0].strip()):
                        continue
                    yield row
        except csv.Error as error:
            raise CsvError(f"cannot parse {self.path}: {error}") from error

    def iter_rows(self, *, pad: bool = True) -> Iterator[tuple[str, ...]]:
        """Yield data rows (never the header) as tuples."""
        rows = self._raw_rows()
        if self.dialect.has_header:
            next(rows, None)
        width = len(self.headers) if pad else 0
        for row in rows:
            if pad and width:
                if len(row) < width:
                    row = row + [""] * (width - len(row))
                elif len(row) > width:
                    row = row[:width]
            yield tuple(row)

    @property
    def headers(self) -> tuple[str, ...]:
        """Header names, generated for header-less files."""
        rows = self._raw_rows()
        first = next(rows, None)
        if first is None:
            return ()
        if self.dialect.has_header:
            return normalize_headers(first)
        return tuple(f"column_{index}" for index in range(1, len(first) + 1))

    def read(self, *, max_rows: int | None = None) -> CsvDocument:
        """Read the whole file (up to ``max_rows`` data rows)."""
        if max_rows is not None and max_rows < 0:
            raise ValueError("max_rows must not be negative")

        dialect = self.dialect
        # Read one row past the limit so truncation can be reported accurately.
        limit = None if max_rows is None else max_rows + (2 if dialect.has_header else 1)
        raw = list(_take(self._raw_rows(), limit))

        if not raw:
            return CsvDocument(
                path=self.path,
                encoding=self.encoding,
                dialect=dialect,
                headers=(),
                rows=(),
            )

        if dialect.has_header:
            headers = normalize_headers(raw[0])
            data = raw[1:]
        else:
            headers = tuple(f"column_{index}" for index in range(1, len(raw[0]) + 1))
            data = raw

        truncated = False
        if max_rows is not None and len(data) > max_rows:
            data = data[:max_rows]
            truncated = True

        ragged = 0
        widest = len(headers)
        padded: list[tuple[str, ...]] = []
        for row in data:
            widest = max(widest, len(row))
            if len(row) != len(headers):
                ragged += 1
            padded.append(_pad_row(row, len(headers)))

        return CsvDocument(
            path=self.path,
            encoding=dialect_encoding(self.encoding),
            dialect=dialect,
            headers=headers,
            rows=tuple(padded),
            ragged_rows=ragged,
            widest_row=widest,
            truncated=truncated,
        )


def _pad_row(row: Sequence[str], width: int) -> tuple[str, ...]:
    values = list(row[:width])
    if len(values) < width:
        values.extend([""] * (width - len(values)))
    return tuple(values)


def _take(iterator: Iterator[list[str]], limit: int | None) -> Iterator[list[str]]:
    for index, row in enumerate(iterator):
        if limit is not None and index >= limit:
            return
        yield row


def dialect_encoding(encoding: str) -> str:
    """Report the encoding actually used, hiding the BOM-only codec name."""
    return "utf-8 (BOM)" if encoding == "utf-8-sig" else encoding


def load(path: str | Path, *, max_rows: int | None = None, **kwargs: object) -> CsvDocument:
    """Convenience wrapper around :class:`CsvReader`."""
    reader = CsvReader(path, **kwargs)  # type: ignore[arg-type]
    return reader.read(max_rows=max_rows)
