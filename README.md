# sheet-cleaner-cli

Zero-dependency Python 3.9+ CLI tool for cleaning, normalizing, deduplicating, and merging messy CSV/TSV spreadsheets — built for small businesses, e-commerce customer lists, and freelance data-cleaning workflows.

## Features

- **Whitespace & Empty Row Cleanup:** Trims leading/trailing spaces, collapses extra inner spaces, and drops blank rows.
- **Vietnamese Phone Normalization:** Converts `+84`, `84`, dots, dashes, and spaces into standard `0xxxxxxxxx` format.
- **Email Normalization & Validation:** Lowercases emails, strips accidental whitespace, and flags malformed addresses in the summary report.
- **ISO Date Normalization:** Converts `DD/MM/YYYY`, `DD-MM-YYYY`, `DD.MM.YYYY`, and `YYYY/MM/DD` into `YYYY-MM-DD`.
- **Flexible Deduplication:** Deduplicate by exact row or specific key columns (`--dedupe-by Phone,Email`).
- **Multi-file Merge & Column Stats:** Merge multiple CSV/TSV files with union headers or inspect column fill rates before cleaning.
- **Markdown Audit Report:** Automatically exports a clean summary table of every change made (`--report`).

## Quick Start

Requires **Python 3.9+** (standard library only, no `pip install` needed).

```bash
# 1. Inspect data quality before cleaning
python3 sheet_cleaner.py stats examples/messy_customers.csv

# 2. Clean, normalize, deduplicate by Phone, and generate a Markdown report
python3 sheet_cleaner.py clean examples/messy_customers.csv \
  -o cleaned_customers.csv \
  --dedupe-by Phone \
  --report cleaning_report.md

# 3. Merge multiple CSV/TSV files and clean in one step
python3 sheet_cleaner.py merge file1.csv file2.csv -o merged.csv --clean --dedupe-by Phone
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Author

Built by **Lô Vũ Phong** (AI Undergraduate, Vinh University) — [vphongg20@gmail.com](mailto:vphongg20@gmail.com)
