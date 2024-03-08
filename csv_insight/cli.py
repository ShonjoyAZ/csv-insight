"""Command line interface for csv-insight."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .infer import DEFAULT_SAMPLE
from .profile import DatasetProfile, profile_document
from .reader import CsvError, CsvReader
from .render import render_columns, render_json, render_markdown, render_report

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


class CliError(RuntimeError):
    """A failure that ends the run with :data:`EXIT_ERROR`."""


def _non_negative(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{raw!r} is not an integer") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("must not be negative")
    return value


def _positive(raw: str) -> int:
    value = _non_negative(raw)
    if value == 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return value


def _delimiter(raw: str) -> str:
    text = raw.replace("\\t", "\t")
    if text.lower() == "tab":
        return "\t"
    if len(text) != 1:
        raise argparse.ArgumentTypeError("delimiter must be a single character (or 'tab')")
    return text


def build_parser() -> argparse.ArgumentParser:
    """Construct the argparse tree."""
    parser = argparse.ArgumentParser(
        prog="csv-insight",
        description="Profile CSV files: schema, nulls, statistics, histograms and quality.",
    )
    parser.add_argument("--version", action="version", version=f"csv-insight {__version__}")
    subparsers = parser.add_subparsers(dest="command", metavar="command")

    def add_file_options(target: argparse.ArgumentParser) -> None:
        target.add_argument("file", help="CSV file to inspect")
        target.add_argument("--encoding", help="force a text encoding (default: detect)")
        target.add_argument(
            "--delimiter", type=_delimiter, help="force a delimiter, e.g. ',' or 'tab'"
        )
        target.add_argument(
            "--no-header", action="store_true", help="treat the first row as data"
        )
        target.add_argument(
            "--max-rows", type=_non_negative, metavar="N", help="stop after N data rows"
        )

    def add_format_options(target: argparse.ArgumentParser) -> None:
        group = target.add_mutually_exclusive_group()
        group.add_argument("--json", action="store_true", help="machine-readable output")
        group.add_argument("--markdown", action="store_true", help="Markdown report")

    profile = subparsers.add_parser("profile", help="full profile of a CSV file")
    add_file_options(profile)
    add_format_options(profile)
    profile.add_argument(
        "--no-correlation", action="store_true", help="skip the Pearson correlation matrix"
    )
    profile.add_argument(
        "--sample",
        type=_positive,
        default=DEFAULT_SAMPLE,
        metavar="N",
        help=f"decide types from N values, verify the rest (default: {DEFAULT_SAMPLE})",
    )
    profile.add_argument(
        "--buckets", type=_positive, default=10, metavar="N", help="histogram buckets (default: 10)"
    )
    profile.add_argument(
        "--top", type=_positive, default=5, metavar="N", help="most frequent values per column"
    )
    profile.set_defaults(func=cmd_profile)

    columns = subparsers.add_parser("columns", help="column names, inferred types and completeness")
    add_file_options(columns)
    add_format_options(columns)
    columns.add_argument(
        "--sample",
        type=_positive,
        default=DEFAULT_SAMPLE,
        metavar="N",
        help=f"decide types from N values, verify the rest (default: {DEFAULT_SAMPLE})",
    )
    columns.set_defaults(func=cmd_columns)

    return parser


def _profile(args: argparse.Namespace) -> DatasetProfile:
    path = Path(args.file).expanduser()
    try:
        reader = CsvReader(
            path,
            encoding=getattr(args, "encoding", None),
            delimiter=getattr(args, "delimiter", None),
            has_header=False if getattr(args, "no_header", False) else None,
        )
        document = reader.read(max_rows=getattr(args, "max_rows", None))
    except CsvError as exc:
        raise CliError(str(exc)) from exc
    except OSError as exc:
        raise CliError(f"cannot read {path}: {exc}") from exc

    return profile_document(
        document,
        sample_size=getattr(args, "sample", DEFAULT_SAMPLE),
        histogram_buckets=getattr(args, "buckets", 10),
        top_values=getattr(args, "top", 5),
        correlation=not getattr(args, "no_correlation", False),
    )


def cmd_profile(args: argparse.Namespace) -> int:
    profile = _profile(args)
    if args.json:
        print(render_json(profile))
    elif args.markdown:
        sys.stdout.write(render_markdown(profile))
    else:
        print(render_report(profile))
    return EXIT_OK


def cmd_columns(args: argparse.Namespace) -> int:
    profile = _profile(args)
    if args.json:
        payload = {
            "file": str(profile.path),
            "rows": profile.row_count,
            "columns": [
                {
                    "name": column.name,
                    "position": column.position,
                    "type": column.type.value,
                    "confidence": column.confidence,
                    "null_pct": column.null_pct,
                    "distinct": column.distinct,
                }
                for column in profile.columns
            ],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    elif args.markdown:
        header = "| Column | Type | Confidence | Nulls | Distinct | Quality |"
        divider = "| --- | --- | --- | --- | --- | --- |"
        rows = [
            f"| {c.name} | {c.type.value} | {c.confidence:.2f} | {c.null_pct:.1f}% | "
            f"{c.distinct} | {c.quality_score:.1f} |"
            for c in profile.columns
        ]
        print("\n".join([header, divider, *rows]))
    else:
        print(f"{profile.path.name}: {profile.row_count} rows × {profile.column_count} columns")
        print(render_columns(profile))
        for warning in profile.warnings:
            print(f"! {warning}", file=sys.stderr)
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """Entry point used by the console script and ``python -m csv_insight.cli``."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return EXIT_USAGE
    try:
        return int(args.func(args))
    except CliError as exc:
        print(f"csv-insight: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except ValueError as exc:
        print(f"csv-insight: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except BrokenPipeError:  # pragma: no cover - piping into head
        return EXIT_OK
    except KeyboardInterrupt:  # pragma: no cover - interactive
        return EXIT_ERROR


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
