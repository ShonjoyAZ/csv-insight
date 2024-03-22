"""Tests for csv_insight.cli: subcommands, formats, exit codes."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from csv_insight.cli import EXIT_ERROR, EXIT_OK, EXIT_USAGE, main

from .support import data_path


def run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(argument) for argument in argv])
    return code, out.getvalue(), err.getvalue()


class ProfileOutputTests(unittest.TestCase):
    def setUp(self) -> None:
        self.code, self.out, self.err = run_cli("profile", data_path("clean.csv"))

    def test_exit_code(self) -> None:
        self.assertEqual(self.code, EXIT_OK)
        self.assertEqual(self.err, "")

    def test_report_sections(self) -> None:
        for heading in ["csv-insight", "columns", "numeric statistics", "correlation"]:
            self.assertIn(heading, self.out)

    def test_report_shows_file_facts(self) -> None:
        self.assertIn("clean.csv", self.out)
        self.assertIn("utf-8", self.out)
        self.assertIn("(comma)", self.out)
        self.assertIn("12", self.out)

    def test_inferred_types_are_visible(self) -> None:
        self.assertIn("integer", self.out)
        self.assertIn("float", self.out)
        self.assertIn("string", self.out)

    def test_histogram_bars_are_rendered(self) -> None:
        self.assertIn("█", self.out)

    def test_report_is_a_single_document(self) -> None:
        self.assertFalse(self.out.startswith("\n"))
        self.assertTrue(self.out.endswith("\n"))


class JsonOutputTests(unittest.TestCase):
    def test_profile_json(self) -> None:
        code, out, _ = run_cli("profile", data_path("clean.csv"), "--json")
        payload = json.loads(out)
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["rows"], 12)
        self.assertEqual(payload["columns"], 6)
        self.assertEqual(payload["grade"], "A")
        self.assertEqual(len(payload["column_profiles"]), 6)
        self.assertIn("matrix", payload["correlation"])

    def test_json_column_shape(self) -> None:
        _, out, _ = run_cli("profile", data_path("clean.csv"), "--json")
        column = json.loads(out)["column_profiles"][3]
        self.assertEqual(column["name"], "age")
        self.assertEqual(column["type"], "integer")
        self.assertEqual(column["null_count"], 0)

    def test_no_correlation_flag(self) -> None:
        code, out, _ = run_cli("profile", data_path("clean.csv"), "--json", "--no-correlation")
        payload = json.loads(out)
        self.assertEqual(code, EXIT_OK)
        self.assertIsNone(payload["correlation"])

    def test_no_correlation_in_report(self) -> None:
        _, out, _ = run_cli("profile", data_path("clean.csv"), "--no-correlation")
        self.assertIn("--no-correlation", out)


class MarkdownOutputTests(unittest.TestCase):
    def test_markdown_report(self) -> None:
        code, out, _ = run_cli("profile", data_path("clean.csv"), "--markdown")
        self.assertEqual(code, EXIT_OK)
        self.assertTrue(out.startswith("# CSV profile: clean.csv"))
        self.assertIn("## Columns", out)
        self.assertIn("| Column | Type |", out)


class ColumnSubcommandTests(unittest.TestCase):
    def test_columns_table(self) -> None:
        code, out, _ = run_cli("columns", data_path("mixed.csv"))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("5 rows × 4 columns", out)
        self.assertIn("boolean", out)

    def test_columns_json(self) -> None:
        code, out, _ = run_cli("columns", data_path("clean.csv"), "--json")
        payload = json.loads(out)
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(payload["rows"], 12)
        self.assertEqual(payload["columns"][0]["name"], "id")
        self.assertEqual(payload["columns"][0]["type"], "integer")

    def test_columns_markdown(self) -> None:
        code, out, _ = run_cli("columns", data_path("clean.csv"), "--markdown")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("| Column | Type | Confidence |", out)

    def test_columns_warns_on_stderr(self) -> None:
        code, _, err = run_cli("columns", data_path("ragged.csv"))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("header width", err)


