"""Column and dataset profiling.

The profiler walks the rows once, keeping per-column accumulators, then turns
them into :class:`ColumnProfile` objects. Numeric columns get min/max,
mean/median/standard deviation, IQR outliers and a histogram; text columns get
length statistics, distinct counts and the most frequent values.
"""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .correlate import CorrelationTable, correlation_matrix
from .infer import (
    DEFAULT_SAMPLE,
    ColumnType,
    TypeDetector,
    TypeGuess,
    is_null,
    parse_float,
)
from .reader import CsvDocument

DEFAULT_HISTOGRAM_BUCKETS = 10
DEFAULT_TOP_VALUES = 5
MAX_TRACKED_DISTINCT = 100_000
IQR_FACTOR = 1.5


@dataclass(frozen=True, slots=True)
class ColumnProfile:
    """Everything measured for one column."""

    name: str
    position: int
    type: ColumnType
    confidence: float
    sampled: bool
    non_null: int
    null_count: int
    null_pct: float
    distinct: int
    distinct_pct: float
    distinct_truncated: bool
    min_value: float | str | None
    max_value: float | str | None
    mean: float | None
    median: float | None
    stdev: float | None
    outlier_count: int
    outlier_pct: float
    min_length: int | None
    max_length: int | None
    mean_length: float | None
    top_values: tuple[tuple[str, int], ...]
    histogram: tuple[tuple[str, int], ...]
    quality_score: float

    @property
    def is_numeric(self) -> bool:
        return self.type.is_numeric

    @property
    def dominant_share(self) -> float:
        """Share of non-null rows taken by the most frequent value."""
        if not self.top_values or not self.non_null:
            return 0.0
        return round(self.top_values[0][1] / self.non_null, 4)

    def to_dict(self) -> dict[str, object]:
        """JSON-friendly representation."""
        return {
            "name": self.name,
            "position": self.position,
            "type": self.type.value,
            "confidence": self.confidence,
            "sampled": self.sampled,
            "non_null": self.non_null,
            "null_count": self.null_count,
            "null_pct": self.null_pct,
            "distinct": self.distinct,
            "distinct_pct": self.distinct_pct,
            "distinct_truncated": self.distinct_truncated,
            "min": self.min_value,
            "max": self.max_value,
            "mean": self.mean,
            "median": self.median,
            "stdev": self.stdev,
            "outliers": self.outlier_count,
            "outlier_pct": self.outlier_pct,
            "min_length": self.min_length,
            "max_length": self.max_length,
            "mean_length": self.mean_length,
            "top_values": [{"value": value, "count": count} for value, count in self.top_values],
            "histogram": [{"bucket": bucket, "count": count} for bucket, count in self.histogram],
            "quality_score": self.quality_score,
        }


@dataclass(frozen=True, slots=True)
class DatasetProfile:
    """A whole-file profile."""

    path: Path
    encoding: str
    delimiter: str
    delimiter_name: str
    has_header: bool
    row_count: int
    column_count: int
    ragged_rows: int
    truncated: bool
    duplicate_rows: int
    columns: tuple[ColumnProfile, ...]
    correlation: CorrelationTable | None
    quality_score: float
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def grade(self) -> str:
        """Letter grade for the overall quality score."""
        if self.quality_score >= 90:
            return "A"
        if self.quality_score >= 80:
            return "B"
        if self.quality_score >= 70:
            return "C"
        if self.quality_score >= 60:
            return "D"
        return "F"

    def column(self, name: str) -> ColumnProfile:
        """Look up one column profile by name."""
        for column in self.columns:
            if column.name == name:
                return column
        raise KeyError(name)

    def to_dict(self) -> dict[str, object]:
        """JSON-friendly representation of the entire report."""
        return {
            "file": str(self.path),
            "encoding": self.encoding,
            "delimiter": self.delimiter,
            "delimiter_name": self.delimiter_name,
            "has_header": self.has_header,
            "rows": self.row_count,
            "columns": self.column_count,
            "ragged_rows": self.ragged_rows,
            "truncated": self.truncated,
            "duplicate_rows": self.duplicate_rows,
            "quality_score": self.quality_score,
            "grade": self.grade,
            "column_profiles": [column.to_dict() for column in self.columns],
            "correlation": None if self.correlation is None else self.correlation.to_dict(),
            "warnings": list(self.warnings),
        }


class _Accumulator:
    """Streaming state for one column."""

    __slots__ = (
        "name",
        "position",
        "detector",
        "null_count",
        "non_null",
        "counts",
        "numeric",
        "lengths",
        "distinct_truncated",
    )

    def __init__(self, name: str, position: int, sample_size: int | None) -> None:
        self.name = name
        self.position = position
        self.detector = TypeDetector(sample_size=sample_size)
        self.null_count = 0
        self.non_null = 0
        self.counts: Counter[str] = Counter()
        self.numeric: list[float] = []
        self.lengths: list[int] = []
        self.distinct_truncated = False

    def feed(self, raw: str) -> None:
        self.detector.feed(raw)
        if is_null(raw):
            self.null_count += 1
            return
        self.non_null += 1
        self.lengths.append(len(raw))
        if raw in self.counts:
            self.counts[raw] += 1
        elif len(self.counts) < MAX_TRACKED_DISTINCT:
            self.counts[raw] = 1
        else:
            self.distinct_truncated = True

    def numeric_values(self) -> list[float]:
        if self.numeric:
            return self.numeric
        self.numeric = [
            number
            for number in (parse_float(value) for value in self.counts.elements())
            if number is not None
        ]
        return self.numeric


def quartiles(sorted_values: Sequence[float]) -> tuple[float, float, float] | None:
    """Return ``(q1, q2, q3)`` using linear interpolation between ranks."""
    count = len(sorted_values)
    if count == 0:
        return None

    def at(fraction: float) -> float:
        if count == 1:
            return float(sorted_values[0])
        position = fraction * (count - 1)
        low = int(position)
        high = min(low + 1, count - 1)
        weight = position - low
        return float(sorted_values[low] * (1 - weight) + sorted_values[high] * weight)

    return at(0.25), at(0.5), at(0.75)


def count_outliers(values: Sequence[float]) -> int:
    """Count values outside the Tukey fences (1.5 × IQR from the quartiles)."""
    if len(values) < 4:
        return 0
    ordered = sorted(values)
    bounds = quartiles(ordered)
    if bounds is None:  # pragma: no cover - guarded by the length check
        return 0
    q1, _, q3 = bounds
    spread = q3 - q1
    low = q1 - IQR_FACTOR * spread
    high = q3 + IQR_FACTOR * spread
    return sum(1 for value in ordered if value < low or value > high)


def numeric_histogram(
    values: Sequence[float], buckets: int = DEFAULT_HISTOGRAM_BUCKETS
) -> tuple[tuple[str, int], ...]:
    """Bucket numeric values into evenly spaced ranges."""
    if not values or buckets <= 0:
        return ()
    # More buckets than distinct values would only produce empty rows.
    buckets = max(1, min(buckets, len(set(values))))
    low, high = min(values), max(values)
    if low == high:
        return ((format_number(low), len(values)),)

    width = (high - low) / buckets
    counts = [0] * buckets
    for value in values:
        index = int((value - low) / width) if width else 0
        counts[min(max(index, 0), buckets - 1)] += 1
    return tuple(
        (f"{format_number(low + width * index)} – {format_number(low + width * (index + 1))}", count)
        for index, count in enumerate(counts)
    )


def format_number(value: float, *, digits: int = 2) -> str:
    """Render a number compactly: integers without decimals, floats rounded."""
    if value != value or value in {float("inf"), float("-inf")}:  # pragma: no cover - defensive
        return str(value)
    if abs(value) >= 1e6:
        return f"{value:.{digits}e}"
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.{digits}f}".rstrip("0").rstrip(".")


def score_quality(
    *,
    null_pct: float,
    confidence: float,
    outlier_pct: float,
    distinct: int,
    is_numeric: bool,
) -> float:
    """Blend four signals into a 0-100 score.

    ``completeness`` (40) counts non-null cells, ``certainty`` (25) is the type
    confidence, ``stability`` (20) is the share of values that are not IQR
    outliers (always 1 for text) and ``informativeness`` (15) is zero for a
    constant column and one otherwise.
    """
    completeness = max(0.0, 1.0 - null_pct / 100.0)
    stability = max(0.0, 1.0 - (outlier_pct / 100.0 if is_numeric else 0.0))
    informativeness = 0.0 if distinct <= 1 else 1.0
    score = 40 * completeness + 25 * confidence + 20 * stability + 15 * informativeness
    return round(min(100.0, max(0.0, score)), 1)


def _tidy_number(value: float, column_type: ColumnType) -> float | int:
    """Render whole numbers as ints for integer columns."""
    if column_type is ColumnType.INTEGER and float(value).is_integer():
        return int(value)
    return value


def _build_column(
    accumulator: _Accumulator,
    total_rows: int,
    *,
    sample_size: int | None,
    histogram_buckets: int,
    top_values: int,
) -> ColumnProfile:
    guess: TypeGuess = accumulator.detector.result()
    non_null = accumulator.non_null
    widths = accumulator.lengths

    distinct_truncated = accumulator.distinct_truncated
    distinct = len(accumulator.counts)
    distinct_pct = round(100.0 * distinct / non_null, 2) if non_null else 0.0

    min_value: float | str | None = None
    max_value: float | str | None = None
    mean = median = stdev = None
    outliers = 0
    histogram: tuple[tuple[str, int], ...] = ()

    if guess.type.is_numeric:
        numbers = accumulator.numeric_values()
        if numbers:
            numbers_sorted = sorted(numbers)
            min_value = _tidy_number(numbers_sorted[0], guess.type)
            max_value = _tidy_number(numbers_sorted[-1], guess.type)
            mean = round(statistics.fmean(numbers), 4)
            median = round(statistics.median(numbers), 4)
            if len(numbers) > 1:
                stdev = round(statistics.stdev(numbers), 4)
            outliers = count_outliers(numbers)
            histogram = numeric_histogram(numbers, histogram_buckets)
    else:
        if accumulator.counts:
            ordered = sorted(accumulator.counts)
            min_value = ordered[0]
            max_value = ordered[-1]
            histogram = tuple(accumulator.counts.most_common(histogram_buckets))
        if guess.type is ColumnType.BOOLEAN:
            trueish = sum(
                count
                for value, count in accumulator.counts.items()
                if value.strip().lower() in {"true", "yes", "y", "t"}
            )
            if non_null:
                mean = round(trueish / non_null, 4)

    null_pct = round(100.0 * accumulator.null_count / total_rows, 2) if total_rows else 0.0
    outlier_pct = round(100.0 * outliers / non_null, 2) if non_null else 0.0
    quality = score_quality(
        null_pct=null_pct,
        confidence=guess.confidence,
        outlier_pct=outlier_pct,
        distinct=distinct,
        is_numeric=guess.type.is_numeric,
    )

    return ColumnProfile(
        name=accumulator.name,
        position=accumulator.position,
        type=guess.type,
        confidence=guess.confidence,
        sampled=guess.sampled,
        non_null=non_null,
        null_count=accumulator.null_count,
        null_pct=null_pct,
        distinct=distinct,
        distinct_pct=distinct_pct,
        distinct_truncated=distinct_truncated,
        min_value=min_value,
        max_value=max_value,
        mean=mean,
        median=median,
        stdev=stdev,
        outlier_count=outliers,
        outlier_pct=outlier_pct,
        min_length=min(widths) if widths else None,
        max_length=max(widths) if widths else None,
        mean_length=round(statistics.fmean(widths), 2) if widths else None,
        top_values=tuple(accumulator.counts.most_common(top_values)),
        histogram=histogram,
        quality_score=quality,
    )


def _warnings(
    *,
    row_count: int,
    ragged_rows: int,
    widest_row: int,
    column_count: int,
    truncated: bool,
    columns: Sequence[ColumnProfile],
) -> tuple[str, ...]:
    messages: list[str] = []
    if row_count == 0:
        messages.append("file contains no data rows")
    if ragged_rows:
        messages.append(
            f"{ragged_rows} row(s) did not match the header width "
            f"({column_count} columns, widest row {widest_row})"
        )
    if truncated:
        messages.append("row limit reached; the profile covers a prefix of the file")
    for column in columns:
        if column.null_pct == 100.0:
            messages.append(f"column {column.name!r} is entirely empty")
        elif column.type is ColumnType.STRING and column.confidence < 0.5:
            messages.append(
                f"column {column.name!r} mixes values of several types "
                f"(type confidence {column.confidence:.2f})"
            )
        if column.distinct_truncated:
            messages.append(
                f"column {column.name!r} exceeded {MAX_TRACKED_DISTINCT} distinct values; "
                "counts are a lower bound"
            )
    return tuple(messages)


def profile_rows(
    headers: Sequence[str],
    rows: Iterable[Sequence[str]],
    *,
    path: str | Path = "<memory>",
    encoding: str = "utf-8",
    delimiter: str = ",",
    delimiter_name: str = "comma",
    has_header: bool = True,
    ragged_rows: int = 0,
    widest_row: int = 0,
    truncated: bool = False,
    sample_size: int | None = DEFAULT_SAMPLE,
    histogram_buckets: int = DEFAULT_HISTOGRAM_BUCKETS,
    top_values: int = DEFAULT_TOP_VALUES,
    correlation: bool = True,
) -> DatasetProfile:
    """Profile already-parsed rows."""
    accumulators = [
        _Accumulator(name, position, sample_size) for position, name in enumerate(headers)
    ]
    seen_rows: set[tuple[str, ...]] = set()
    duplicates = 0
    total = 0

    for row in rows:
        total += 1
        padded = list(row) + [""] * max(0, len(accumulators) - len(row))
        key = tuple(padded[: len(accumulators)])
        if key in seen_rows:
            duplicates += 1
        else:
            seen_rows.add(key)
        for accumulator, value in zip(accumulators, padded):
            accumulator.feed(value)

    columns = tuple(
        _build_column(
            accumulator,
            total,
            sample_size=sample_size,
            histogram_buckets=histogram_buckets,
            top_values=top_values,
        )
        for accumulator in accumulators
    )

    table: CorrelationTable | None = None
    if correlation:
        numeric = {
            column.name: accumulators[column.position].numeric_values()
            for column in columns
            if column.is_numeric
        }
        if len(numeric) >= 2:
            table = correlation_matrix(numeric)

    quality = round(statistics.fmean([c.quality_score for c in columns]), 1) if columns else 0.0

    return DatasetProfile(
        path=Path(path),
        encoding=encoding,
        delimiter=delimiter,
        delimiter_name=delimiter_name,
        has_header=has_header,
        row_count=total,
        column_count=len(columns),
        ragged_rows=ragged_rows,
        truncated=truncated,
        duplicate_rows=duplicates,
        columns=columns,
        correlation=table,
        quality_score=quality,
        warnings=_warnings(
            row_count=total,
            ragged_rows=ragged_rows,
            widest_row=widest_row or len(headers),
            column_count=len(headers),
            truncated=truncated,
            columns=columns,
        ),
    )


def profile_document(
    document: CsvDocument,
    *,
    sample_size: int | None = DEFAULT_SAMPLE,
    histogram_buckets: int = DEFAULT_HISTOGRAM_BUCKETS,
    top_values: int = DEFAULT_TOP_VALUES,
    correlation: bool = True,
) -> DatasetProfile:
    """Profile a parsed :class:`CsvDocument`."""
    return profile_rows(
        document.headers,
        document.rows,
        path=document.path,
        encoding=document.encoding,
        delimiter=document.dialect.delimiter,
        delimiter_name=document.dialect.delimiter_name,
        has_header=document.dialect.has_header,
        ragged_rows=document.ragged_rows,
        widest_row=document.widest_row,
        truncated=document.truncated,
        sample_size=sample_size,
        histogram_buckets=histogram_buckets,
        top_values=top_values,
        correlation=correlation,
    )
