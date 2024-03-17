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


