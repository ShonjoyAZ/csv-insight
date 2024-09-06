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


