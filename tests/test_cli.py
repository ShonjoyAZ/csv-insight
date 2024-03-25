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


class OptionTests(unittest.TestCase):
    def test_max_rows(self) -> None:
        _, out, _ = run_cli("profile", data_path("clean.csv"), "--max-rows", "3", "--json")
        payload = json.loads(out)
        self.assertEqual(payload["rows"], 3)
        self.assertTrue(payload["truncated"])

    def test_delimiter_override(self) -> None:
        _, out, _ = run_cli("profile", data_path("clean.csv"), "--delimiter", ";", "--json")
        payload = json.loads(out)
        self.assertEqual(payload["columns"], 1, "with ';' the whole line is one column")

    def test_delimiter_option_accepts_tab_keyword(self) -> None:
        code, out, _ = run_cli("profile", data_path("clean.csv"), "--delimiter", "tab", "--json")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(json.loads(out)["columns"], 1)

    def test_no_header(self) -> None:
        _, out, _ = run_cli("profile", data_path("headerless.csv"), "--json")
        payload = json.loads(out)
        self.assertEqual([column["name"] for column in payload["column_profiles"]],
                         ["column_1", "column_2", "column_3"])
        self.assertEqual(payload["rows"], 3)

    def test_no_header_override_on_headered_file(self) -> None:
        _, out, _ = run_cli("profile", data_path("clean.csv"), "--no-header", "--json")
        payload = json.loads(out)
        self.assertEqual(payload["rows"], 13)
        self.assertEqual(payload["column_profiles"][0]["name"], "column_1")

    def test_encoding_override(self) -> None:
        _, out, _ = run_cli("profile", data_path("bom.csv"), "--encoding", "utf-8", "--json")
        payload = json.loads(out)
        self.assertEqual(payload["encoding"], "utf-8")

    def test_sample_size_marks_confidence(self) -> None:
        _, out, _ = run_cli("profile", data_path("clean.csv"), "--sample", "3", "--json")
        payload = json.loads(out)
        self.assertTrue(payload["column_profiles"][0]["sampled"])

    def test_buckets_option(self) -> None:
        _, out, _ = run_cli("profile", data_path("clean.csv"), "--buckets", "3", "--json")
        column = json.loads(out)["column_profiles"][3]
        self.assertLessEqual(len(column["histogram"]), 3)

    def test_top_option(self) -> None:
        _, out, _ = run_cli("profile", data_path("clean.csv"), "--top", "2", "--json")
        city = json.loads(out)["column_profiles"][5]
        self.assertEqual(len(city["top_values"]), 2)


class FixtureCliTests(unittest.TestCase):
    def test_ragged_fixture_reports_warnings(self) -> None:
        code, out, _ = run_cli("profile", data_path("ragged.csv"))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("header width", out)
        self.assertIn("warnings", out)

    def test_semicolon_fixture_detects_delimiter(self) -> None:
        _, out, _ = run_cli("profile", data_path("semicolon.csv"), "--json")
        payload = json.loads(out)
        self.assertEqual(payload["delimiter"], ";")
        self.assertEqual(payload["delimiter_name"], "semicolon")

    def test_quoted_newline_fixture(self) -> None:
        code, out, _ = run_cli("profile", data_path("quoted_newlines.csv"), "--json")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(json.loads(out)["rows"], 3)

    def test_empty_file_is_a_valid_report(self) -> None:
        code, out, _ = run_cli("profile", data_path("empty.csv"))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("rows", out)
        self.assertIn("no data rows", out)

    def test_empty_file_json(self) -> None:
        code, out, _ = run_cli("profile", data_path("empty.csv"), "--json")
        payload = json.loads(out)
        self.assertEqual((code, payload["rows"], payload["columns"]), (EXIT_OK, 0, 0))

    def test_bom_fixture(self) -> None:
        _, out, _ = run_cli("columns", data_path("bom.csv"), "--json")
        payload = json.loads(out)
        self.assertEqual(payload["columns"][0]["name"], "id")
        self.assertEqual(payload["columns"][0]["type"], "integer")

    def test_dates_fixture(self) -> None:
        _, out, _ = run_cli("profile", data_path("dates.csv"), "--json")
        payload = json.loads(out)
        types = {column["name"]: column["type"] for column in payload["column_profiles"]}
        self.assertEqual(types["date"], "date")


class ErrorTests(unittest.TestCase):
    def test_missing_file(self) -> None:
        code, out, err = run_cli("profile", "/nonexistent/nope.csv")
        self.assertEqual(code, EXIT_ERROR)
        self.assertEqual(out, "")
        self.assertIn("no such file", err)

    def test_directory_instead_of_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = run_cli("profile", tmp)
            self.assertEqual(code, EXIT_ERROR)
            self.assertIn("not a regular file", err)

    def test_no_arguments_prints_help(self) -> None:
        code, out, _ = run_cli()
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("usage: csv-insight", out)

    def test_unknown_command(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as ctx:
                main(["nonsense"])
        self.assertEqual(ctx.exception.code, EXIT_USAGE)
        self.assertIn("invalid choice", err.getvalue())

    def test_version_flag(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as ctx:
                main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertEqual(out.getvalue().strip(), "csv-insight 1.6.0")

    def test_negative_max_rows_is_a_usage_error(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as ctx:
                main(["profile", str(data_path("clean.csv")), "--max-rows", "-1"])
        self.assertEqual(ctx.exception.code, EXIT_USAGE)
        self.assertIn("must not be negative", err.getvalue())

    def test_zero_sample_is_a_usage_error(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                main(["profile", str(data_path("clean.csv")), "--sample", "0"])
        self.assertEqual(ctx.exception.code, EXIT_USAGE)

    def test_bad_delimiter_is_a_usage_error(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as ctx:
                main(["profile", str(data_path("clean.csv")), "--delimiter", ";;"])
        self.assertEqual(ctx.exception.code, EXIT_USAGE)
        self.assertIn("single character", err.getvalue())

    def test_json_and_markdown_are_mutually_exclusive(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                main(["profile", str(data_path("clean.csv")), "--json", "--markdown"])
        self.assertEqual(ctx.exception.code, EXIT_USAGE)


class CliPathTests(unittest.TestCase):
    def test_accepts_relative_and_absolute_paths(self) -> None:
        code, _, _ = run_cli("profile", Path(data_path("clean.csv")))
        self.assertEqual(code, EXIT_OK)

    def test_output_goes_to_stdout_only(self) -> None:
        _, out, err = run_cli("profile", data_path("clean.csv"), "--json")
        self.assertTrue(out.startswith("{"))
        self.assertEqual(err, "")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
