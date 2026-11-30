#!/usr/bin/env python3
"""Local marketplace entry: add, list, show, search and edit. No network calls."""
import argparse
import csv
import json
import sys
import uuid
from pathlib import Path
from observation_common import (
    CSV_PATH, EXTRA_FIELDS, HEADER, REQUIRED, ENUMS, NUMBERS, backup, formula_risk,
    listing_key, missing_evidence, normalize, now_iso, numeric, read_csv, timestamp,
    valid_url, validate_row, validate_rows, write_csv,
)

IMMUTABLE = {"listing_id", "observed_at", "updated_at", "missing_information"}


def save_observation(path, values, *, edit_id=None, repeat=False):
    """Validate before backup/write; edits preserve ID, URL and observed_at."""
    path = Path(path)
    original = path.read_bytes()
    columns, rows = read_csv(path)
    unknown = set(values) - set(HEADER + EXTRA_FIELDS)
    if unknown or set(values) & IMMUTABLE:
        raise ValueError(f"unknown or immutable fields: {sorted(unknown | (set(values) & IMMUTABLE))}")
    if not all(isinstance(value, str) for value in values.values()):
        raise ValueError("all CSV values must be strings; blank represents unknown")
    for key, value in values.items():
        if formula_risk(value, key):
            raise ValueError(f"{key} contains spreadsheet formula/control risk")
    errors, _ = validate_rows(rows)
    if errors and not edit_id:
        raise ValueError("existing CSV has errors; resolve explicitly before entry: " + "; ".join(errors))
    for field in EXTRA_FIELDS:
        if field not in columns:
            columns.append(field)
    for old in rows:
        for field in EXTRA_FIELDS:
            old.setdefault(field, "")
    stamp = now_iso()
    index = None
    if edit_id:
        matches = [i for i, old in enumerate(rows) if old["listing_id"] == edit_id]
        if len(matches) != 1:
            raise ValueError(f"expected exactly one observation with ID {edit_id}")
        index = matches[0]
        row = dict(rows[index])
        if "listing_url" in values and values["listing_url"] != row["listing_url"]:
            raise ValueError("listing_url is immutable; add a sourced follow-up instead")
        row.update(values)
        row["updated_at"] = stamp
    else:
        row = dict.fromkeys(columns, "")
        row.update({"listing_id": "OBS-" + uuid.uuid4().hex[:12], "observed_at": stamp,
                    "market": "PH", "currency": "PHP", "evidence_status": "needs_verification",
                    "collection_method": "manual_public"})
        row.update(values)
    identity = {key: row[key] for key in ("listing_id", "listing_url", "observed_at")}
    row = normalize(row)
    if edit_id:
        row.update(identity)
    row["missing_information"] = "; ".join(missing_evidence(row))
    errors, warnings = validate_row(row)
    if errors:
        raise ValueError("; ".join(errors))
    if not edit_id:
        previous = [old for old in rows if listing_key(normalize(old)) == listing_key(row)]
        if previous and not repeat:
            raise ValueError("listing already exists; edit it, or use --repeat for a later genuine observation")
        if previous and any(timestamp(row["observed_at"]) <= timestamp(old["observed_at"]) for old in previous):
            raise ValueError("follow-up observation must be later than previous observations")
        rows.append(row)
    else:
        rows[index] = row
    errors, _ = validate_rows(rows)
    if errors:
        raise ValueError("; ".join(errors))
    if path.read_bytes() != original:
        raise ValueError("CSV changed during entry; reload and retry")
    saved_backup = backup(path)
    write_csv(path, columns, rows)
    return row, warnings, saved_backup


def prompt_values(current=None):
    """Existing fields remain editable; identity and timestamps are managed."""
    values = {}
    print("Blank keeps the current value on edit; '-' clears a field. Unknown metrics stay blank.")
    for field in HEADER:
        if field in IMMUTABLE or (current and field == "listing_url"):
            continue
        if field in {"market", "currency"}:
            if not current:
                values[field] = "PH" if field == "market" else "PHP"
            continue
        default = current.get(field, "") if current else ""
        if not current and field == "evidence_status":
            default = "needs_verification"
        if not current and field == "collection_method":
            default = "manual_public"
        choices = f" ({', '.join(sorted(ENUMS[field] - {''}))})" if field in ENUMS else ""
        while True:
            entered = input(f"{field}{choices} [{default}]: ")
            value = default if not entered else ("" if entered == "-" else entered.strip())
            if formula_risk(entered, field) and entered != "-":
                print("Formula/control prefixes are unsafe for CSV. Try again.")
                continue
            if field in REQUIRED and not value:
                print("This field is required.")
                continue
            if field in ENUMS:
                value = value.lower()
                if value not in ENUMS[field]:
                    print("Choose one of the listed values.")
                    continue
            if field in NUMBERS:
                try:
                    numeric(value, field)
                except ValueError as exc:
                    print(exc)
                    continue
            if field in {"listing_url", "video_demo_url"} and value and not valid_url(value):
                print("Use a full HTTPS URL with a valid host and no credentials.")
                continue
            values[field] = value
            break
    return values


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=CSV_PATH)
    commands = parser.add_subparsers(dest="command")
    add = commands.add_parser("add", help="interactive entry; --set can supply a complete record")
    add.add_argument("--repeat", action="store_true", help="confirm intentional later observation of an existing listing")
    add.add_argument("--set", action="append", default=[], metavar="FIELD=VALUE")
    commands.add_parser("list")
    for command in ("show", "edit"):
        sub = commands.add_parser(command)
        sub.add_argument("listing_id")
        if command == "edit":
            sub.add_argument("--set", action="append", default=[], metavar="FIELD=VALUE")
    search = commands.add_parser("search")
    search.add_argument("query")
    args = parser.parse_args(argv)
    command = args.command or "add"
    try:
        _, rows = read_csv(args.csv)
        if command in {"list", "search"}:
            query = getattr(args, "query", "").casefold()
            found = [r for r in rows if query in " ".join(r.values()).casefold()]
            for row in found:
                print(f"{row['listing_id']} | {row['platform']} | {row['product_name']} | {row['evidence_status']} | {row['observed_at']}")
            print(f"{len(found)} observation(s)")
            return 0
        current = None
        if command in {"show", "edit"}:
            current = next((r for r in rows if r["listing_id"] == args.listing_id), None)
            if current is None:
                raise ValueError("observation ID not found")
            if command == "show":
                print(json.dumps(current, ensure_ascii=False, indent=2))
                return 0
        settings = getattr(args, "set", [])
        values = {}
        for setting in settings:
            if "=" not in setting:
                raise ValueError("--set requires FIELD=VALUE")
            key, value = setting.split("=", 1)
            if key in values:
                raise ValueError(f"repeated --set field: {key}")
            values[key] = value
        if not settings:
            values = prompt_values(current)
            print(json.dumps(values, ensure_ascii=False, indent=2))
            if input("Save locally? [y/N]: ").strip().lower() != "y":
                print("Cancelled.")
                return 0
        row, warnings, saved_backup = save_observation(
            args.csv, values, edit_id=current["listing_id"] if current else None,
            repeat=getattr(args, "repeat", False))
        print(f"Saved {row['listing_id']}; backup: {saved_backup}")
        for warning in warnings:
            print("WARN:", warning)
        return 0
    except (OSError, UnicodeError, ValueError, csv.Error, EOFError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
