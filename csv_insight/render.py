"""Rendering: unicode tables, bar histograms, JSON and Markdown.

Rendering is kept separate from profiling so the same :class:`DatasetProfile`
can feed a terminal, a Markdown document or a JSON consumer.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Sequence

from .profile import ColumnProfile, DatasetProfile, format_number
from .infer import ColumnType

BAR_BLOCKS = "▁▂▃▄▅▆▇█"
BAR_FULL = "█"
BAR_EMPTY = "·"
DEFAULT_BAR_WIDTH = 20
MAX_CELL = 34


