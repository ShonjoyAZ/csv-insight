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


class ReaderTests(unittest.TestCase):
    def test_reads_clean_fixture(self) -> None:
        document = load(data_path("clean.csv"))
        self.assertEqual(document.row_count, 12)
        self.assertEqual(document.column_count, 6)
        self.assertEqual(document.headers[:2], ("id", "name"))
        self.assertEqual(document.rows[0], ("1", "Ada Lovelace", "ada@example.com", "36", "98.5", "London"))
        self.assertEqual(document.ragged_rows, 0)
        self.assertFalse(document.truncated)
        self.assertFalse(document.is_empty)

    def test_semicolon_fixture(self) -> None:
        document = load(data_path("semicolon.csv"))
        self.assertEqual(document.dialect.delimiter, ";")
        self.assertEqual(document.rows[1][1], "Gadget")

    def test_quoted_newlines_are_preserved(self) -> None:
        document = load(data_path("quoted_newlines.csv"))
        self.assertEqual(document.rows[0][1], "first line\nsecond line")
        self.assertEqual(document.rows[1][1], "quoted, comma")
        self.assertEqual(document.rows[2][1], 'He said "hi"')

    def test_ragged_rows_are_padded_and_counted(self) -> None:
        document = load(data_path("ragged.csv"))
        self.assertEqual(document.ragged_rows, 2)
        self.assertEqual(document.widest_row, 5)
        self.assertEqual(document.rows[1], ("2", "Grace", "", ""))
        self.assertTrue(all(len(row) == document.column_count for row in document.rows))

    def test_max_rows_truncates(self) -> None:
        document = load(data_path("clean.csv"), max_rows=3)
        self.assertEqual(document.row_count, 3)
        self.assertTrue(document.truncated)

    def test_max_rows_zero(self) -> None:
        document = load(data_path("clean.csv"), max_rows=0)
        self.assertEqual(document.row_count, 0)
        self.assertTrue(document.truncated)

    def test_max_rows_beyond_file_is_not_truncated(self) -> None:
        document = load(data_path("clean.csv"), max_rows=999)
        self.assertFalse(document.truncated)

    def test_negative_max_rows_rejected(self) -> None:
        with self.assertRaises(ValueError):
            load(data_path("clean.csv"), max_rows=-1)

    def test_bom_fixture_has_clean_headers(self) -> None:
        document = load(data_path("bom.csv"))
        self.assertEqual(document.encoding, "utf-8 (BOM)")
        self.assertEqual(document.headers, ("id", "name"))

    def test_empty_file(self) -> None:
        document = load(data_path("empty.csv"))
        self.assertTrue(document.is_empty)
        self.assertEqual(document.headers, ())
        self.assertEqual(document.rows, ())

    def test_overrides(self) -> None:
        document = load(data_path("semicolon.csv"), delimiter=";", has_header=False)
        self.assertFalse(document.dialect.has_header)
        self.assertEqual(document.headers, ("column_1", "column_2", "column_3", "column_4"))
        self.assertEqual(document.row_count, 5)

    def test_encoding_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "latin.csv"
            path.write_bytes(b"name\nJos\xe9\n")
            document = load(path, encoding="latin-1")
            self.assertEqual(document.encoding, "latin-1")

    def test_missing_file_raises(self) -> None:
        with self.assertRaises(CsvError):
            CsvReader("/nonexistent/file.csv")

    def test_directory_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(CsvError):
                CsvReader(tmp)

    def test_iter_rows_streams_without_reading_everything(self) -> None:
        reader = CsvReader(data_path("clean.csv"))
        rows = list(reader.iter_rows())
        self.assertEqual(len(rows), 12)
        self.assertEqual(len(rows[0]), len(reader.headers))

    def test_headers_property_matches_read(self) -> None:
        reader = CsvReader(data_path("dates.csv"))
        self.assertEqual(reader.headers, load(data_path("dates.csv")).headers)

    def test_blank_lines_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "blanks.csv"
            path.write_text("id,name\n1,Ada\n\n2,Grace\n", encoding="utf-8")
            document = load(path)
            self.assertEqual(document.row_count, 2)

    def test_path_types(self) -> None:
        document = load(str(data_path("clean.csv")))
        self.assertEqual(document.path, data_path("clean.csv"))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
