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


def bar(count: int, maximum: int, width: int = DEFAULT_BAR_WIDTH) -> str:
    """A solid bar proportional to ``count``, never shorter than one block."""
    if maximum <= 0:
        return ""
    filled = max(1, round(count / maximum * width)) if count else 0
    return BAR_FULL * filled + BAR_EMPTY * (width - filled)


def thousands(value: int) -> str:
    """Format a count with thin separators: ``1200`` → ``1,200``."""
    return f"{value:,}"


def _clamp(text: str, width: int = MAX_CELL) -> str:
    flat = " ".join(str(text).split())
    if len(flat) <= width:
        return flat
    return flat[: width - 1] + "…"


