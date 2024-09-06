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


