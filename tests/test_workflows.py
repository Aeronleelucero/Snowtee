"""All invented values below are isolated temporary QA fixtures, never research."""
import contextlib
import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from add_observation import main as entry_main, prompt_values, save_observation
from observation_common import (HEADER, EXTRA_FIELDS, MANILA, listing_key, now_iso,
                                read_csv, timestamp, validate_row, validate_rows, write_csv)
from process_observations import concept_key, load_dossiers, run_pipeline
from screen_opportunities import FIT_CRITERIA, channel_fit, screen, seven_day_change
from validate_observations import validate


def fixture(**updates):
    row = dict.fromkeys(HEADER, "")
    row.update(listing_id="TEST-1", product_name="QA fixture – 测试", category="wellness",
               subcategory="QA only", platform="shopee", market="PH",
               listing_url="https://shopee.ph/QA-i.1.2", observed_at="2026-11-20T12:00:00+08:00",
               price_php="100", currency="PHP", evidence_status="observed", collection_method="manual_public")
    row.update(updates)
    return row


def dossier():
    common = dict(verified=True, reviewed_by="QA reviewer", verified_at="2026-11-25T12:00:00+08:00",
                  observed_at="2026-11-24T12:00:00+08:00", method="QA authorized aggregate export",
                  scope="QA fixture scope", source="https://example.com/qa-analytics", source_listing_ids=["TEST-1"])
    evidence = {
        "demand": dict(common, metric="measured_orders", unit="orders", value=20, authorized=True, window="one day"),
        "trend": dict(common, metric="measured_orders", unit="percent", points=[
            dict(observed_at=f"2026-11-{day}T12:00:00+08:00", value=value,
                 comparison_key="QA same product variant PH", window="daily", window_hours=24,
                 count_basis="window_total", metric="measured_orders", source="https://example.com/qa-analytics")
            for day, value in ((17, 10), (24, 20))]),
        "conversion": dict(common, metric="attributed_orders_per_visitor", unit="percent", authorized=True,
                           visitors=100, converted_visitors=10, attribution_window="QA 24h"),
        "competition": dict(common, metric="comparable_sellers", unit="sellers", value=2),
    }
    policies = {gate: dict(threshold=value, unit=unit, rationale="QA proposed threshold; not company-approved")
                for gate, value, unit in (("demand", 10, "orders"), ("trend", 0, "percent"),
                                          ("conversion", 5, "percent"), ("competition", 5, "sellers"))}
    return dict(evidence=evidence, policy=policies)


class TemporaryCSV(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.path = self.folder / "observations.csv"
        self.write([fixture()])

    def write(self, rows, columns=HEADER):
        write_csv(self.path, columns, rows)

    def pipeline(self, **kwargs):
        return run_pipeline(self.path, self.folder / "processed", **kwargs)


class ValidationTests(TemporaryCSV):
    def test_empty_dataset(self):
        self.write([])
        errors, warnings, count = validate(self.path)
        self.assertEqual((errors, count), ([], 0))
        self.assertTrue(any("empty dataset" in w for w in warnings))

    def test_valid_observation_and_optional_blanks(self):
        errors, warnings, count = validate(self.path)
        self.assertEqual((errors, count), ([], 1))
        self.assertTrue(any("conversion unknown" in w for w in warnings))
        self.assertTrue(any("demand evidence missing" in w for w in warnings))
        self.assertEqual(read_csv(self.path)[1][0]["sales_indicator"], "")

    def test_required_fields(self):
        for field in ("listing_id", "product_name", "category", "platform", "listing_url", "observed_at"):
            with self.subTest(field=field):
                errors, _ = validate_row(fixture(**{field: ""}))
                self.assertTrue(any(field in e for e in errors))

    def test_invalid_enums(self):
        for field, value in (("category", "food"), ("platform", "other"), ("market", "US"),
                             ("currency", "USD"), ("evidence_status", "verified"), ("collection_method", "scraper"),
                             ("channel_candidate", "email")):
            with self.subTest(field=field):
                self.assertTrue(validate_row(fixture(**{field: value}))[0])

    def test_invalid_numbers(self):
        for field, values in {
            "price_php": ["-1", "abc", "NaN", "Infinity", "1e9999"],
            "rating": ["5.1", "-0.1", "NaN"], "review_count": ["1.5", "-1", "1e2"],
            "seller_count": ["-1", "two"], "conversion_rate_pct": ["101", "-1"],
            "seven_day_trend_pct": ["nan", "inf", "unknown"],
        }.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    self.assertTrue(validate_row(fixture(**{field: value}))[0])

    def test_zero_is_recorded_value_and_negative_trend_allowed(self):
        errors, warnings = validate_row(fixture(price_php="0", rating="0", review_count="0", seller_count="0",
                                               competition_notes="QA documented scope", seven_day_trend_pct="-10",
                                               conversion_rate_pct="0", conversion_source="QA experiment"))
        self.assertEqual(errors, [])
        self.assertFalse(any("conversion unknown" in w for w in warnings))

    def test_invalid_urls(self):
        for url in ("http://example.com/product", "https://", "https:///product", "https://example.com:bad/x",
                    "https://user:secret@example.com/x", "https://example.com/a b", "https://exa\\mple.com/x",
                    "https://[bad/x", "https://local/x", "https://example.com/\tx", "https://example..com/x"):
            with self.subTest(url=url):
                self.assertTrue(validate_row(fixture(listing_url=url))[0])

    def test_duplicate_id_and_tracking_link(self):
        a, b = fixture(), fixture(listing_id="TEST-2", listing_url="https://shopee.ph/Other-i.1.2?utm_source=qa")
        self.assertEqual(listing_key(a), listing_key(b))
        errors, _ = validate_rows([a, b])
        self.assertTrue(any("same instant" in e for e in errors))
        self.assertTrue(any("listing_id duplicated" in e for e in validate_rows([a, a])[0]))

    def test_same_instant_different_offsets(self):
        a = fixture()
        b = fixture(listing_id="TEST-2", observed_at="2026-11-20T04:00:00+00:00")
        self.assertTrue(any("same instant" in e for e in validate_rows([a, b])[0]))

    def test_later_dates_not_duplicate_observations(self):
        errors, _ = validate_rows([fixture(), fixture(listing_id="TEST-2", observed_at="2026-11-27T12:00:00+08:00")])
        self.assertEqual(errors, [])

    def test_timestamp_rules(self):
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        for value in ("", "bad", "2026-11-20T12:00:00", future):
            with self.subTest(value=value):
                self.assertTrue(validate_row(fixture(observed_at=value))[0])
        row = fixture()
        row["updated_at"] = "2026-11-19T12:00:00+08:00"
        self.assertTrue(validate_row(row)[0])

    def test_status_conflict_and_missing_status_notes(self):
        self.assertTrue(validate_row(fixture(evidence_status="unavailable"))[0])
        errors, warnings = validate_row(fixture(price_php="", evidence_status="needs_verification"))
        self.assertEqual(errors, [])
        self.assertTrue(any("limitation needs" in w for w in warnings))

    def test_conversion_requires_source_and_human_review(self):
        self.assertTrue(validate_row(fixture(conversion_rate_pct="2"))[0])
        errors, warnings = validate_row(fixture(conversion_rate_pct="2", conversion_source="QA authorized experiment"))
        self.assertEqual(errors, [])
        self.assertTrue(any("denominator" in w for w in warnings))

    def test_formula_and_control_risks(self):
        for value in ("=HYPERLINK(1)", "+SUM(1)", "@SUM(1)", "-SUM(1)", "  =1+1", "\t=1", "\r=1", "\n=1", "\ufeff=1", "\u00a0=1"):
            with self.subTest(value=value):
                self.assertTrue(validate_row(fixture(product_name=value))[0])

    def test_csv_utf8_bom_quotes_and_unicode(self):
        self.write([fixture(product_name='QA, "香り" café')])
        payload = self.path.read_bytes()
        self.path.write_bytes(b"\xef\xbb\xbf" + payload)
        self.assertEqual(validate(self.path)[0], [])
        self.assertEqual(read_csv(self.path)[1][0]["product_name"], 'QA, "香り" café')

    def test_header_short_extra_and_bad_encoding(self):
        for payload in (b"", b"wrong,header\n", (",".join(HEADER) + "\nshort,row\n").encode(),
                        (",".join(HEADER) + "\n" + ",".join(["x"] * (len(HEADER) + 1))).encode(), b"\xff\xfe"):
            with self.subTest(payload=payload[:20]):
                self.path.write_bytes(payload)
                self.assertTrue(validate(self.path)[0])

    def test_legacy_and_extended_headers(self):
        row = fixture()
        row.update(updated_at="", missing_information="")
        self.write([row], HEADER + EXTRA_FIELDS)
        self.assertEqual(validate(self.path)[0], [])


class EntryTests(TemporaryCSV):
    def test_add_with_backup_and_manila_timestamp(self):
        self.write([])
        before = self.path.read_bytes()
        values = {k: v for k, v in fixture().items() if k not in {"listing_id", "observed_at"}}
        row, _, backup = save_observation(self.path, values)
        self.assertEqual(backup.read_bytes(), before)
        self.assertTrue(row["listing_id"].startswith("OBS-"))
        self.assertEqual(timestamp(row["observed_at"]).utcoffset(), timedelta(hours=8))
        self.assertIn("conversion_rate_pct", row["missing_information"])
        self.assertEqual(row["updated_at"], "")

    def test_edit_preserves_provenance_and_records_update(self):
        before = self.path.read_bytes()
        old = read_csv(self.path)[1][0]
        new, _, backup = save_observation(self.path, {"product_name": "QA corrected name"}, edit_id="TEST-1")
        for field in ("listing_id", "listing_url", "observed_at"):
            self.assertEqual(new[field], old[field])
        self.assertGreater(timestamp(new["updated_at"]), timestamp(old["observed_at"]))
        self.assertEqual(backup.read_bytes(), before)
        self.assertEqual(len(read_csv(self.path)[1]), 1)

    def test_invalid_mutations_leave_bytes_unchanged(self):
        before = self.path.read_bytes()
        for values in ({"observed_at": now_iso()}, {"listing_id": "X"}, {"listing_url": "https://example.com/other"},
                       {"product_name": "=1+1"}, {"price_php": "NaN"}, {"unknown": "x"}, {"product_name": ""}):
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    save_observation(self.path, values, edit_id="TEST-1")
                self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse((self.folder / "backups").exists())

    def test_duplicate_blocked_and_repeat_explicit(self):
        values = {k: v for k, v in fixture().items() if k not in {"listing_id", "observed_at"}}
        with self.assertRaisesRegex(ValueError, "already exists"):
            save_observation(self.path, values)
        row, _, _ = save_observation(self.path, values, repeat=True)
        self.assertNotEqual(row["listing_id"], "TEST-1")
        self.assertEqual(len(read_csv(self.path)[1]), 2)

    def test_edit_missing_id(self):
        with self.assertRaises(ValueError):
            save_observation(self.path, {"product_name": "QA"}, edit_id="absent")

    def test_edit_can_repair_invalid_record_and_refresh_gaps(self):
        self.write([fixture(price_php="not numeric")])
        row, _, _ = save_observation(self.path, {"price_php": ""}, edit_id="TEST-1")
        self.assertIn("price_php", row["missing_information"])
        row, _, _ = save_observation(self.path, {"price_php": "100"}, edit_id="TEST-1")
        self.assertNotIn("price_php", row["missing_information"])

    def test_cli_list_search_show_edit_and_errors(self):
        for args, expected, status in ((["list"], "TEST-1", 0), (["search", "测试"], "TEST-1", 0),
                                       (["search", "unmatched"], "0 observation", 0),
                                       (["show", "TEST-1"], "listing_url", 0), (["show", "absent"], "not found", 1),
                                       (["edit", "TEST-1", "--set", "subcategory=QA edit"], "Saved", 0),
                                       (["edit", "TEST-1", "--set", "bad"], "requires FIELD=VALUE", 1)):
            with self.subTest(args=args), contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(out):
                self.assertEqual(entry_main(["--csv", str(self.path)] + args), status)
                self.assertIn(expected, out.getvalue())

    def test_interactive_numeric_retry_and_clearing(self):
        row = fixture()
        answers = []
        for field in HEADER:
            if field in {"listing_id", "observed_at", "listing_url", "market", "currency"}:
                continue
            if field == "price_php":
                answers += ["bad", "-"]
            else:
                answers.append("")
        answers.append("")
        with patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(io.StringIO()):
            values = prompt_values(row)
        self.assertEqual(values["price_php"], "")


class ScreeningTests(unittest.TestCase):
    def test_missing_data_all_unknown(self):
        result = screen([fixture(price_php="", evidence_status="needs_verification")])
        self.assertEqual({v["state"] for v in result["gates"].values()}, {"UNKNOWN"})
        self.assertEqual({v["state"] for v in result["channel_fit"].values()}, {"UNKNOWN"})
        self.assertEqual(result["decision"], "requires_further_research")
        self.assertEqual({v["state"] for v in screen([], dossier())["gates"].values()}, {"UNKNOWN"})

    def test_verified_evidence_passes_proposed_rules(self):
        result = screen([fixture()], dossier())
        self.assertEqual({v["state"] for v in result["gates"].values()}, {"PASS"})
        self.assertEqual(result["gates"]["trend"]["value"], 100)
        self.assertEqual(result["decision"], "candidate_for_human_review")

    def test_verified_contradiction_fails(self):
        data = dossier()
        data["evidence"]["demand"]["value"] = 1
        data["evidence"]["conversion"]["converted_visitors"] = 1
        data["evidence"]["competition"]["value"] = 10
        data["evidence"]["trend"]["points"][1]["value"] = 5
        result = screen([fixture()], data)
        self.assertEqual({v["state"] for v in result["gates"].values()}, {"FAIL"})
        self.assertEqual(result["decision"], "does_not_meet_proposed_screen")

    def test_raw_numeric_claims_do_not_pass_without_dossier(self):
        result = screen([fixture(sales_indicator="1k+ sold", conversion_rate_pct="90", conversion_source="badge", seven_day_trend_pct="100", seller_count="0")])
        self.assertEqual({v["state"] for v in result["gates"].values()}, {"UNKNOWN"})

    def test_missing_policy_verification_and_foreign_ids(self):
        for change in ("policy", "verified", "source_ids", "status"):
            data = dossier()
            rows = [fixture()]
            if change == "policy":
                data["policy"] = {}
            elif change == "verified":
                for evidence in data["evidence"].values():
                    evidence["verified"] = False
            elif change == "source_ids":
                for evidence in data["evidence"].values():
                    evidence["source_listing_ids"] = ["ABSENT"]
            else:
                rows = [fixture(evidence_status="needs_verification")]
            with self.subTest(change=change):
                self.assertEqual({v["state"] for v in screen(rows, data)["gates"].values()}, {"UNKNOWN"})

    def test_trend_comparability_and_zero_baseline(self):
        points = dossier()["evidence"]["trend"]["points"]
        self.assertEqual(seven_day_change(points), 100)
        for field, value in (("comparison_key", "other variant"), ("window", "monthly"),
                             ("observed_at", "2026-11-23T12:00:00+08:00"), ("metric", "price_php"),
                             ("window_hours", 168), ("count_basis", "lifetime"), ("source", "https://example.com/other")):
            changed = [dict(p) for p in points]
            changed[1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                seven_day_change(changed)
        points[0]["value"] = 0
        with self.assertRaisesRegex(ValueError, "zero baseline"):
            seven_day_change(points)

    def test_conversion_denominator_authorization(self):
        for field, value in (("visitors", 0), ("converted_visitors", 101), ("authorized", False), ("attribution_window", "")):
            data = dossier()
            data["evidence"]["conversion"][field] = value
            with self.subTest(field=field):
                self.assertEqual(screen([fixture()], data)["gates"]["conversion"]["state"], "UNKNOWN")

    def test_three_channels_scoring_threshold_and_missing(self):
        values = {name: {"reviewed_by": "QA", "scores": dict.fromkeys(FIT_CRITERIA, value),
                         "rationale": dict.fromkeys(FIT_CRITERIA, "QA proposed judgment")}
                  for name, value in (("short_video", 3.5), ("livestream", 3), ("search", 4))}
        result = channel_fit(values)
        self.assertEqual([result[c]["state"] for c in ("short_video", "livestream", "search")], ["PASS", "FAIL", "PASS"])
        del values["search"]["scores"]["audience_fit"]
        self.assertEqual(channel_fit(values)["search"]["state"], "UNKNOWN")
        values["short_video"]["scores"]["audience_fit"] = 6
        self.assertEqual(channel_fit(values)["short_video"]["state"], "UNKNOWN")

    def test_malformed_dossier_does_not_crash(self):
        for data in (None, [], {"evidence": []}, {"policy": []}, {"channel_fit": []}):
            self.assertEqual(screen([fixture()], data)["decision"], "requires_further_research")

    def test_invalid_observations_cannot_pass(self):
        result = screen([fixture(rating="9")], dossier())
        self.assertEqual({value["state"] for value in result["gates"].values()}, {"UNKNOWN"})


class PipelineTests(TemporaryCSV):
    def test_processing_normalizes_reports_and_preserves_raw(self):
        self.write([fixture(category=" Wellness ", platform=" SHOPEE ", price_php=" 100 ")])
        before = self.path.read_bytes()
        output, report = self.pipeline()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(report["errors"], [])
        row = read_csv(output / "cleaned_observations.csv")[1][0]
        self.assertEqual((row["category"], row["platform"], row["price_php"]), ("wellness", "shopee", "100"))
        stats = json.loads((output / "category_marketplace_summary.json").read_text())[0]
        self.assertEqual(stats["price_php_mean"], 100)
        self.assertIsNone(stats["rating_mean"])
        self.assertEqual(stats["rating_count"], 0)
        result = next(iter(report["opportunities"].values()))
        self.assertEqual(result["gates"]["conversion"]["state"], "UNKNOWN")
        card = next((output / "opportunity_cards").glob("*.md")).read_text()
        self.assertIn("REQUIRES FURTHER RESEARCH", card)
        self.assertNotIn("{{", card)
        self.assertIn("72-hour readout", card)

    def test_empty_pipeline(self):
        self.write([])
        output, report = self.pipeline()
        self.assertEqual(report["input_rows"], 0)
        self.assertEqual(report["opportunities"], {})
        self.assertEqual(read_csv(output / "cleaned_observations.csv")[1], [])
        self.assertEqual(json.loads((output / "category_marketplace_summary.json").read_text()), [])

    def test_structure_rejected_without_overwrite(self):
        self.path.write_text("bad,header\n", encoding="utf-8")
        output, report = self.pipeline()
        self.assertTrue(report["errors"])
        self.assertFalse((output / "cleaned_observations.csv").exists())
        self.assertEqual(self.path.read_text(), "bad,header\n")

    def test_duplicates_all_quarantined(self):
        self.write([fixture(), fixture(listing_id="TEST-2")])
        output, report = self.pipeline()
        self.assertEqual((report["cleaned_rows"], report["quarantined_rows"]), (0, 2))
        self.assertEqual(len(report["duplicate_listing_groups"]), 1)
        self.assertEqual(read_csv(output / "cleaned_observations.csv")[1], [])

    def test_injection_and_invalid_numeric_quarantined_as_json(self):
        self.write([fixture(product_name="=1+1"), fixture(listing_id="TEST-2", listing_url="https://shopee.ph/QA-i.1.3", price_php="NaN")])
        output, report = self.pipeline()
        self.assertEqual((report["cleaned_rows"], report["quarantined_rows"]), (0, 2))
        self.assertIn("=1+1", (output / "quarantined_rows.json").read_text())
        self.assertNotIn("=1+1", (output / "cleaned_observations.csv").read_text())

    def test_unverified_values_not_in_statistics(self):
        self.write([fixture(evidence_status="needs_verification", collector_notes="QA unverified")])
        output, _ = self.pipeline()
        stats = json.loads((output / "category_marketplace_summary.json").read_text())[0]
        self.assertIsNone(stats["price_php_mean"])
        self.assertEqual(stats["price_php_count"], 0)

    def test_large_finite_values_do_not_overflow_summary(self):
        self.write([fixture(price_php="1e308"), fixture(listing_id="TEST-2", price_php="1e308",
                                                     listing_url="https://shopee.ph/QA-i.1.3")])
        output, report = self.pipeline()
        self.assertEqual(report["errors"], [])
        stats = json.loads((output / "category_marketplace_summary.json").read_text())[0]
        self.assertEqual(stats["price_php_mean"], 1e308)
        self.assertEqual(stats["price_php_median"], 1e308)

    def test_repeat_runs_preserve_previous_outputs(self):
        output, _ = self.pipeline()
        before = (output / "data_quality.json").read_bytes()
        second, _ = self.pipeline()
        self.assertNotEqual(output, second)
        self.assertEqual((output / "data_quality.json").read_bytes(), before)

    def test_grouping_and_real_trend_via_reviewed_dossier(self):
        row = fixture(opportunity_id="QA-CONCEPT")
        self.write([row, fixture(listing_id="TEST-2", category="beauty", platform="lazada", listing_url="https://www.lazada.com.ph/products/qa.html")])
        evidence_path = self.folder / "evidence.json"
        evidence_path.write_text(json.dumps({"opportunities": {"QA-CONCEPT": dossier()}}))
        output, report = self.pipeline(evidence_path=evidence_path)
        self.assertEqual(report["opportunities"]["QA-CONCEPT"]["gates"]["trend"]["value"], 100)
        self.assertEqual(len(json.loads((output / "category_marketplace_summary.json").read_text())), 2)
        self.assertIsNotNone(report["evidence_sha256"])

    def test_evidence_json_rejects_ambiguous_and_nonfinite(self):
        path = self.folder / "evidence.json"
        for value in ('{"opportunities":{},"opportunities":{}}', '{"opportunities":{"QA":NaN}}', '[]', '{"opportunities":[]}'):
            path.write_text(value)
            with self.subTest(value=value), self.assertRaises(ValueError):
                load_dossiers(path)

    def test_cli_exit_codes_and_cwd_independence(self):
        for script, args in (("validate_observations.py", [str(self.path)]),
                             ("process_observations.py", ["--input", str(self.path), "--output-dir", str(self.folder / "out")]),
                             ("add_observation.py", ["--csv", str(self.path), "list"])):
            result = subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args], cwd=self.folder, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.path.write_text("bad,header\n")
        result = subprocess.run([sys.executable, str(ROOT / "scripts/validate_observations.py"), str(self.path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)


if __name__ == "__main__":
    unittest.main()
