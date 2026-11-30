# Day 1 implementation and QA report

Date: November 30, 2026 (Asia/Manila). Runtime checked locally: Python 3.14.10, pandas 3.1.1. Existing `.venv` used; no dependencies installed or changed.

## Outcome and real evidence

One genuine recorded observation remains: `OBS-b8d7c4fd45e7`, Perf & Co. Reed Diffuser 50ml / 150ml, wellness / home fragrance / reed diffuser, Shopee PH. The selected size/variant and live marketplace metrics are unverified. The existing record already had a clearer title and `needs_verification` before this work; its previous validator reported zero warnings. The changes refine that title, remove unsupported performance wording from the product name, clarify limitations, and restore meaningful missing-evidence warnings.

The exact original source tracking URL, original ID and `2026-11-30T14:41:13+08:00` observation timestamp are unchanged. No real listing was added, removed or replaced by a test fixture. `updated_at=2026-11-30T14:55:35.190990+08:00` records the local correction, not another marketplace visit.

Backup created **before** correction:

- [Byte-for-byte backup](../data/raw/backups/market_observations-20261130T145535191475+0800-f41fb42f7700.csv)
- Backup/pre-edit SHA-256: `f41fb42f7700b60c9fc274c31f65e401d455cdeaacb6f1c77355cb71d734c6d0`
- Corrected raw SHA-256: `ab7ad1ecdf1524bd011a4ef24eb71b8e9f8397dc73f5ad11f4cf37b35a699faa`
- The older `data/raw/market_observations.backup.csv` was retained unchanged.

## Files created or modified

Modified:

- [README.md](../README.md): actual status, exact commands, schema compatibility, evidence rules, output descriptions, storage limits and a plan to reach 10 genuine distinct listings.
- [scripts/add_observation.py](../scripts/add_observation.py): interactive/non-interactive add, list, show, search, edit, explicit later re-observation, validation, immutable provenance, Manila timestamps, managed update/missing fields, backups and atomic writes.
- [scripts/validate_observations.py](../scripts/validate_observations.py): shared contract, human-readable errors/warnings and meaningful exit codes; legacy CSV support retained.
- [docs/data_dictionary.csv](../docs/data_dictionary.csv): status and provenance rules, numeric bounds, limitations and optional appended `updated_at` / `missing_information` definitions.
- [data/raw/market_observations.csv](../data/raw/market_observations.csv): backed-up correction; 1 preserved genuine row, no new market metrics.
- [research/opportunity-cards/TEMPLATE.md](../research/opportunity-cards/TEMPLATE.md): renderable version of existing structure, evidence, three channels, predictions, approvals, 72-hour experiment and decision framework.

Created:

- [scripts/observation_common.py](../scripts/observation_common.py): schema, normalization, HTTPS/numeric/formula/timestamp checks, listing identity, safe storage and evidence gaps.
- [scripts/process_observations.py](../scripts/process_observations.py): pandas processing, quarantine, category/marketplace summaries, SHA-256/runtime provenance, reports, screening and template-based cards; every run uses a new directory.
- [scripts/screen_opportunities.py](../scripts/screen_opportunities.py): PASS/FAIL/UNKNOWN evidence gates, explicit proposed thresholds, validated seven-day calculation, authorized conversion denominator and three independent channel-fit assessments.
- [docs/SCREENING.md](../docs/SCREENING.md): evidence JSON contract, verification requirements, proposed thresholds and scoring assumptions.
- [tests/test_workflows.py](../tests/test_workflows.py): temporary QA fixtures only; no production mutation.
- [First research opportunity card](../research/opportunity-cards/OBS-b8d7c4fd45e7.md): generated from the existing template and genuine row; requires further research.
- This report; the backup above; timestamped processor output directories listed below.

Existing requirements, human opportunity register, daily-report/prediction templates, environment, credentials and virtual-environment configuration were retained. No Git commit or push occurred.

## Tests and actual results

Final verification commands:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q scripts tests
.venv/bin/python scripts/validate_observations.py
.venv/bin/python scripts/process_observations.py
.venv/bin/python scripts/add_observation.py list
.venv/bin/python scripts/add_observation.py search 'Perf & Co.'
```

- Automated tests: **46 run, 46 passed, 0 failures, 0 errors**. Intermediate suites of 43 and 45 tests also passed as checks were added. No unresolved test failures.
- Compilation: passed, exit 0.
- Real-data validator: **Checked 1 observation rows: 0 error(s), 6 warning(s)**, exit 0.
- Real-data pipeline: **1 input, 1 cleaned, 0 quarantined; 0 errors, 6 warnings**, exit 0.
- List/search: both returned the one genuine record, exit 0.
- Additional assertions verified exact original ID/URL/timestamp preservation, backup hash, unchanged raw input during processing, dictionary/schema field alignment, generated report counts/hash and complete template substitution.

Tests cover empty datasets, required/optional values, enums, malformed headers/rows, invalid numbers/URLs, duplicates/tracking variants/timezone-equivalent duplicates, intentional repeats, editing and repair, immutable timestamps/provenance, missing conversion, PASS/FAIL/UNKNOWN evidence, seven-day comparison/zero baseline, channel score completeness/thresholds, UTF-8/BOM/quoted Unicode, formula/control injection, quarantine, summaries including finite-value overflow, repeated output preservation, evidence JSON validation, and CLI behavior/exit statuses from another working directory.

The six real-data warnings are deliberate:

1. `needs_verification`: metrics are not verified for screening.
2. Missing `price_php`, `rating`, `review_count`, `sales_indicator`, `seven_day_trend_pct`, `conversion_rate_pct`, `seller_count`.
3. Demand evidence missing; missing sales information does not reject the product.
4. Conversion unknown; no authorized measured conversion.
5. Seven-day trend unknown; comparable time-series evidence required.
6. Competition unknown; no scoped seller count.

## Generated artifacts

Final verified output: [data/processed/20261130T145943595477+0800](../data/processed/20261130T145943595477+0800/).

- [Data quality report](../data/processed/20261130T145943595477+0800/data_quality.md)
- [Machine-readable quality/provenance](../data/processed/20261130T145943595477+0800/data_quality.json)
- [Cleaned observations](../data/processed/20261130T145943595477+0800/cleaned_observations.csv)
- [Category/marketplace summary](../data/processed/20261130T145943595477+0800/category_marketplace_summary.json)
- [Screening results](../data/processed/20261130T145943595477+0800/screening.json)
- [Generated first card](../research/opportunity-cards/OBS-b8d7c4fd45e7.md)

The earlier real-data run `data/processed/20261130T145559132181+0800/` is retained for traceability; it used the earlier template/code revision. The final run records code/template hashes and runtime versions. Descriptive price/rating/review means and other numeric statistics are null/blank because no valid observed metrics exist; availability counts of zero describe missing data, not measured marketplace zeros.

## Limits and next collection steps

All four gates and all three channel-fit assessments are UNKNOWN. No thresholds for demand/conversion/competition and no numerical channel scores were invented. The 25% channel weights/anchors are proposed; 3.5 is the requested minimum. Human-attested evidence remains dependent on honest source review, not independent automated verification. The CSV workflow supports one writer at a time and does not provide database-style transaction locking. Formula checks intentionally reject some legitimate leading punctuation and multiline text.

Missing information: verified current price and selected variant; product rating/review count; actual displayed sales wording and any stated period; authorized measured orders; comparable equal-window order measurements seven days apart; eligible/converted visitor counts with attribution and authorization; scoped competitor/seller evidence; reasoned channel scores; economics and approvals. Marketplace access was not attempted or scraped. No advertising, listing publication, spend, supplier/customer contact or experiment was launched.

Next: manually verify the existing listing through permitted access, then collect **9 additional distinct Philippine listings** (suggested total: 4 wellness including this one, 3 beauty, 3 high-tech), recording actual source/time/variant and visible metrics or explicit limitations. Search before adding; validate each batch. Record genuine later visits with `--repeat`, but don't count them as new distinct listings. Request permitted aggregate analytics for demand/conversion, document a competition-counting method, schedule comparable measurements seven days apart, and re-run processing. Have Ray review proposed thresholds, channel judgments, predictions, risks and approvals before any experiment. Detailed collection steps and all tool commands are in the README.
