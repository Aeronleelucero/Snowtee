#!/usr/bin/env python3
"""Reproducible pandas processing, QA report and opportunity cards. No network IO."""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from observation_common import (
    CSV_PATH, ROOT, MANILA, listing_key,
    missing_evidence, normalize, now_iso, read_csv, timestamp, validate_row, validate_rows,
    write_csv,
)
from screen_opportunities import screen


def md(value):
    """Render untrusted research text as text inside Markdown tables."""
    text = html.escape(str(value), quote=True)
    for char in ("\\", "|", "[", "]", "*", "_", "`", "{", "}"):
        text = text.replace(char, "\\" + char)
    return text.replace("\n", " ").replace("\r", " ")


def dump_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def concept_key(row):
    return row.get("opportunity_id") or "LISTING-" + hashlib.sha256(listing_key(row).encode()).hexdigest()[:12]


def render_card(rows, key, result):
    template = (ROOT / "research/opportunity-cards/TEMPLATE.md").read_text(encoding="utf-8")
    sources = ["| Observation ID | Marketplace | Exact source URL | Observed at | Evidence status |",
               "|---|---|---|---|---|"]
    for row in rows:
        sources.append("| " + " | ".join(md(row[field]) for field in
                       ("listing_id", "platform", "listing_url", "observed_at", "evidence_status")) + " |")
    labels = {"demand": "Proven demand", "trend": "Rising 7-day trend",
              "conversion": "High conversion", "competition": "Low competition"}
    gates = []
    for gate, data in result["gates"].items():
        detail = data["reason"]
        if data.get("source"):
            detail += f" Source: {data['source']}; observed {data['observed_at']}; reviewed {data['verified_at']} by {data['reviewed_by']}."
        gates.append(f"| {labels[gate]} | {data['state']} | {md(detail)} |")
    channels = ["| Channel | Score / 5 | State | Assessment |", "|---|---:|---|---|"]
    for channel, data in result["channel_fit"].items():
        reason = data["reason"]
        if "assessment" in data:
            reason += " " + json.dumps(data["assessment"], ensure_ascii=False)
        channels.append(f"| {channel.replace('_', ' ')} | {data['score'] if data['score'] is not None else '—'} | {data['state']} | {md(reason)} |")
    gaps = []
    for row in rows:
        gaps.append(f"- {md(row['listing_id'])}: {md(', '.join(missing_evidence(row)) or 'no blank metric fields; provenance still requires review')}. {md(row.get('collector_notes', ''))}")
    gaps.append("- Authorized order measurements, comparable seven-day endpoints, conversion denominator/attribution, scoped competitor method, reviewer attestations and proposed thresholds are required for gate decisions. Channel scores, unit economics and human approvals remain separate requirements.")
    substitutions = {
        "product_name": md(rows[-1]["product_name"]), "opportunity_id": md(key),
        "research_date": datetime.now(MANILA).date().isoformat(),
        "categories": md(", ".join(sorted({r["category"] for r in rows}))),
        "decision": result["decision"].replace("_", " ").upper(),
        "sources": "\n".join(sources), "gates": "\n".join(gates),
        "channel_fit": "\n".join(channels), "missing": "\n".join(gaps),
    }
    for token, value in substitutions.items():
        template = template.replace("{{" + token + "}}", value)
    return template


def load_dossiers(path):
    if path is None:
        return {}, None
    def unique_pairs(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate JSON key: {key}")
            obj[key] = value
        return obj

    def reject_constant(value):
        raise ValueError(f"non-finite JSON constant: {value}")

    payload = Path(path).read_bytes()
    data = json.loads(payload.decode("utf-8-sig"), object_pairs_hook=unique_pairs,
                      parse_constant=reject_constant)
    if not isinstance(data, dict) or set(data) != {"opportunities"} or not isinstance(data["opportunities"], dict):
        raise ValueError('evidence file must contain one "opportunities" object')
    if any(not isinstance(value, dict) for value in data["opportunities"].values()):
        raise ValueError("each opportunity dossier must be an object")
    return data["opportunities"], hashlib.sha256(payload).hexdigest()


def run_pipeline(input_path=CSV_PATH, output_root=ROOT / "data/processed", evidence_path=None):
    input_path, output_root = Path(input_path), Path(output_root)
    run_id = datetime.now(MANILA).strftime("%Y%m%dT%H%M%S%f%z")
    output = output_root / run_id
    output.mkdir(parents=True, exist_ok=False)
    report = {"generated_at": now_iso(), "input": str(input_path.resolve()),
              "input_sha256": None, "evidence_sha256": None,
              "runtime": {"python": sys.version, "pandas": pd.__version__},
              "code_sha256": {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                              for path in [Path(__file__), ROOT / "scripts/observation_common.py",
                                           ROOT / "scripts/screen_opportunities.py", ROOT / "research/opportunity-cards/TEMPLATE.md"]},
              "normalization": "Trim surrounding whitespace; lowercase enums; uppercase PH/PHP. No imputation, sales-badge parsing, extrapolation or inferred conversion.",
              "statistics_scope": "Valid rows marked observed; descriptive captured values only. Observations may repeat listings; no market-wide estimates or verified demand implied.",
              "errors": [], "warnings": [], "input_rows": 0, "cleaned_rows": 0,
              "quarantined_rows": 0, "unique_listings": 0, "missing_evidence": {},
              "duplicate_listing_groups": [], "opportunities": {}}
    try:
        before = input_path.read_bytes()
        report["input_sha256"] = hashlib.sha256(before).hexdigest()
        columns, raw = read_csv(input_path)
        if before != input_path.read_bytes():
            raise ValueError("input changed during load; retry")
    except (OSError, UnicodeError, ValueError, csv.Error) as exc:
        report["errors"].append(str(exc))
        dump_json(output / "data_quality.json", report)
        (output / "data_quality.md").write_text(f"# Data quality report\n\nInput rejected: {md(exc)}\n", encoding="utf-8")
        return output, report
    report["input_rows"] = len(raw)
    report["errors"], report["warnings"] = validate_rows(raw)
    dossiers = {}
    try:
        dossiers, report["evidence_sha256"] = load_dossiers(evidence_path)
    except (OSError, UnicodeError, ValueError) as exc:
        report["errors"].append("screening evidence rejected: " + str(exc))
    # Validate untrimmed inputs first so control characters cannot disappear.
    normalized = [normalize(row) for row in raw]
    frame = pd.DataFrame(normalized, columns=columns)
    frame["_key"] = [listing_key(row) if not validate_row(raw[i])[0] else f"invalid:{i}" for i, row in enumerate(normalized)]
    instants = []
    for row in normalized:
        try:
            instants.append(timestamp(row["observed_at"]).astimezone(timezone.utc).isoformat())
        except ValueError:
            instants.append("")
    frame["_instant"] = instants
    duplicates = frame.duplicated(subset=["listing_id"], keep=False) | frame.duplicated(subset=["_key", "_instant"], keep=False)
    cleaned, quarantine = [], []
    for i, row in enumerate(normalized):
        errors, _ = validate_row(raw[i])
        if bool(duplicates.iloc[i]):
            errors.append("duplicate observation identity; all conflicting rows quarantined")
        if errors:
            quarantine.append({"row": i + 2, "errors": errors, "raw": raw[i]})
        else:
            cleaned.append(row)
    for key, group in frame.groupby("_key", sort=True):
        if len(group) > 1 and not key.startswith("invalid:"):
            report["duplicate_listing_groups"].append({"listing_key": key,
                "observation_ids": group["listing_id"].tolist(),
                "note": "Repeated listings across distinct instants are retained; same-instant/ID conflicts are quarantined."})
    report["cleaned_rows"], report["quarantined_rows"] = len(cleaned), len(quarantine)
    report["unique_listings"] = len({listing_key(row) for row in cleaned})
    report["missing_evidence"] = {row["listing_id"]: missing_evidence(row) for row in cleaned}
    if quarantine:
        report["warnings"].append("Outputs are partial: quarantined rows are excluded from statistics and screening.")
    write_csv(output / "cleaned_observations.csv", columns, cleaned)
    dump_json(output / "quarantined_rows.json", quarantine)
    data = pd.DataFrame(cleaned, columns=columns)
    # Nullable values stay missing. A count of zero means zero available values,
    # never a zero price, rating, sales value or conversion rate.
    summaries = []
    for (category, platform), group in data.groupby(["category", "platform"], sort=True):
        stats = {"category": category, "platform": platform, "observation_count": len(group),
                 "unique_listing_count": len({listing_key(r) for r in group.to_dict("records")}),
                 "observed_status_count": int((group["evidence_status"] == "observed").sum())}
        for field in ("price_php", "rating", "review_count"):
            series = pd.to_numeric(group.loc[group["evidence_status"] == "observed", field].replace("", None), errors="coerce").dropna()
            stats[field + "_count"] = len(series)
            for name in ("min", "median", "mean", "max"):
                value = None
                if len(series):
                    # These fields are nonnegative. Scale bounded aggregates to
                    # avoid overflowing the sum of individually finite inputs.
                    scale = float(series.max())
                    if name in {"mean", "median"} and scale:
                        value = float(getattr(series / scale, name)()) * scale
                    else:
                        value = float(getattr(series, name)())
                stats[field + "_" + name] = value
        summaries.append(stats)
    summary_columns = ["category", "platform", "observation_count", "unique_listing_count", "observed_status_count"]
    summary_columns += [field + "_" + stat for field in ("price_php", "rating", "review_count") for stat in ("count", "min", "median", "mean", "max")]
    pd.DataFrame(summaries, columns=summary_columns).to_csv(output / "category_marketplace_summary.csv", index=False, encoding="utf-8")
    dump_json(output / "category_marketplace_summary.json", summaries)
    concepts = {}
    for row in cleaned:
        concepts.setdefault(concept_key(row), []).append(row)
    (output / "opportunity_cards").mkdir()
    for key, rows in sorted(concepts.items()):
        rows.sort(key=lambda row: timestamp(row["observed_at"]))
        result = screen(rows, dossiers.get(key))
        result["product_name"] = rows[-1]["product_name"]
        result["source_listing_ids"] = [row["listing_id"] for row in rows]
        result["categories"] = sorted({row["category"] for row in rows})
        report["opportunities"][key] = result
        # User IDs never become paths; a digest prevents traversal/collisions.
        filename = hashlib.sha256(key.encode()).hexdigest()[:16] + ".md"
        (output / "opportunity_cards" / filename).write_text(render_card(rows, key, result), encoding="utf-8")
    unused = set(dossiers) - set(concepts)
    if unused:
        report["warnings"].append("Unused opportunity dossiers: " + ", ".join(sorted(unused)))
    dump_json(output / "screening.json", report["opportunities"])
    dump_json(output / "data_quality.json", report)
    quality = ["# Data quality report", "", f"Generated: {report['generated_at']}",
               f"Input SHA-256: `{report['input_sha256']}`", "",
               f"Input observations: {len(raw)}; cleaned: {len(cleaned)}; quarantined: {len(quarantine)}; unique cleaned listings: {report['unique_listings']}.",
               "", report["statistics_scope"], "", "## Errors", ""]
    quality += [f"- {md(message)}" for message in report["errors"]] or ["None."]
    quality += ["", "## Warnings", ""]
    quality += [f"- {md(message)}" for message in report["warnings"]] or ["None."]
    quality += ["", "## Screening", ""]
    for key, result in report["opportunities"].items():
        quality.append(f"- {md(key)}: {result['decision']}; " + ", ".join(f"{gate}={entry['state']}" for gate, entry in result["gates"].items()))
    if not concepts:
        quality.append("No valid observations to screen.")
    (output / "data_quality.md").write_text("\n".join(quality) + "\n", encoding="utf-8")
    return output, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=CSV_PATH)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/processed")
    parser.add_argument("--evidence", type=Path, help="optional human-reviewed screening JSON; see docs/SCREENING.md")
    args = parser.parse_args()
    try:
        output, report = run_pipeline(args.input, args.output_dir, args.evidence)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Input: {report['input_rows']}; cleaned: {report['cleaned_rows']}; quarantined: {report['quarantined_rows']}")
    print(f"Errors: {len(report['errors'])}; warnings: {len(report['warnings'])}")
    print(f"Outputs: {output}")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
