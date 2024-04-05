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


