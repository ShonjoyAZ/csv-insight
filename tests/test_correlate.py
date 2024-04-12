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


