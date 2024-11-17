"""Tests for csv_insight.render: tables, bars, JSON and Markdown."""

from __future__ import annotations

import json
import unittest

from csv_insight.profile import profile_rows
from csv_insight.render import (
    BAR_FULL,
    bar,
    box_table,
    column_rows,
    fact_rows,
    render_columns,
    render_correlation,
    render_histograms,
    render_json,
    render_length_stats,
    render_markdown,
    render_numeric_stats,
    render_report,
    render_top_values,
    section,
    thousands,
)

from .support import data_path
from csv_insight.reader import load


def sample_profile():
    return profile_rows(
        ["id", "city", "price", "note"],
        [
            ["1", "London", "19.99", "first"],
            ["2", "Paris", "249.50", ""],
            ["3", "London", "7.25", "third"],
            ["4", "Berlin", "99.00", "fourth"],
        ],
        path="sample.csv",
    )


class BarTests(unittest.TestCase):
    def test_full_bar(self) -> None:
        self.assertEqual(bar(10, 10, 10), BAR_FULL * 10)

    def test_half_bar(self) -> None:
        self.assertEqual(bar(5, 10, 10), BAR_FULL * 5 + "·" * 5)

    def test_zero_count(self) -> None:
        self.assertEqual(bar(0, 10, 4), "····")

    def test_zero_maximum(self) -> None:
        self.assertEqual(bar(3, 0), "")

    def test_small_counts_still_show_a_block(self) -> None:
        self.assertEqual(bar(1, 1000, 4), BAR_FULL + "···")


class TableTests(unittest.TestCase):
    def test_box_table_draws_borders(self) -> None:
        rendered = box_table(["A", "B"], [["1", "2"]])
        lines = rendered.splitlines()
        self.assertTrue(lines[0].startswith("╭"))
        self.assertTrue(lines[-1].startswith("╰"))
        self.assertEqual(len(lines), 5)
        self.assertIn("│ 1 │ 2 │", rendered)

    def test_right_alignment(self) -> None:
        rendered = box_table(["N"], [["7"]], align_right=(0,))
        self.assertIn("│ 7 │", rendered)

    def test_widths_follow_the_widest_cell(self) -> None:
        rendered = box_table(["A"], [["long value"]])
        self.assertIn("long value", rendered)
        self.assertEqual(len(rendered.splitlines()[0]), len(rendered.splitlines()[2]))

    def test_section_rule_has_constant_width(self) -> None:
        first = section("columns")
        second = section("correlation (pearson)")
        self.assertEqual(len(first), len(second))
        self.assertTrue(first.startswith("── columns "))

    def test_thousands(self) -> None:
        self.assertEqual(thousands(1200), "1,200")


