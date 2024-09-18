"""Tests for csv_insight.reader: detection, headers and row iteration."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from csv_insight.reader import (
    CsvError,
    CsvReader,
    Dialect,
    detect_encoding,
    load,
    looks_like_header,
    normalize_headers,
    sniff_dialect,
)

from .support import data_path


class EncodingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def write(self, name: str, payload: bytes) -> Path:
        path = self.dir / name
        path.write_bytes(payload)
        return path

    def test_plain_utf8(self) -> None:
        path = self.write("a.csv", "name\nÜnïcode\n".encode())
        self.assertEqual(detect_encoding(path), "utf-8")

    def test_bom_is_detected(self) -> None:
        path = self.write("b.csv", b"\xef\xbb\xbfid,name\n1,Ada\n")
        self.assertEqual(detect_encoding(path), "utf-8-sig")

    def test_utf16_bom_is_detected(self) -> None:
        path = self.write("c.csv", "id\n1\n".encode("utf-16"))
        self.assertEqual(detect_encoding(path), "utf-16")

    def test_latin1_fallback(self) -> None:
        path = self.write("d.csv", b"name\nJos\xe9\n")
        self.assertEqual(detect_encoding(path), "latin-1")

    def test_empty_file_is_utf8(self) -> None:
        path = self.write("e.csv", b"")
        self.assertEqual(detect_encoding(path), "utf-8")

    def test_sample_cut_mid_sequence_still_reads_utf8(self) -> None:
        payload = "name\n" + ("é" * 40_000) + "\n"
        path = self.write("f.csv", payload.encode())
        self.assertEqual(detect_encoding(path), "utf-8")

    def test_reader_latin1_round_trip(self) -> None:
        path = self.write("g.csv", b"name\nJos\xe9\n")
        document = load(path)
        self.assertEqual(document.encoding, "latin-1")
        self.assertEqual(document.rows, (("José",),))


class SniffTests(unittest.TestCase):
    def test_comma_and_header(self) -> None:
        dialect = sniff_dialect("id,name\n1,Ada\n2,Grace\n")
        self.assertEqual(dialect.delimiter, ",")
        self.assertTrue(dialect.has_header)
        self.assertEqual(dialect.delimiter_name, "comma")

    def test_semicolon(self) -> None:
        self.assertEqual(sniff_dialect("id;name\n1;Ada\n2;Grace\n").delimiter, ";")

    def test_tab(self) -> None:
        self.assertEqual(sniff_dialect("id\tname\n1\tAda\n2\tGrace\n").delimiter, "\t")

    def test_pipe_name(self) -> None:
        dialect = sniff_dialect("id|name\n1|Ada\n2|Grace\n")
        self.assertEqual(dialect.delimiter, "|")
        self.assertEqual(dialect.delimiter_name, "pipe")

    def test_empty_sample_uses_default(self) -> None:
        self.assertEqual(sniff_dialect(""), Dialect())

    def test_numeric_first_row_means_no_header(self) -> None:
        self.assertFalse(looks_like_header([["1", "Ada"], ["2", "Grace"]]))

    def test_text_first_row_means_header(self) -> None:
        self.assertTrue(looks_like_header([["id", "name"], ["1", "Ada"]]))

    def test_single_row_is_treated_as_header(self) -> None:
        self.assertTrue(looks_like_header([["id", "name"]]))

    def test_empty_rows(self) -> None:
        self.assertTrue(looks_like_header([]))

    def test_blank_first_row_is_data(self) -> None:
        self.assertFalse(looks_like_header([["", ""], ["1", "2"]]))

    def test_date_first_row_is_data(self) -> None:
        self.assertFalse(looks_like_header([["2026-01-05", "x"], ["2026-01-06", "y"]]))

    def test_headerless_fixture_is_detected(self) -> None:
        document = load(data_path("headerless.csv"))
        self.assertFalse(document.dialect.has_header)
        self.assertEqual(document.headers, ("column_1", "column_2", "column_3"))


class HeaderNormalizationTests(unittest.TestCase):
    def test_strips_bom_and_whitespace(self) -> None:
        self.assertEqual(normalize_headers(["\ufeffid ", " name"]), ("id", "name"))

    def test_blanks_become_positional_names(self) -> None:
        self.assertEqual(normalize_headers(["id", "", "  "]), ("id", "column_2", "column_3"))

    def test_duplicates_are_suffixed(self) -> None:
        self.assertEqual(normalize_headers(["id", "id", "ID"]), ("id", "id_2", "ID_3"))

    def test_collapses_internal_whitespace_and_newlines(self) -> None:
        self.assertEqual(normalize_headers(["first\nname", "a   b"]), ("first name", "a b"))


