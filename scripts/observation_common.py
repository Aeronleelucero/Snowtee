"""Shared CSV contract, validation and safe local storage. No network access."""
from __future__ import annotations

import csv
import hashlib
import math
import os
import re
import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data/raw/market_observations.csv"
MANILA = ZoneInfo("Asia/Manila")
CATS = {"wellness", "beauty", "high-tech"}
PLATFORMS = {"shopee", "lazada", "tiktok_shop"}
CHANNELS = {"", "short_video", "livestream", "search", "unknown"}
STATUSES = {"observed", "needs_verification", "unavailable"}
METHODS = {"manual_public", "authorized_export", "authorized_api"}
HEADER = "listing_id opportunity_id product_name category subcategory platform market listing_url observed_at price_php currency sales_indicator sales_period rating review_count review_themes seller_count competition_notes video_demo_url channel_candidate seven_day_trend_pct conversion_rate_pct conversion_source evidence_status collection_method collector_notes".split()
EXTRA_FIELDS = ["updated_at", "missing_information"]
REQUIRED = "listing_id product_name category platform market listing_url observed_at currency evidence_status collection_method".split()
NUMBERS = {
    "price_php": (0, None, False), "rating": (0, 5, False),
    "review_count": (0, None, True), "seller_count": (0, None, True),
    "seven_day_trend_pct": (None, None, False), "conversion_rate_pct": (0, 100, False),
}
ENUMS = {"category": CATS, "platform": PLATFORMS, "channel_candidate": CHANNELS,
         "evidence_status": STATUSES, "collection_method": METHODS}
EVIDENCE_FIELDS = ["price_php", "rating", "review_count", "sales_indicator",
                   "seven_day_trend_pct", "conversion_rate_pct", "seller_count"]


def now_iso():
    return datetime.now(MANILA).isoformat(timespec="microseconds")


def timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("timezone required")
    return stamp


def valid_url(value):
    try:
        u = urlsplit(value)
        host = u.hostname or ""
        return (u.scheme == "https" and bool(host) and "." in host
                and u.username is None and u.password is None and u.port in (None, 443)
                and not any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value)
                and "\\" not in value
                and all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?", part)
                        for part in host.encode("idna").decode().split(".")))
    except (ValueError, UnicodeError):
        return False


def numeric(value, field):
    """Blank is unknown; callers must not replace it with zero."""
    if value == "":
        return None
    minimum, maximum, integer = NUMBERS[field]
    try:
        number = Decimal(value)
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} must be numeric") from None
    if not number.is_finite() or not math.isfinite(float(number)):
        raise ValueError(f"{field} must be finite")
    if integer and not re.fullmatch(r"[0-9]+", value):
        raise ValueError(f"{field} must be a nonnegative integer")
    if (minimum is not None and number < minimum) or (maximum is not None and number > maximum):
        raise ValueError(f"{field} out of range")
    return number


def formula_risk(value, field=""):
    if not value:
        return False
    if any(c in value for c in "\t\r\n\ufeff") or any(ord(c) < 32 for c in value):
        return True
    text = value.lstrip().lstrip("\ufeff").lstrip()
    if text.startswith(("=", "+", "-", "@")):
        if field in NUMBERS and re.fullmatch(r"-[0-9]+(?:\.[0-9]+)?", text):
            return False
        return True
    return False


def normalize(row):
    result = {k: (v or "").strip() for k, v in row.items()}
    for key in ENUMS:
        if key in result:
            result[key] = result[key].lower()
    for key in ("market", "currency"):
        if key in result:
            result[key] = result[key].upper()
    return result


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file, strict=True)
        columns = reader.fieldnames
        if (not columns or columns[:len(HEADER)] != HEADER
                or len(columns) != len(set(columns))
                or any(c not in EXTRA_FIELDS for c in columns[len(HEADER):])):
            raise ValueError("CSV header differs from original fields/order plus optional updated_at, missing_information")
        rows = []
        for line, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"row {line}: incorrect number of CSV fields")
            rows.append(row)
        return columns, rows


def listing_key(row):
    """Match a listing across tracking links; observation IDs stay independent."""
    u = urlsplit(row.get("listing_url", ""))
    host = (u.hostname or "").lower().removeprefix("www.")
    match = re.search(r"(?:^|[-/])i\.(\d+)\.(\d+)", u.path)
    if row.get("platform") == "shopee" and host == "shopee.ph" and match:
        identity = f"{host}/i.{match[1]}.{match[2]}"
    else:
        ignored = {"extraparams", "image_ids", "spm", "fbclid", "gclid"}
        query = sorted((k, v) for k, v in parse_qsl(u.query, keep_blank_values=True)
                       if not k.lower().startswith("utm_") and k.lower() not in ignored)
        identity = host + u.path.rstrip("/") + ("?" + urlencode(query) if query else "")
    return f"{row.get('platform', '')}:{identity}"


def missing_evidence(row):
    return [key for key in EVIDENCE_FIELDS if not row.get(key)]


def validate_row(row, *, now=None):
    errors, warnings = [], []
    now = now or datetime.now(timezone.utc)
    for key, value in row.items():
        if formula_risk(value, key):
            errors.append(f"{key} contains spreadsheet formula/control risk")
    r = normalize(row)
    for key in REQUIRED:
        if not r.get(key):
            errors.append(f"{key} missing")
    for key, allowed in ENUMS.items():
        if r.get(key, "") not in allowed:
            errors.append(f"invalid {key} value {r.get(key)!r}")
    for key, expected in (("market", "PH"), ("currency", "PHP")):
        if r.get(key) != expected:
            errors.append(f"{key} must be {expected}")
    for key in ("listing_url", "video_demo_url"):
        if (r.get(key) or key == "listing_url") and not valid_url(r.get(key, "")):
            errors.append(f"{key} must be a full HTTPS URL without credentials")
    for key in NUMBERS:
        try:
            numeric(r.get(key, ""), key)
        except ValueError as exc:
            errors.append(str(exc))
    observed = None
    for key in ("observed_at", "updated_at"):
        if key == "updated_at" and not r.get(key):
            continue
        try:
            value = timestamp(r.get(key, ""))
            if value > now + timedelta(minutes=5):
                errors.append(f"{key} is in future")
            if key == "observed_at":
                observed = value
            elif observed and value < observed:
                errors.append("updated_at precedes observed_at")
        except ValueError:
            errors.append(f"{key} must be an ISO timestamp with timezone")
    if r.get("conversion_rate_pct"):
        if not r.get("conversion_source"):
            errors.append("conversion_source required with measured conversion rate")
        else:
            warnings.append("conversion source requires human verification of authorization, denominator and attribution")
    if r.get("seven_day_trend_pct"):
        warnings.append("seven_day_trend_pct is an unverified claim until comparable seven-day endpoints are supplied in screening evidence")
    if r.get("sales_period") and not r.get("sales_indicator"):
        warnings.append("sales_period supplied without sales_indicator")
    if r.get("sales_indicator"):
        warnings.append("sales_indicator is displayed wording, not verified orders or conversion; screening needs reviewed measurements")
    if r.get("seller_count") and not r.get("competition_notes"):
        warnings.append("seller_count lacks documented comparison scope/method")
    has_metrics = any(r.get(key) for key in EVIDENCE_FIELDS)
    if r.get("evidence_status") == "observed" and not has_metrics:
        warnings.append("observed listing has no numeric or sales observations; review evidence_status")
    if r.get("evidence_status") != "observed":
        warnings.append(f"evidence_status={r.get('evidence_status')}: metrics are not verified for screening")
    if r.get("evidence_status") == "unavailable" and has_metrics:
        errors.append("unavailable evidence conflicts with populated marketplace metrics; use needs_verification for retained uncertain metrics")
    gaps = missing_evidence(r)
    if gaps:
        warnings.append("missing marketplace evidence: " + ", ".join(gaps))
    if r.get("missing_information") and r["missing_information"] != "; ".join(gaps):
        warnings.append("missing_information differs from current blank metrics; refresh it through an edit")
    if not r.get("sales_indicator"):
        warnings.append("demand evidence missing; absence of sales information is not a rejection")
    if not r.get("conversion_rate_pct"):
        warnings.append("conversion unknown: no authorized measured conversion")
    if not r.get("seven_day_trend_pct"):
        warnings.append("seven-day trend unknown: comparable time-series evidence required")
    if not r.get("seller_count"):
        warnings.append("competition unknown: no scoped seller count")
    if r.get("evidence_status") in {"needs_verification", "unavailable"} and not (r.get("collector_notes") or r.get("missing_information")):
        warnings.append("evidence limitation needs collector_notes or missing_information")
    return errors, warnings


def validate_rows(rows, *, now=None):
    errors, warnings = [], []
    ids, instants, days = set(), set(), set()
    for n, row in enumerate(rows, 2):
        e, w = validate_row(row, now=now)
        r = normalize(row)
        if r["listing_id"] in ids:
            e.append("listing_id duplicated")
        ids.add(r["listing_id"])
        if valid_url(r["listing_url"]):
            try:
                stamp = timestamp(r["observed_at"])
                key = listing_key(r)
                instant = (key, stamp.astimezone(timezone.utc))
                day = (key, stamp.astimezone(MANILA).date())
                if instant in instants:
                    e.append("duplicate listing observation at same instant")
                elif day in days:
                    w.append("repeated listing on same Manila date; confirm intentional follow-up")
                instants.add(instant)
                days.add(day)
            except ValueError:
                pass
        errors.extend(f"row {n}: {msg}" for msg in e)
        warnings.extend(f"row {n}: {msg}" for msg in w)
    if not rows:
        warnings.append("empty dataset: no research evidence; no screening decisions possible")
    return errors, warnings


def backup(path):
    path = Path(path)
    folder = path.parent / "backups"
    folder.mkdir(exist_ok=True)
    payload = path.read_bytes()
    target = folder / f"{path.stem}-{datetime.now(MANILA).strftime('%Y%m%dT%H%M%S%f%z')}-{hashlib.sha256(payload).hexdigest()[:12]}.csv"
    with target.open("xb") as file:
        file.write(payload)
    shutil.copystat(path, target)
    return target


def write_csv(path, columns, rows):
    """Atomic write. Caller owns backup/overwrite policy."""
    path = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, newline="", encoding="utf-8", delete=False) as file:
            temporary = Path(file.name)
            writer = csv.DictWriter(file, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
