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


class QuartileTests(unittest.TestCase):
    def test_even_length(self) -> None:
        q1, q2, q3 = quartiles([1, 2, 3, 4])
        self.assertAlmostEqual(q1, 1.75)
        self.assertAlmostEqual(q2, 2.5)
        self.assertAlmostEqual(q3, 3.25)

    def test_single_value(self) -> None:
        self.assertEqual(quartiles([5]), (5.0, 5.0, 5.0))

    def test_empty(self) -> None:
        self.assertIsNone(quartiles([]))


class OutlierTests(unittest.TestCase):
    def test_no_outliers_in_tight_data(self) -> None:
        self.assertEqual(count_outliers([1, 2, 3, 4, 5, 6]), 0)

    def test_single_extreme_value(self) -> None:
        self.assertEqual(count_outliers([1, 2, 3, 4, 5, 6, 100]), 1)

    def test_both_tails(self) -> None:
        self.assertEqual(count_outliers([-100, 1, 2, 3, 4, 5, 6, 7, 200]), 2)

    def test_small_samples_have_no_outliers(self) -> None:
        self.assertEqual(count_outliers([1, 100]), 0)


