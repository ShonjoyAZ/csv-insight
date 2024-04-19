"""Tests for csv_insight.correlate: Pearson r and the matrix."""

from __future__ import annotations

import unittest

from csv_insight.correlate import CorrelationTable, correlation_matrix, paired, pearson


class PearsonTests(unittest.TestCase):
    def test_perfect_positive(self) -> None:
        self.assertAlmostEqual(pearson([1, 2, 3, 4], [2, 4, 6, 8]), 1.0)

    def test_perfect_negative(self) -> None:
        self.assertAlmostEqual(pearson([1, 2, 3, 4], [8, 6, 4, 2]), -1.0)

    def test_known_value(self) -> None:
        # By hand: cov 5.5, var_x 5.0, var_y 8.75 -> r = 5.5 / sqrt(43.75)
        self.assertAlmostEqual(pearson([1, 2, 3, 4], [1, 3, 2, 5]), 0.831522, places=6)

    def test_zero_variance_returns_none(self) -> None:
        self.assertIsNone(pearson([1, 1, 1, 1], [1, 2, 3, 4]))
        self.assertIsNone(pearson([1, 2, 3, 4], [5, 5, 5, 5]))

    def test_too_few_pairs(self) -> None:
        self.assertIsNone(pearson([1, 2], [2, 3]))

    def test_length_mismatch(self) -> None:
        with self.assertRaises(ValueError):
            pearson([1, 2, 3], [1, 2])

    def test_result_is_clamped(self) -> None:
        value = pearson([1, 2, 3, 4, 5], [1, 2, 3, 4, 5])
        self.assertLessEqual(abs(value), 1.0)


class PairedTests(unittest.TestCase):
    def test_uses_shared_prefix(self) -> None:
        left, right = paired({"a": [1, 2, 3, 4], "b": [4, 3]}, "a", "b")
        self.assertEqual((left, right), ([1.0, 2.0], [4.0, 3.0]))

    def test_drops_positions_with_none(self) -> None:
        left, right = paired({"a": [1, None, 3], "b": [2, 5, 6]}, "a", "b")
        self.assertEqual((left, right), ([1.0, 3.0], [2.0, 6.0]))

    def test_missing_column_is_empty(self) -> None:
        self.assertEqual(paired({"a": [1, 2]}, "a", "zzz"), ([], []))


class MatrixTests(unittest.TestCase):
    def test_shape_and_diagonal(self) -> None:
        table = correlation_matrix({"a": [1, 2, 3, 4], "b": [2, 4, 6, 8]})
        self.assertEqual(table.columns, ("a", "b"))
        self.assertEqual(len(table.values), 2)
        self.assertAlmostEqual(table.get("a", "a"), 1.0)
        self.assertAlmostEqual(table.get("b", "b"), 1.0)

    def test_symmetry(self) -> None:
        table = correlation_matrix({"a": [1, 2, 3, 4], "b": [1, 3, 2, 5]})
        self.assertAlmostEqual(table.get("a", "b"), table.get("b", "a"))

    def test_constant_column_diagonal_is_none(self) -> None:
        table = correlation_matrix({"a": [5, 5, 5], "b": [1, 2, 3]})
        self.assertIsNone(table.get("a", "a"))
        self.assertIsNone(table.get("a", "b"))

    def test_strong_pairs(self) -> None:
        table = correlation_matrix(
            {"a": [1, 2, 3, 4], "b": [2, 4, 6, 8], "c": [4, 3, 2, 1]}
        )
        pairs = table.strong_pairs(threshold=0.5)
        self.assertEqual({(left, right) for left, right, _ in pairs}, {("a", "b"), ("a", "c"), ("b", "c")})

    def test_strong_pairs_threshold_filters(self) -> None:
        table = correlation_matrix({"a": [1, 2, 3, 4], "b": [1, 3, 2, 5]})
        self.assertEqual(table.strong_pairs(threshold=0.99), ())

    def test_to_dict_rounds(self) -> None:
        table = correlation_matrix({"a": [1, 2, 3, 4], "b": [1, 3, 2, 5]})
        payload = table.to_dict()
        self.assertEqual(payload["columns"], ["a", "b"])
        self.assertAlmostEqual(payload["matrix"][0][1], 0.831522, places=6)

    def test_three_columns_with_nulls(self) -> None:
        table = correlation_matrix({"a": [1, 2, 3, 4], "b": [2, None, 6, 8], "c": [1, 1, 2, 2]})
        self.assertEqual(len(table.columns), 3)
        self.assertIsNotNone(table.get("a", "b"))

    def test_table_is_hashable(self) -> None:
        table = correlation_matrix({"a": [1, 2, 3], "b": [3, 2, 1]})
        self.assertIsInstance(table, CorrelationTable)
        hash(table)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
