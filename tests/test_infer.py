"""Tests for csv_insight.infer: parsers, type detection and confidence."""

from __future__ import annotations

import unittest

from csv_insight.infer import (
    DATE_FORMATS,
    ColumnType,
    TypeDetector,
    TypeGuess,
    coerce,
    infer_column,
    is_null,
    matches,
    parse_boolean,
    parse_date,
    parse_float,
    parse_integer,
)


