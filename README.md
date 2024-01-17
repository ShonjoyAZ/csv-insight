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

