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


class HistogramTests(unittest.TestCase):
    def test_buckets_span_the_range(self) -> None:
        buckets = numeric_histogram([0, 1, 2, 3], buckets=4)
        self.assertEqual(len(buckets), 4)
        self.assertEqual(sum(count for _, count in buckets), 4)
        self.assertEqual(buckets[0][0], "0 – 0.75")

    def test_constant_column_gets_one_bucket(self) -> None:
        self.assertEqual(numeric_histogram([5, 5, 5]), (("5", 3),))

    def test_bucket_count_capped_by_distinct_values(self) -> None:
        self.assertEqual(len(numeric_histogram([1, 2, 3], buckets=10)), 3)

    def test_empty_and_zero_buckets(self) -> None:
        self.assertEqual(numeric_histogram([]), ())
        self.assertEqual(numeric_histogram([1, 2], buckets=0), ())

    def test_all_values_are_counted(self) -> None:
        values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        self.assertEqual(sum(count for _, count in numeric_histogram(values, 5)), len(values))


class NumberFormatTests(unittest.TestCase):
    def test_integers_have_no_decimals(self) -> None:
        self.assertEqual(format_number(12.0), "12")

    def test_floats_are_trimmed(self) -> None:
        self.assertEqual(format_number(1.5), "1.5")
        self.assertEqual(format_number(1.2345), "1.23")

    def test_large_numbers_use_scientific_notation(self) -> None:
        self.assertIn("e", format_number(2_500_000))


class QualityScoreTests(unittest.TestCase):
    def test_perfect_column(self) -> None:
        self.assertEqual(
            score_quality(null_pct=0, confidence=1.0, outlier_pct=0, distinct=10, is_numeric=True),
            100.0,
        )

    def test_missing_values_cost_completeness(self) -> None:
        score = score_quality(
            null_pct=50, confidence=1.0, outlier_pct=0, distinct=10, is_numeric=True
        )
        self.assertAlmostEqual(score, 80.0)

    def test_constant_column_loses_informativeness(self) -> None:
        score = score_quality(
            null_pct=0, confidence=1.0, outlier_pct=0, distinct=1, is_numeric=False
        )
        self.assertAlmostEqual(score, 85.0)

    def test_outliers_only_penalise_numeric_columns(self) -> None:
        numeric = score_quality(
            null_pct=0, confidence=1.0, outlier_pct=10, distinct=5, is_numeric=True
        )
        textual = score_quality(
            null_pct=0, confidence=1.0, outlier_pct=10, distinct=5, is_numeric=False
        )
        self.assertLess(numeric, textual)

    def test_low_confidence_costs_points(self) -> None:
        self.assertLess(
            score_quality(null_pct=0, confidence=0.2, outlier_pct=0, distinct=5, is_numeric=True),
            90.0,
        )


