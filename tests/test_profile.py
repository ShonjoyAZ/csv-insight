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


class ProfileRowsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = profile_rows(
            ["id", "name", "score"],
            [
                ["1", "Ada", "90.5"],
                ["2", "Grace", "85.0"],
                ["3", "Ada", "95.5"],
                ["4", "", "70.0"],
            ],
        )

    def test_row_and_column_counts(self) -> None:
        self.assertEqual(self.profile.row_count, 4)
        self.assertEqual(self.profile.column_count, 3)

    def test_types(self) -> None:
        self.assertIs(self.profile.column("id").type, ColumnType.INTEGER)
        self.assertIs(self.profile.column("name").type, ColumnType.STRING)
        self.assertIs(self.profile.column("score").type, ColumnType.FLOAT)

    def test_nulls_and_distinct(self) -> None:
        name = self.profile.column("name")
        self.assertEqual(name.null_count, 1)
        self.assertAlmostEqual(name.null_pct, 25.0)
        self.assertEqual(name.distinct, 2)
        self.assertAlmostEqual(name.distinct_pct, 66.67)

    def test_numeric_statistics(self) -> None:
        score = self.profile.column("score")
        self.assertEqual((score.min_value, score.max_value), (70.0, 95.5))
        self.assertAlmostEqual(score.mean, 85.25)
        self.assertAlmostEqual(score.median, 87.75)
        self.assertAlmostEqual(score.stdev, 11.034, places=3)

    def test_integer_bounds_stay_integers(self) -> None:
        self.assertIsInstance(self.profile.column("id").min_value, int)

    def test_string_lengths(self) -> None:
        name = self.profile.column("name")
        self.assertEqual((name.min_length, name.max_length), (3, 5))
        self.assertAlmostEqual(name.mean_length, 3.67, places=2)

    def test_top_values(self) -> None:
        self.assertEqual(self.profile.column("name").top_values[0], ("Ada", 2))
        self.assertAlmostEqual(self.profile.column("name").dominant_share, 2 / 3, places=4)

    def test_histogram_available_for_numeric_columns(self) -> None:
        self.assertTrue(self.profile.column("score").histogram)
        self.assertEqual(sum(count for _, count in self.profile.column("score").histogram), 4)

    def test_duplicate_rows(self) -> None:
        profile = profile_rows(["a"], [["1"], ["1"], ["2"]])
        self.assertEqual(profile.duplicate_rows, 1)

    def test_quality_and_grade(self) -> None:
        self.assertGreater(self.profile.quality_score, 0)
        self.assertIn(self.profile.grade, {"A", "B", "C", "D", "F"})

    def test_short_rows_are_padded(self) -> None:
        profile = profile_rows(["a", "b"], [["1"], ["2", "x"]])
        self.assertEqual(profile.column("b").null_count, 1)

    def test_boolean_column_mean_is_true_rate(self) -> None:
        profile = profile_rows(["flag"], [["true"], ["false"], ["yes"], ["no"]])
        self.assertAlmostEqual(profile.column("flag").mean, 0.5)

    def test_constant_column_flag(self) -> None:
        profile = profile_rows(["same"], [["x"], ["x"], ["x"]])
        column = profile.column("same")
        self.assertEqual(column.distinct, 1)
        self.assertLess(column.quality_score, 100.0)

    def test_all_empty_column_warning(self) -> None:
        profile = profile_rows(["a", "b"], [["1", ""], ["2", ""]])
        self.assertTrue(any("entirely empty" in warning for warning in profile.warnings))

    def test_mixed_type_warning(self) -> None:
        profile = profile_rows(["v"], [["1"], ["2"], ["3"], ["x"]])
        self.assertLess(profile.column("v").confidence, 0.5)
        self.assertTrue(any("mixes values" in warning for warning in profile.warnings))

    def test_no_columns(self) -> None:
        profile = profile_rows([], [])
        self.assertEqual(profile.column_count, 0)
        self.assertEqual(profile.quality_score, 0.0)
        self.assertTrue(any("no data rows" in warning for warning in profile.warnings))

    def test_truncated_warning(self) -> None:
        profile = profile_rows(["a"], [["1"]], truncated=True)
        self.assertTrue(any("row limit" in warning for warning in profile.warnings))

    def test_ragged_warning(self) -> None:
        profile = profile_rows(["a", "b"], [["1"]], ragged_rows=2, widest_row=4)
        self.assertTrue(any("header width" in warning for warning in profile.warnings))

    def test_missing_column_lookup_raises(self) -> None:
        with self.assertRaises(KeyError):
            self.profile.column("nope")

    def test_correlation_can_be_skipped(self) -> None:
        profile = profile_rows(
            ["a", "b"], [["1", "2"], ["2", "4"], ["3", "6"]], correlation=False
        )
        self.assertIsNone(profile.correlation)

    def test_correlation_present_for_two_numeric_columns(self) -> None:
        profile = profile_rows(["a", "b"], [["1", "2"], ["2", "4"], ["3", "6"]])
        self.assertIsNotNone(profile.correlation)
        self.assertAlmostEqual(profile.correlation.get("a", "b"), 1.0, places=6)


class FixtureProfileTests(unittest.TestCase):
    def test_clean_fixture(self) -> None:
        profile = profile_document(load(data_path("clean.csv")))
        self.assertEqual(profile.row_count, 12)
        self.assertEqual(profile.column_count, 6)
        self.assertEqual(profile.delimiter, ",")
        self.assertEqual(profile.delimiter_name, "comma")
        self.assertGreaterEqual(profile.quality_score, 90)
        self.assertEqual(profile.grade, "A")
        self.assertIsNotNone(profile.correlation)

    def test_ragged_fixture_reports_nulls_and_warnings(self) -> None:
        profile = profile_document(load(data_path("ragged.csv")))
        self.assertEqual(profile.ragged_rows, 2)
        self.assertAlmostEqual(profile.column("city").null_pct, 20.0)
        self.assertAlmostEqual(profile.column("joined").null_pct, 40.0)
        self.assertIs(profile.column("joined").type, ColumnType.DATE)

    def test_mixed_fixture(self) -> None:
        profile = profile_document(load(data_path("mixed.csv")))
        self.assertIs(profile.column("active").type, ColumnType.BOOLEAN)
        value = profile.column("value")
        self.assertIs(value.type, ColumnType.STRING)
        self.assertLess(value.confidence, 0.5)

    def test_semicolon_fixture(self) -> None:
        profile = profile_document(load(data_path("semicolon.csv")))
        self.assertEqual(profile.delimiter, ";")
        self.assertIs(profile.column("price").type, ColumnType.FLOAT)
        self.assertAlmostEqual(profile.column("qty").mean, 156.25)

    def test_quoted_newlines_fixture(self) -> None:
        profile = profile_document(load(data_path("quoted_newlines.csv")))
        self.assertEqual(profile.row_count, 3)
        self.assertEqual(profile.column("note").max_length, 22)

    def test_empty_fixture(self) -> None:
        profile = profile_document(load(data_path("empty.csv")))
        self.assertEqual(profile.row_count, 0)
        self.assertEqual(profile.column_count, 0)
        self.assertEqual(profile.quality_score, 0.0)

    def test_dates_fixture(self) -> None:
        profile = profile_document(load(data_path("dates.csv")))
        self.assertIs(profile.column("date").type, ColumnType.DATE)

    def test_bom_fixture_headers_are_clean(self) -> None:
        profile = profile_document(load(data_path("bom.csv")))
        self.assertEqual([column.name for column in profile.columns], ["id", "name"])


class SerializationTests(unittest.TestCase):
    def test_column_to_dict_round_trip_keys(self) -> None:
        profile = profile_rows(["a"], [["1"], ["2"]])
        payload = profile.columns[0].to_dict()
        self.assertEqual(
            set(payload),
            {
                "name",
                "position",
                "type",
                "confidence",
                "sampled",
                "non_null",
                "null_count",
                "null_pct",
                "distinct",
                "distinct_pct",
                "distinct_truncated",
                "min",
                "max",
                "mean",
                "median",
                "stdev",
                "outliers",
                "outlier_pct",
                "min_length",
                "max_length",
                "mean_length",
                "top_values",
                "histogram",
                "quality_score",
            },
        )
        self.assertEqual(payload["type"], "integer")

    def test_dataset_to_dict(self) -> None:
        profile = profile_rows(["a", "b"], [["1", "2"], ["2", "4"], ["3", "6"]])
        payload = profile.to_dict()
        self.assertEqual(payload["rows"], 3)
        self.assertEqual(payload["grade"], profile.grade)
        self.assertEqual(len(payload["column_profiles"]), 2)
        self.assertIn("matrix", payload["correlation"])

    def test_profiles_are_hashable(self) -> None:
        profile = profile_rows(["a"], [["1"]])
        hash(profile)
        self.assertIsInstance(profile.columns[0], ColumnProfile)
        self.assertIsInstance(profile, DatasetProfile)

    def test_grade_boundaries(self) -> None:
        base = profile_rows(["a"], [["1"]])
        for score, grade in [(95, "A"), (85, "B"), (75, "C"), (65, "D"), (10, "F")]:
            variant = DatasetProfile(
                path=base.path,
                encoding=base.encoding,
                delimiter=base.delimiter,
                delimiter_name=base.delimiter_name,
                has_header=base.has_header,
                row_count=base.row_count,
                column_count=base.column_count,
                ragged_rows=0,
                truncated=False,
                duplicate_rows=0,
                columns=base.columns,
                correlation=None,
                quality_score=score,
            )
            self.assertEqual(variant.grade, grade, score)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
