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


