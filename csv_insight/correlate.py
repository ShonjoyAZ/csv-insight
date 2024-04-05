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


