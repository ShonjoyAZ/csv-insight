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


def box_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    align_right: Collection[int] = (),
) -> str:
    """Draw a table with box-drawing characters."""
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def line(left: str, middle: str, right: str, fill: str = "─") -> str:
        return left + middle.join(fill * (width + 2) for width in widths) + right

    def cells(values: Sequence[str]) -> str:
        padded = [
            value.rjust(widths[index]) if index in align_right else value.ljust(widths[index])
            for index, value in enumerate(values)
        ]
        return "│ " + " │ ".join(padded) + " │"

    output = [line("╭", "┬", "╮"), cells(headers), line("├", "┼", "┤")]
    output.extend(cells(row) for row in rows)
    output.append(line("╰", "┴", "╯"))
    return "\n".join(output)


def _percentage(value: float) -> str:
    return f"{value:.1f}%"


def _format_value(value: float | str | None) -> str:
    if value is None:
        return "-"
    if isinstance(value, str):
        return _clamp(value, 18)
    return format_number(value)


def column_rows(profile: DatasetProfile) -> list[list[str]]:
    """Rows for the main column table."""
    rows = []
    for column in profile.columns:
        nulls = f"{thousands(column.null_count)} ({_percentage(column.null_pct)})"
        distinct = thousands(column.distinct) + ("+" if column.distinct_truncated else "")
        confidence = f"{column.confidence:.2f}" + ("*" if column.sampled else "")
        rows.append(
            [
                _clamp(column.name, 22),
                column.type.value,
                confidence,
                nulls,
                distinct,
                f"{column.quality_score:.1f}",
            ]
        )
    return rows


def render_columns(profile: DatasetProfile) -> str:
    """Just the column summary table."""
    if not profile.columns:
        return "no columns found"
    return box_table(
        ["COLUMN", "TYPE", "CONF", "NULLS", "DISTINCT", "QUALITY"],
        column_rows(profile),
        align_right=(2, 5),
    )


def render_numeric_stats(profile: DatasetProfile) -> str:
    """Statistics table for numeric columns."""
    numeric = [column for column in profile.columns if column.is_numeric and column.non_null]
    if not numeric:
        return ""
    rows = [
        [
            _clamp(column.name, 22),
            _format_value(column.min_value),
            _format_value(column.max_value),
            "-" if column.mean is None else format_number(column.mean),
            "-" if column.median is None else format_number(column.median),
            "-" if column.stdev is None else format_number(column.stdev),
            f"{thousands(column.outlier_count)} ({_percentage(column.outlier_pct)})",
        ]
        for column in numeric
    ]
    return box_table(
        ["COLUMN", "MIN", "MAX", "MEAN", "MEDIAN", "STDEV", "OUTLIERS"],
        rows,
        align_right=(1, 2, 3, 4, 5, 6),
    )


def render_length_stats(profile: DatasetProfile) -> str:
    """String length table for non-numeric columns."""
    textual = [
        column
        for column in profile.columns
        if not column.is_numeric and column.min_length is not None
    ]
    if not textual:
        return ""
    rows = [
        [
            _clamp(column.name, 22),
            str(column.min_length),
            str(column.max_length),
            "-" if column.mean_length is None else format_number(column.mean_length),
        ]
        for column in textual
    ]
    return box_table(
        ["COLUMN", "MIN LEN", "MAX LEN", "MEAN LEN"], rows, align_right=(1, 2, 3)
    )


def render_histograms(profile: DatasetProfile, *, width: int = DEFAULT_BAR_WIDTH) -> str:
    """One bar chart per numeric column."""
    blocks: list[str] = []
    for column in profile.columns:
        if not column.is_numeric or not column.histogram:
            continue
        maximum = max(count for _, count in column.histogram) or 1
        lines = [f"{column.name}  ({column.type.value})"]
        label_width = max(len(label) for label, _ in column.histogram)
        for label, count in column.histogram:
            lines.append(
                f"  {label.rjust(label_width)}  {bar(count, maximum, width)}  {thousands(count)}"
            )
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def render_top_values(profile: DatasetProfile) -> str:
    """Most frequent values for the non-numeric columns, as one table."""
    rows: list[list[str]] = []
    for column in profile.columns:
        if column.is_numeric or not column.top_values:
            continue
        for value, count in column.top_values:
            share = round(100.0 * count / column.non_null, 1) if column.non_null else 0.0
            rows.append(
                [_clamp(column.name, 18), _clamp(value, 28), thousands(count), _percentage(share)]
            )
    if not rows:
        return ""
    return box_table(
        ["COLUMN", "VALUE", "COUNT", "SHARE"], rows, align_right=(2, 3)
    )


def render_correlation(profile: DatasetProfile) -> str:
    """Correlation matrix, or a note explaining why there is none."""
    table = profile.correlation
    if table is None:
        numeric = sum(1 for column in profile.columns if column.is_numeric)
        if numeric < 2:
            return "not computed (needs at least two numeric columns)"
        return "not computed (--no-correlation)"
    headers = ["", *(_clamp(name, 10) for name in table.columns)]
    rows = []
    for index, name in enumerate(table.columns):
        values = [
            "-" if value is None else f"{value:+.2f}" for value in table.values[index]
        ]
        rows.append([_clamp(name, 10), *values])
    return box_table(headers, rows, align_right=tuple(range(1, len(headers))))


def fact_rows(profile: DatasetProfile) -> list[list[str]]:
    """The header block: file facts and the overall score."""
    rows = [
        ["file", str(profile.path)],
        ["encoding", profile.encoding],
        ["delimiter", f"{profile.delimiter!r} ({profile.delimiter_name})"],
        ["rows", thousands(profile.row_count)],
        ["columns", thousands(profile.column_count)],
        ["ragged rows", thousands(profile.ragged_rows)],
        ["duplicate rows", thousands(profile.duplicate_rows)],
        ["quality", f"{profile.quality_score:.1f} / 100 (grade {profile.grade})"],
    ]
    if profile.truncated:
        rows.append(["note", "row limit reached; profile covers a prefix of the file"])
    return rows


RULE_WIDTH = 64


def section(title: str) -> str:
    """A titled rule, padded to a consistent width."""
    head = f"── {title} "
    return head + "─" * max(3, RULE_WIDTH - len(head))


def render_report(profile: DatasetProfile) -> str:
    """The full terminal report."""
    sections: list[str] = [
        f"csv-insight · {profile.path.name}",
        box_table(["FIELD", "VALUE"], fact_rows(profile)),
        "",
        section("columns"),
        render_columns(profile),
    ]

    numeric = render_numeric_stats(profile)
    if numeric:
        sections += ["", section("numeric statistics"), numeric]

    lengths = render_length_stats(profile)
    if lengths:
        sections += ["", section("string lengths"), lengths]

    histograms = render_histograms(profile)
    if histograms:
        sections += ["", section("histograms"), histograms]

    tops = render_top_values(profile)
    if tops:
        sections += ["", section("top values"), tops]

    sections += ["", section("correlation (pearson)"), render_correlation(profile)]

    if profile.warnings:
        sections += ["", section("warnings")]
        sections += [f"  ! {message}" for message in profile.warnings]

    if any(column.sampled for column in profile.columns):
        sections += ["", "* type decided from a sample, confidence verified on every value"]

    return "\n".join(sections)


def render_json(profile: DatasetProfile) -> str:
    """Machine-readable output."""
    return json.dumps(profile.to_dict(), indent=2, ensure_ascii=False)


def _markdown_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def render_markdown(profile: DatasetProfile) -> str:
    """A Markdown report with the same content as the terminal view."""
    parts: list[str] = [
        f"# CSV profile: {profile.path.name}",
        "",
        f"- **File:** `{profile.path}`",
        f"- **Encoding:** {profile.encoding}",
        f"- **Delimiter:** `{profile.delimiter}` ({profile.delimiter_name})",
        f"- **Rows:** {thousands(profile.row_count)}",
        f"- **Columns:** {thousands(profile.column_count)}",
        f"- **Ragged rows:** {thousands(profile.ragged_rows)}",
        f"- **Duplicate rows:** {thousands(profile.duplicate_rows)}",
        f"- **Quality:** {profile.quality_score:.1f} / 100 (grade {profile.grade})",
        "",
        "## Columns",
        "",
        _markdown_table(
            ["Column", "Type", "Confidence", "Nulls", "Distinct", "Quality"],
            column_rows(profile),
        ),
    ]

    numeric = [column for column in profile.columns if column.is_numeric and column.non_null]
    if numeric:
        parts += [
            "",
            "## Numeric statistics",
            "",
            _markdown_table(
                ["Column", "Min", "Max", "Mean", "Median", "Stdev", "Outliers"],
                [
                    [
                        column.name,
                        _format_value(column.min_value),
                        _format_value(column.max_value),
                        "-" if column.mean is None else format_number(column.mean),
                        "-" if column.median is None else format_number(column.median),
                        "-" if column.stdev is None else format_number(column.stdev),
                        thousands(column.outlier_count),
                    ]
                    for column in numeric
                ],
            ),
        ]

    textual = [c for c in profile.columns if not c.is_numeric and c.min_length is not None]
    if textual:
        parts += [
            "",
            "## String lengths",
            "",
            _markdown_table(
                ["Column", "Min length", "Max length", "Mean length"],
                [
                    [
                        column.name,
                        str(column.min_length),
                        str(column.max_length),
                        "-" if column.mean_length is None else format_number(column.mean_length),
                    ]
                    for column in textual
                ],
            ),
        ]

    histograms = render_histograms(profile)
    if histograms:
        parts += ["", "## Histograms", "", "```", histograms, "```"]

    tops = render_top_values(profile)
    if tops:
        parts += ["", "## Top values", ""]
        parts += [f"- {line}" for line in tops.splitlines()]

    parts += ["", "## Correlation (Pearson)", ""]
    table = profile.correlation
    if table is None:
        parts.append(f"_{render_correlation(profile)}_")
    else:
        headers = ["", *table.columns]
        rows = [
            [
                name,
                *["-" if value is None else f"{value:+.2f}" for value in table.values[index]],
            ]
            for index, name in enumerate(table.columns)
        ]
        parts.append(_markdown_table(headers, rows))

    if profile.warnings:
        parts += ["", "## Warnings", ""]
        parts += [f"- {message}" for message in profile.warnings]

    return "\n".join(parts) + "\n"


def column_type_note(column: ColumnProfile) -> str:
    """Short explanation of what the inferred type means for this column."""
    if column.type is ColumnType.INTEGER:
        return "whole numbers"
    if column.type is ColumnType.FLOAT:
        return "decimal numbers"
    if column.type is ColumnType.BOOLEAN:
        return "true/false or yes/no"
    if column.type is ColumnType.DATE:
        return "parsed as a date or datetime"
    return "free text"
