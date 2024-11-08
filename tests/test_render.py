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


