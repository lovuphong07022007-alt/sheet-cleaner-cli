#!/usr/bin/env python3
"""Zero-dependency Python CLI to clean, normalize, deduplicate, and merge CSV/TSV files."""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$")
DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y/%m/%d",
    "%d.%m.%Y",
    "%m/%d/%Y",
)


@dataclass
class CleanStats:
    input_rows: int = 0
    output_rows: int = 0
    empty_rows_removed: int = 0
    duplicates_removed: int = 0
    phones_normalized: int = 0
    emails_normalized: int = 0
    invalid_emails: int = 0
    dates_normalized: int = 0
    columns: List[str] = field(default_factory=list)


def normalize_text(value: str) -> str:
    """Trim surrounding whitespace and collapse internal runs of whitespace."""
    return re.sub(r"\s+", " ", value.strip())


def normalize_vn_phone(value: str) -> Tuple[str, bool]:
    """Normalize Vietnamese phone numbers (+84 / 84 / 0 with separators) to 0xxxxxxxxx."""
    raw = normalize_text(value)
    if not raw:
        return "", False
    digits = re.sub(r"[^\d+]", "", raw)
    if digits.startswith("+84"):
        digits = "0" + digits[3:]
    elif digits.startswith("84") and len(digits) in (11, 12):
        digits = "0" + digits[2:]
    digits = re.sub(r"\D", "", digits)
    if len(digits) in (10, 11) and digits.startswith("0"):
        return digits, digits != raw
    return raw, False


def normalize_email(value: str) -> Tuple[str, bool, bool]:
    """Lowercase and strip spaces from an email; return (cleaned, changed, is_valid)."""
    raw = value.strip()
    if not raw:
        return "", False, True
    cleaned = re.sub(r"\s+", "", raw).lower()
    is_valid = bool(EMAIL_RE.match(cleaned))
    return cleaned, cleaned != raw, is_valid


def normalize_date(value: str) -> Tuple[str, bool]:
    """Convert common date formats to ISO YYYY-MM-DD."""
    raw = normalize_text(value)
    if not raw:
        return "", False
    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(raw, fmt)
            iso = dt.strftime("%Y-%m-%d")
            return iso, iso != raw
        except ValueError:
            continue
    return raw, False


def detect_delimiter(path: Path) -> str:
    if path.suffix.lower() == ".tsv":
        return "\t"
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        return ","


def read_table(path: Path, delimiter: Optional[str] = None) -> Tuple[List[str], List[dict]]:
    delim = delimiter or detect_delimiter(path)
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=delim)
        if not reader.fieldnames:
            return [], []
        headers = [normalize_text(h) for h in reader.fieldnames]
        rows: List[dict] = []
        for raw_row in reader:
            row = {
                headers[i]: (raw_row.get(orig) or "")
                for i, orig in enumerate(reader.fieldnames)
            }
            rows.append(row)
    return headers, rows


def write_table(path: Path, headers: Sequence[str], rows: Iterable[dict], delimiter: str = ",") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=headers, delimiter=delimiter, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def clean_rows(
    headers: Sequence[str],
    rows: Sequence[dict],
    phone_cols: Sequence[str] = (),
    email_cols: Sequence[str] = (),
    date_cols: Sequence[str] = (),
    dedupe_by: Optional[Sequence[str]] = None,
) -> Tuple[List[dict], CleanStats]:
    stats = CleanStats(input_rows=len(rows), columns=list(headers))
    phone_set = {c.lower() for c in phone_cols}
    email_set = {c.lower() for c in email_cols}
    date_set = {c.lower() for c in date_cols}

    # Auto-detect common column names if user did not specify explicitly.
    if not phone_set:
        phone_set = {h.lower() for h in headers if any(k in h.lower() for k in ("phone", "sdt", "tel", "mobile"))}
    if not email_set:
        email_set = {h.lower() for h in headers if "email" in h.lower() or "mail" in h.lower()}
    if not date_set:
        date_set = {h.lower() for h in headers if any(k in h.lower() for k in ("date", "ngay", "dob", "created"))}

    cleaned_rows: List[dict] = []
    seen_keys = set()
    key_cols = list(dedupe_by) if dedupe_by else list(headers)

    for row in rows:
        new_row = {h: normalize_text(str(row.get(h, ""))) for h in headers}
        if all(v == "" for v in new_row.values()):
            stats.empty_rows_removed += 1
            continue

        for h in headers:
            hl = h.lower()
            if hl in phone_set and new_row[h]:
                val, changed = normalize_vn_phone(new_row[h])
                new_row[h] = val
                if changed:
                    stats.phones_normalized += 1
            elif hl in email_set and new_row[h]:
                val, changed, is_valid = normalize_email(new_row[h])
                new_row[h] = val
                if changed:
                    stats.emails_normalized += 1
                if not is_valid:
                    stats.invalid_emails += 1
            elif hl in date_set and new_row[h]:
                val, changed = normalize_date(new_row[h])
                new_row[h] = val
                if changed:
                    stats.dates_normalized += 1

        dedupe_key = tuple(new_row.get(c, "").lower() for c in key_cols)
        if dedupe_key in seen_keys:
            stats.duplicates_removed += 1
            continue
        seen_keys.add(dedupe_key)
        cleaned_rows.append(new_row)

    stats.output_rows = len(cleaned_rows)
    return cleaned_rows, stats


def render_report(stats: CleanStats, source_label: str, output_label: str) -> str:
    return "\n".join(
        [
            "# Data Cleaning Summary Report",
            "",
            f"- **Source:** `{source_label}`",
            f"- **Output:** `{output_label}`",
            f"- **Columns ({len(stats.columns)}):** {', '.join(f'`{c}`' for c in stats.columns)}",
            "",
            "| Metric | Count |",
            "| :--- | ---: |",
            f"| Input rows | {stats.input_rows} |",
            f"| Output rows | {stats.output_rows} |",
            f"| Empty rows removed | {stats.empty_rows_removed} |",
            f"| Duplicates removed | {stats.duplicates_removed} |",
            f"| Phone numbers normalized | {stats.phones_normalized} |",
            f"| Emails normalized | {stats.emails_normalized} |",
            f"| Invalid emails flagged | {stats.invalid_emails} |",
            f"| Dates normalized (ISO) | {stats.dates_normalized} |",
            "",
        ]
    )


def cmd_clean(args: argparse.Namespace) -> int:
    input_path = Path(args.input)
    output_path = Path(args.output)
    headers, rows = read_table(input_path)
    if not headers:
        print(f"Error: No headers found in {input_path}", file=sys.stderr)
        return 1

    dedupe_cols = [c.strip() for c in args.dedupe_by.split(",") if c.strip()] if args.dedupe_by else None
    phone_cols = [c.strip() for c in args.phone_cols.split(",") if c.strip()] if args.phone_cols else ()
    email_cols = [c.strip() for c in args.email_cols.split(",") if c.strip()] if args.email_cols else ()
    date_cols = [c.strip() for c in args.date_cols.split(",") if c.strip()] if args.date_cols else ()

    cleaned, stats = clean_rows(
        headers,
        rows,
        phone_cols=phone_cols,
        email_cols=email_cols,
        date_cols=date_cols,
        dedupe_by=dedupe_cols,
    )
    write_table(output_path, headers, cleaned)
    print(
        f"Cleaned {stats.input_rows} -> {stats.output_rows} rows "
        f"(removed {stats.empty_rows_removed} empty, {stats.duplicates_removed} duplicates) "
        f"-> {output_path}"
    )

    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(render_report(stats, str(input_path), str(output_path)), encoding="utf-8")
        print(f"Saved report -> {report_path}")
    return 0


def cmd_merge(args: argparse.Namespace) -> int:
    all_headers: List[str] = []
    combined_rows: List[dict] = []
    for raw_path in args.inputs:
        headers, rows = read_table(Path(raw_path))
        for h in headers:
            if h not in all_headers:
                all_headers.append(h)
        combined_rows.extend(rows)

    dedupe_cols = [c.strip() for c in args.dedupe_by.split(",") if c.strip()] if args.dedupe_by else None
    if args.clean:
        combined_rows, stats = clean_rows(all_headers, combined_rows, dedupe_by=dedupe_cols)
        print(
            f"Merged & cleaned {len(args.inputs)} files: {stats.input_rows} -> {stats.output_rows} rows "
            f"(removed {stats.duplicates_removed} duplicates)"
        )
    else:
        print(f"Merged {len(args.inputs)} files: {len(combined_rows)} total rows")

    write_table(Path(args.output), all_headers, combined_rows)
    print(f"Saved merged file -> {args.output}")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    path = Path(args.input)
    headers, rows = read_table(path)
    if not headers:
        print(f"Error: No headers found in {path}", file=sys.stderr)
        return 1

    total = len(rows)
    row_keys = [tuple(normalize_text(str(r.get(h, ""))).lower() for h in headers) for r in rows]
    dup_count = sum(c - 1 for c in Counter(row_keys).values() if c > 1)

    print(f"File: {path}")
    print(f"Rows: {total} | Columns: {len(headers)} | Exact duplicates: {dup_count}")
    print("-" * 56)
    print(f"{'Column':<24} {'Non-empty':>10} {'Missing':>10} {'Fill %':>8}")
    print("-" * 56)
    for h in headers:
        non_empty = sum(1 for r in rows if normalize_text(str(r.get(h, ""))))
        missing = total - non_empty
        pct = (non_empty / total * 100.0) if total else 0.0
        print(f"{h:<24} {non_empty:>10} {missing:>10} {pct:>7.1f}%")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sheet_cleaner",
        description="Clean, normalize, deduplicate, and merge CSV/TSV datasets.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_clean = sub.add_parser("clean", help="Clean and deduplicate a CSV/TSV file")
    p_clean.add_argument("input", help="Input CSV/TSV file path")
    p_clean.add_argument("-o", "--output", required=True, help="Output cleaned CSV path")
    p_clean.add_argument("--dedupe-by", help="Comma-separated columns for deduplication")
    p_clean.add_argument("--phone-cols", help="Comma-separated phone column names")
    p_clean.add_argument("--email-cols", help="Comma-separated email column names")
    p_clean.add_argument("--date-cols", help="Comma-separated date column names")
    p_clean.add_argument("--report", help="Optional Markdown summary report path")
    p_clean.set_defaults(func=cmd_clean)

    p_merge = sub.add_parser("merge", help="Merge multiple CSV/TSV files into one CSV")
    p_merge.add_argument("inputs", nargs="+", help="Input CSV/TSV files")
    p_merge.add_argument("-o", "--output", required=True, help="Output merged CSV path")
    p_merge.add_argument("--clean", action="store_true", help="Clean and deduplicate after merging")
    p_merge.add_argument("--dedupe-by", help="Comma-separated columns for deduplication (requires --clean)")
    p_merge.set_defaults(func=cmd_merge)

    p_stats = sub.add_parser("stats", help="Inspect completeness and duplicate counts")
    p_stats.add_argument("input", help="Input CSV/TSV file path")
    p_stats.set_defaults(func=cmd_stats)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
