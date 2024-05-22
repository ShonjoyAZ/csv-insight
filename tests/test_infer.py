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


class ScalarParserTests(unittest.TestCase):
    def test_parse_boolean(self) -> None:
        for truthy in ["true", "TRUE", "Yes", "y", "T"]:
            self.assertIs(parse_boolean(truthy), True, truthy)
        for falsy in ["false", "No", "n", "F"]:
            self.assertIs(parse_boolean(falsy), False, falsy)
        for other in ["1", "0", "maybe", "", "yes please"]:
            self.assertIsNone(parse_boolean(other), other)

    def test_parse_integer(self) -> None:
        self.assertEqual(parse_integer("42"), 42)
        self.assertEqual(parse_integer("-7"), -7)
        self.assertEqual(parse_integer("+3"), 3)
        for other in ["3.5", "1e3", "", "12a", "1 000"]:
            self.assertIsNone(parse_integer(other), other)

    def test_parse_float(self) -> None:
        self.assertEqual(parse_float("3.5"), 3.5)
        self.assertEqual(parse_float("1e3"), 1000.0)
        self.assertEqual(parse_float("-0.25"), -0.25)
        for other in ["", "nan", "inf", "-infinity", "abc"]:
            self.assertIsNone(parse_float(other), other)

    def test_parse_date(self) -> None:
        self.assertEqual(parse_date("2026-01-05").year, 2026)
        self.assertEqual(parse_date("2026/01/05").month, 1)
        self.assertEqual(parse_date("05 Jan 2026").day, 5)
        self.assertEqual(parse_date("January 05, 2026").day, 5)
        self.assertEqual(parse_date("2026-01-05T10:30:00").hour, 10)
        self.assertIsNone(parse_date("not a date"))
        self.assertIsNone(parse_date(""))

    def test_all_date_formats_parse_their_own_example(self) -> None:
        examples = {
            "%Y-%m-%d": "2026-01-05",
            "%Y/%m/%d": "2026/01/05",
            "%Y-%m-%dT%H:%M:%S": "2026-01-05T10:30:00",
            "%Y-%m-%d %H:%M:%S": "2026-01-05 10:30:00",
            "%d %b %Y": "05 Jan 2026",
            "%d %B %Y": "05 January 2026",
            "%b %d, %Y": "Jan 05, 2026",
            "%B %d, %Y": "January 05, 2026",
        }
        for pattern in DATE_FORMATS:
            if pattern in examples:
                self.assertIsNotNone(parse_date(examples[pattern]), pattern)

    def test_is_null(self) -> None:
        self.assertTrue(is_null(""))
        self.assertTrue(is_null("   "))
        self.assertTrue(is_null(None))
        self.assertFalse(is_null("0"))

    def test_matches(self) -> None:
        self.assertTrue(matches("12", ColumnType.INTEGER))
        self.assertTrue(matches("12", ColumnType.FLOAT))
        self.assertFalse(matches("12", ColumnType.BOOLEAN))
        self.assertTrue(matches("anything", ColumnType.STRING))

    def test_coerce(self) -> None:
        self.assertEqual(coerce("12", ColumnType.INTEGER), 12.0)
        self.assertIs(coerce("yes", ColumnType.BOOLEAN), True)
        self.assertEqual(coerce("2026-01-05", ColumnType.DATE), "2026-01-05T00:00:00")
        self.assertEqual(coerce("text", ColumnType.STRING), "text")
        self.assertIsNone(coerce("n/a", ColumnType.INTEGER))


class ColumnTypeTests(unittest.TestCase):
    def test_numeric_membership(self) -> None:
        self.assertTrue(ColumnType.INTEGER.is_numeric)
        self.assertTrue(ColumnType.FLOAT.is_numeric)
        self.assertFalse(ColumnType.DATE.is_numeric)
        self.assertFalse(ColumnType.STRING.is_numeric)

    def test_values_are_lowercase_names(self) -> None:
        self.assertEqual(ColumnType.BOOLEAN.value, "boolean")
        self.assertEqual(ColumnType.DATE.value, "date")


