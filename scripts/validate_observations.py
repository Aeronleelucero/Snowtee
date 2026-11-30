#!/usr/bin/env python3
"""Validate the shared observations contract without accessing marketplaces."""
import argparse
import csv
import sys
from pathlib import Path
from observation_common import CSV_PATH, HEADER, read_csv, validate_rows


def validate(path):
    try:
        _, rows = read_csv(path)
        errors, warnings = validate_rows(rows)
        return errors, warnings, len(rows)
    except (OSError, UnicodeError, ValueError, csv.Error) as exc:
        return [str(exc)], [], 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", nargs="?", type=Path, default=CSV_PATH)
    args = parser.parse_args()
    errors, warnings, count = validate(args.csv_path)
    print(f"Checked {count} observation rows: {len(errors)} error(s), {len(warnings)} warning(s)")
    for label, messages in (("ERROR", errors), ("WARN", warnings)):
        for message in messages:
            print(f"{label}: {message}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
