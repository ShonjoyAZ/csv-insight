"""Pearson correlation between numeric columns.

Correlation is computed pair-wise over the values *both* columns actually have,
so a null in one column does not throw away the other column's data. A pair
with fewer than three shared values, or where either side has zero variance,
reports ``None`` instead of a misleading number.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

MIN_PAIRS = 3


@dataclass(frozen=True, slots=True)
class CorrelationTable:
    """Pearson correlation matrix over the numeric columns."""

    columns: tuple[str, ...]
    values: tuple[tuple[float | None, ...], ...]

    def get(self, left: str, right: str) -> float | None:
        """Correlation between two columns, or ``None`` when undefined."""
        i = self.columns.index(left)
        j = self.columns.index(right)
        return self.values[i][j]

    def strong_pairs(self, threshold: float = 0.5) -> tuple[tuple[str, str, float], ...]:
        """Column pairs whose absolute correlation is at least ``threshold``."""
        pairs: list[tuple[str, str, float]] = []
        for i, left in enumerate(self.columns):
            for j in range(i + 1, len(self.columns)):
                value = self.values[i][j]
                if value is not None and abs(value) >= threshold:
                    pairs.append((left, self.columns[j], value))
        return tuple(pairs)

    def to_dict(self) -> dict[str, object]:
        return {
            "columns": list(self.columns),
            "matrix": [
                [None if value is None else round(value, 6) for value in row]
                for row in self.values
            ],
        }


def pearson(left: Sequence[float], right: Sequence[float]) -> float | None:
    """Pearson r for two equal-length sequences, or ``None`` if undefined."""
    if len(left) != len(right):
        raise ValueError("sequences must have the same length")
    count = len(left)
    if count < MIN_PAIRS:
        return None

    mean_left = sum(left) / count
    mean_right = sum(right) / count
    covariance = 0.0
    variance_left = 0.0
    variance_right = 0.0
    for a, b in zip(left, right):
        da = a - mean_left
        db = b - mean_right
        covariance += da * db
        variance_left += da * da
        variance_right += db * db

    if variance_left <= 1e-12 or variance_right <= 1e-12:
        return None

    denominator = math.sqrt(variance_left * variance_right)
    if denominator == 0:  # pragma: no cover - guarded above
        return None
    r = covariance / denominator
    return max(-1.0, min(1.0, r))


def paired(values: Mapping[str, Sequence[float]], left: str, right: str) -> tuple[list[float], list[float]]:
    """Pair two columns positionally, dropping positions missing on either side."""
    left_values = values.get(left, [])
    right_values = values.get(right, [])
    width = min(len(left_values), len(right_values))
    pairs_left: list[float] = []
    pairs_right: list[float] = []
    for index in range(width):
        a = left_values[index]
        b = right_values[index]
        if a is None or b is None:  # type: ignore[comparison-overlap]
            continue
        pairs_left.append(float(a))
        pairs_right.append(float(b))
    return pairs_left, pairs_right


def correlation_matrix(values: Mapping[str, Sequence[float]]) -> CorrelationTable:
    """Build the full symmetric matrix over ``values``' column names."""
    names = tuple(values)
    matrix: list[list[float | None]] = []
    for left in names:
        row: list[float | None] = []
        for right in names:
            if left == right:
                column = [v for v in values[left] if v is not None]
                if len(column) >= MIN_PAIRS and max(column) > min(column):
                    row.append(1.0)
                else:
                    row.append(None)
                continue
            left_values, right_values = paired(values, left, right)
            row.append(pearson(left_values, right_values))
        matrix.append(row)
    return CorrelationTable(columns=names, values=tuple(tuple(row) for row in matrix))
