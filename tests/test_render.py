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


class SectionRenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.profile = sample_profile()

    def test_columns_table(self) -> None:
        rendered = render_columns(self.profile)
        self.assertIn("COLUMN", rendered)
        self.assertIn("city", rendered)
        self.assertIn("integer", rendered)

    def test_columns_of_empty_profile(self) -> None:
        self.assertEqual(render_columns(profile_rows([], [])), "no columns found")

    def test_column_rows_contain_share_and_confidence(self) -> None:
        rows = column_rows(self.profile)
        self.assertTrue(any("1.00" in row for row in rows))

    def test_numeric_stats(self) -> None:
        rendered = render_numeric_stats(self.profile)
        self.assertIn("MEDIAN", rendered)
        self.assertIn("price", rendered)
        self.assertNotIn("city", rendered)

    def test_numeric_stats_empty_without_numbers(self) -> None:
        profile = profile_rows(["a"], [["x"], ["y"]])
        self.assertEqual(render_numeric_stats(profile), "")

    def test_length_stats(self) -> None:
        rendered = render_length_stats(self.profile)
        self.assertIn("MIN LEN", rendered)
        self.assertIn("city", rendered)

    def test_length_stats_empty_without_text(self) -> None:
        profile = profile_rows(["a"], [["1"], ["2"]])
        self.assertEqual(render_length_stats(profile), "")

    def test_histograms_only_for_numeric_columns(self) -> None:
        rendered = render_histograms(self.profile)
        self.assertIn("price", rendered)
        self.assertNotIn("city", rendered)
        self.assertIn(BAR_FULL, rendered)

    def test_top_values_table(self) -> None:
        rendered = render_top_values(self.profile)
        self.assertIn("London", rendered)
        self.assertIn("SHARE", rendered)

    def test_top_values_empty_for_numeric_only(self) -> None:
        profile = profile_rows(["a"], [["1"], ["2"]])
        self.assertEqual(render_top_values(profile), "")

    def test_correlation_matrix(self) -> None:
        rendered = render_correlation(self.profile)
        self.assertIn("+1.00", rendered)

    def test_correlation_missing(self) -> None:
        profile = profile_rows(["a"], [["x"], ["y"]])
        self.assertIn("at least two numeric columns", render_correlation(profile))

    def test_correlation_disabled_message(self) -> None:
        profile = profile_rows(["a", "b"], [["1", "2"], ["2", "4"], ["3", "6"]], correlation=False)
        self.assertIn("--no-correlation", render_correlation(profile))

    def test_fact_rows(self) -> None:
        rows = dict(fact_rows(self.profile))
        self.assertEqual(rows["rows"], "4")
        self.assertIn("grade", rows["quality"])

    def test_report_contains_every_section(self) -> None:
        rendered = render_report(self.profile)
        for heading in [
            "csv-insight",
            "columns",
            "numeric statistics",
            "string lengths",
            "histograms",
            "top values",
            "correlation (pearson)",
        ]:
            self.assertIn(heading, rendered)
        self.assertNotIn("\x1b[", rendered)

    def test_report_lists_warnings(self) -> None:
        profile = profile_rows(["a", "b"], [["1", ""], ["2", ""]])
        self.assertIn("warnings", render_report(profile))
        self.assertIn("entirely empty", render_report(profile))

    def test_report_marks_sampled_confidence(self) -> None:
        profile = profile_rows(["a"], [["1"], ["2"], ["x"]], sample_size=2)
        self.assertIn("type decided from a sample", render_report(profile))

    def test_report_for_truncated_file(self) -> None:
        profile = profile_rows(["a"], [["1"]], truncated=True)
        self.assertIn("row limit reached", render_report(profile))


class JsonTests(unittest.TestCase):
    def test_json_is_valid_and_complete(self) -> None:
        rendered = render_json(sample_profile())
        payload = json.loads(rendered)
        self.assertEqual(payload["file"], "sample.csv")
        self.assertEqual(payload["rows"], 4)
        self.assertEqual(len(payload["column_profiles"]), 4)
        self.assertIn("correlation", payload)

    def test_json_has_no_ansi_codes(self) -> None:
        self.assertNotIn("\x1b", render_json(sample_profile()))

    def test_json_handles_unicode(self) -> None:
        profile = profile_rows(["名前"], [["Ada"], ["Grâce"]])
        payload = json.loads(render_json(profile))
        self.assertEqual(payload["column_profiles"][0]["name"], "名前")


class MarkdownTests(unittest.TestCase):
    def test_markdown_structure(self) -> None:
        rendered = render_markdown(sample_profile())
        self.assertTrue(rendered.startswith("# CSV profile: sample.csv"))
        self.assertIn("## Columns", rendered)
        self.assertIn("## Numeric statistics", rendered)
        self.assertIn("## Correlation (Pearson)", rendered)
        self.assertIn("| Column | Type |", rendered)

    def test_markdown_histogram_block(self) -> None:
        rendered = render_markdown(sample_profile())
        self.assertIn("## Histograms", rendered)
        self.assertIn("```", rendered)

    def test_markdown_without_numeric_or_text_columns(self) -> None:
        rendered = render_markdown(profile_rows([], []))
        self.assertIn("# CSV profile", rendered)
        self.assertIn("_not computed", rendered)

    def test_markdown_warnings(self) -> None:
        profile = profile_rows(["a", "b"], [["1", ""], ["2", ""]])
        self.assertIn("## Warnings", render_markdown(profile))

    def test_markdown_ends_with_newline(self) -> None:
        self.assertTrue(render_markdown(sample_profile()).endswith("\n"))


class FixtureRenderTests(unittest.TestCase):
    def test_clean_fixture_report(self) -> None:
        rendered = render_report(profile_document(load(data_path("clean.csv"))))
        self.assertIn("clean.csv", rendered)
        self.assertIn("grade A", rendered)
        self.assertIn("Ada Lovelace", rendered)


def profile_document(document):
    from csv_insight.profile import profile_document as build

    return build(document)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
