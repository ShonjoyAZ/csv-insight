# csv-insight

Profile any CSV from your terminal: schema, nulls, statistics, histograms, correlation, quality — standard library only.

[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.6.0-informational)](CHANGELOG.md)
[![Tests](https://img.shields.io/badge/tests-217%20passing-brightgreen)](tests/)

`csv-insight` reads a CSV once and tells you what is actually inside it: which
columns are numeric, how many values are missing, how the values are
distributed, which columns move together, and how much you can trust each
column. No dependencies, no notebook, no upload.

## Features

- **Schema detection** — delimiter (`csv.Sniffer` plus a separator-counting
  fallback), encoding (BOM aware, UTF-8 → latin-1), header detection and
  header normalization (`column_N`, `_2` suffixes, BOM stripping).
- **Type inference** — `boolean`, `integer`, `float`, `date`, `string`, each
  with a 0–1 confidence score; types can be decided from a sample and verified
  against every value.
- **Completeness** — null count and percentage per column, using empty or
  whitespace-only cells as nulls.
- **Numeric statistics** — min, max, mean, median, sample standard deviation
  and IQR (Tukey fence) outlier counts.
- **Text statistics** — distinct values, min/max/mean string length and the
  most frequent values with their share of the column.
- **Histograms** — unicode bar charts with evenly spaced numeric buckets.
- **Correlation** — Pearson matrix across numeric columns, computed on shared
  values only, with zero-variance pairs reported as undefined.
- **Quality score** — 0–100 per column and for the file, plus an A–F grade.
- **Three output formats** — terminal tables, `--json` for pipelines,
  `--markdown` for reports.
- **Fast on big files** — one streaming pass, `--max-rows` to bound memory.

## Install

Requires Python 3.11+ (standard library only).

```bash
git clone https://github.com/ShonjoyAZ/csv-insight.git
cd csv-insight
python3 -m venv .venv && . .venv/bin/activate
pip install .
csv-insight --version
```

From a checkout, without installing:

```bash
PYTHONPATH=. python3 -m csv_insight.cli --version
```

