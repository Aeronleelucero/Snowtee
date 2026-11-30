# SNOWTEE Inner Life — Day 1 research workspace

**Status:** Empty templates only. No product listings, prices, reviews, sales, conversion rates, or marketplace evidence have been invented.

## Purpose
Create a provenance-first Philippines market scan before proposing opportunities or experiments. This is a preparation workspace, **not a live commercial launch**.

## Arch Linux quick start

```bash
# unzip the provided archive into a location you control
unzip snowtee-inner-life-day1.zip
cd snowtee-inner-life-day1
python --version
python scripts/validate_observations.py
```

Python 3 is the only runtime dependency. A blank observations CSV passes with 0 rows. To edit CSV, use LibreOffice/your editor if desired, but **preserve the headers** and use UTF-8. Avoid putting customer PII or secrets in the workspace.

## Day 1 workflow (about 3.5 hours plus breaks)
1. **40 min: inspect fields** — read `docs/data_dictionary.csv`, choose 3 product subcategories per lane.
2. **60 min: collect first 10 listings** — manually observe permitted public product pages, paste exact https URLs and local timestamps. No invented metrics.
3. **45 min: validate and clean** — run `python scripts/validate_observations.py`; resolve all errors, note unknowns.
4. **45 min: first opportunity draft** — copy `research/opportunity-cards/TEMPLATE.md` to a new file, group comparable listings; do not pass missing gates.
5. **20 min: report** — copy `reports/DAILY_REPORT_TEMPLATE.md` and summarize verified observations and blockers.

## Data model
- `data/raw/market_observations.csv`: **one row per actual listing observation**; multiple dates can be represented by distinct observation IDs.
- `research/opportunities.csv`: **one row per product concept** grouping source observation IDs; decision must be `inconclusive` if a required gate lacks evidence.
- `docs/data_dictionary.csv`: required/optional fields, valid values and checks.
- `research/opportunity-cards/TEMPLATE.md`: the 4 gates, channel fit, pre-registered prediction, 72h readout.
- `experiments/predictions/TEMPLATE.md`: freeze estimates and success/stop conditions **before** any approved test.

## Evidence rules
- Every observation has a source URL and timezone-aware observation timestamp.
- Visible sales badges are **indicators**, not independently verified orders or conversion rates. Preserve displayed wording.
- Seven-day trend requires compatible observations seven days apart, or a sourced authorized time series. Leave blank otherwise.
- Conversion requires authorized analytics or an attributable first-party test; include `conversion_source`.
- Four gates: demand, trend, conversion, competition. Unknown ≠ pass. Apply red lines before final recommendation.
- Channel-fit scoring is a **proposed** average of four 1–5 criteria (visual demonstrability, audience fit, purchase convenience, execution feasibility). 3.5/5 threshold comes from Ray; scoring weights should be confirmed with him.
- Do not automate restricted scraping, bypass CAPTCHAs, save personal data, or publish/contact/spend without human approval.

## Readiness / next work
- `python scripts/validate_observations.py` should produce `Checked 0 observation rows: 0 error(s), 0 warning(s)` initially.
- Record 10 observed listings on Day 1; extend to 20–30 opportunities in the Week 1 plan once approved.
- The first opportunity card should show unknown gates explicitly; no claims about 7-day rises from one day of observation.

## Milestone to Ray
Reply by Thursday, Dec 3, 2026 with your execution plan, true model results, compensation expectation, and earliest start date. The four-week project starts after agreement/permissions.
