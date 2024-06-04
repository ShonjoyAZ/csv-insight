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


