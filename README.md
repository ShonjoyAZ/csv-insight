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

## Usage

```bash
csv-insight profile sales.csv                 # full report
csv-insight columns sales.csv                 # just names, types, nulls
csv-insight profile sales.csv --json          # machine-readable
csv-insight profile sales.csv --markdown      # paste into a PR or doc
csv-insight profile sales.csv --max-rows 5000 # sample the first 5k rows
csv-insight profile sales.csv --no-correlation
csv-insight profile odd.csv --delimiter ';' --encoding latin-1 --no-header
```

### Real output

```console
$ csv-insight profile tests/data/semicolon.csv
csv-insight · semicolon.csv
╭────────────────┬──────────────────────────╮
│ FIELD          │ VALUE                    │
├────────────────┼──────────────────────────┤
│ file           │ tests/data/semicolon.csv │
│ encoding       │ utf-8                    │
│ delimiter      │ ';' (semicolon)          │
│ rows           │ 4                        │
│ columns        │ 4                        │
│ ragged rows    │ 0                        │
│ duplicate rows │ 0                        │
│ quality        │ 98.8 / 100 (grade A)     │
╰────────────────┴──────────────────────────╯

── columns ─────────────────────────────────────────────────────
╭─────────┬─────────┬──────┬──────────┬──────────┬─────────╮
│ COLUMN  │ TYPE    │ CONF │ NULLS    │ DISTINCT │ QUALITY │
├─────────┼─────────┼──────┼──────────┼──────────┼─────────┤
│ id      │ integer │ 1.00 │ 0 (0.0%) │ 4        │   100.0 │
│ product │ string  │ 1.00 │ 0 (0.0%) │ 4        │   100.0 │
│ price   │ float   │ 1.00 │ 0 (0.0%) │ 4        │   100.0 │
│ qty     │ integer │ 1.00 │ 0 (0.0%) │ 4        │    95.0 │
╰─────────┴─────────┴──────┴──────────┴──────────┴─────────╯

── numeric statistics ──────────────────────────────────────────
╭────────┬──────┬───────┬────────┬────────┬────────┬───────────╮
│ COLUMN │  MIN │   MAX │   MEAN │ MEDIAN │  STDEV │  OUTLIERS │
├────────┼──────┼───────┼────────┼────────┼────────┼───────────┤
│ id     │    1 │     4 │    2.5 │    2.5 │   1.29 │  0 (0.0%) │
│ price  │ 7.25 │ 249.5 │  93.94 │  59.49 │ 111.37 │  0 (0.0%) │
│ qty    │   15 │   430 │ 156.25 │     90 │  187.5 │ 1 (25.0%) │
╰────────┴──────┴───────┴────────┴────────┴────────┴───────────╯

── string lengths ──────────────────────────────────────────────
╭─────────┬─────────┬─────────┬──────────╮
│ COLUMN  │ MIN LEN │ MAX LEN │ MEAN LEN │
├─────────┼─────────┼─────────┼──────────┤
│ product │       5 │       9 │      6.5 │
╰─────────┴─────────┴─────────┴──────────╯

── histograms ──────────────────────────────────────────────────
id  (integer)
    1 – 1.75  ████████████████████  1
  1.75 – 2.5  ████████████████████  1
  2.5 – 3.25  ████████████████████  1
    3.25 – 4  ████████████████████  1

price  (float)
     7.25 – 67.81  ████████████████████  2
   67.81 – 128.38  ██████████··········  1
  128.38 – 188.94  ····················  0
   188.94 – 249.5  ██████████··········  1

qty  (integer)
     15 – 118.75  ████████████████████  2
  118.75 – 222.5  ██████████··········  1
  222.5 – 326.25  ····················  0
    326.25 – 430  ██████████··········  1

── top values ──────────────────────────────────────────────────
╭─────────┬───────────┬───────┬───────╮
│ COLUMN  │ VALUE     │ COUNT │ SHARE │
├─────────┼───────────┼───────┼───────┤
│ product │ Widget    │     1 │ 25.0% │
│ product │ Gadget    │     1 │ 25.0% │
│ product │ Doohickey │     1 │ 25.0% │
│ product │ Gizmo     │     1 │ 25.0% │
╰─────────┴───────────┴───────┴───────╯

── correlation (pearson) ───────────────────────────────────────
╭───────┬───────┬───────┬───────╮
│       │    id │ price │   qty │
├───────┼───────┼───────┼───────┤
│ id    │ +1.00 │ -0.01 │ +0.16 │
│ price │ -0.01 │ +1.00 │ -0.69 │
│ qty   │ +0.16 │ -0.69 │ +1.00 │
╰───────┴───────┴───────┴───────╯
```

The same file with `--json`:

```console
$ csv-insight columns tests/data/clean.csv --json | head -14
{
  "file": "tests/data/clean.csv",
  "rows": 12,
  "columns": [
    {
      "name": "id",
      "position": 0,
      "type": "integer",
      "confidence": 1.0,
      "null_pct": 0.0,
      "distinct": 12
    },
```

