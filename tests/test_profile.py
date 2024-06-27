"""Tests for csv_insight.profile: statistics, histograms and quality scores."""

from __future__ import annotations

import unittest

from csv_insight.infer import ColumnType
from csv_insight.profile import (
    ColumnProfile,
    DatasetProfile,
    count_outliers,
    format_number,
    numeric_histogram,
    profile_document,
    profile_rows,
    quartiles,
    score_quality,
)
from csv_insight.reader import load

from .support import data_path


