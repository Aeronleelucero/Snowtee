# SNOWTEE Inner Life — research workspace

A local, provenance-first Philippine marketplace research workflow for Ray's four-week assessment. The existing project and first real observation have been preserved. There is **1 genuine recorded listing observation**, with marketplace metrics still unverified. No scraping, external calls, fabricated market data or commercial actions are performed by these tools.

## Run the tools

Use the existing Python 3.14 `.venv`; do not recreate it. `pandas` is required only for processing. Validation, entry and tests otherwise use the standard library. No new dependency was added.

```bash
cd /home/aeronlee/repos/Work/SNOWTEE/snowtee-inner-life-day1

# Browse and inspect
.venv/bin/python scripts/add_observation.py list
.venv/bin/python scripts/add_observation.py search 'Perf & Co.'
.venv/bin/python scripts/add_observation.py show OBS-b8d7c4fd45e7

# Interactive entry; no arguments also starts entry for compatibility
.venv/bin/python scripts/add_observation.py add

# Interactive edit; blank keeps a value, a single '-' clears an optional field
.venv/bin/python scripts/add_observation.py edit OBS-b8d7c4fd45e7

# Validate, process real input, run isolated QA fixtures
.venv/bin/python scripts/validate_observations.py
.venv/bin/python scripts/process_observations.py
.venv/bin/python -m unittest discover -s tests -v
```

All default paths resolve from the project, independent of shell working directory. An alternate dataset can be supplied with entry's `--csv PATH` **before the subcommand**, the validator's positional `PATH`, or the processor's `--input PATH`. The source CSV must already exist with its valid header; these tools do not recreate the project.

For a confirmed later visit to the same listing, use `.venv/bin/python scripts/add_observation.py add --repeat`. This creates a new observation ID and current timestamp and requires a later time than existing visits. It is not a way to fabricate historical observations. Same-listing visits on the same Manila date generate a warning; same-instant duplicates or reused observation IDs are errors. Variant changes require explicit notes; follow-up counts are not automatically comparable.

`--set FIELD=VALUE` supports non-interactive adds and edits, validates before saving, and explicitly requests the local write without an extra confirmation. Supply all required fields on add, quoting shell values. This example uses the current supported subcategory:

```bash
.venv/bin/python scripts/add_observation.py edit OBS-b8d7c4fd45e7 \
  --set 'subcategory=home fragrance / reed diffuser'
```

Interactive entry is recommended. Never pass credentials or unnecessary personal information. Observation ID, original URL on edits, observation timestamp, last-update timestamp and generated missing-field list cannot be changed through `--set`. Correct a wrong source URL with an explicitly documented new observation rather than silently rewriting provenance.

## Data and compatibility

- `data/raw/market_observations.csv`: one row per actual observation. The original 26 fields/order remain intact. `listing_id` is the local **observation** ID, not the marketplace's product identifier.
- `docs/data_dictionary.csv`: exact required fields, accepted values, numeric bounds and evidence meanings.
- Optional appended fields: `updated_at` records a local edit; `missing_information` lists blank metric fields. The CLI appends these on its first write; the original 26-column format still validates/processes. Old rows receive blank extension values, with no invented historical edit dates.
- `collector_notes` explains why information is missing: not collected, not displayed, inaccessible, unverified, or unavailable. The generated list tracks blank fields, not a claim that a source cannot supply them.
- `research/opportunities.csv`: existing concept register retained unchanged. The processor creates derived `screening.json` and cards, rather than overwriting this human-maintained register.
- `research/opportunity-cards/TEMPLATE.md`: the existing card structure now has renderable tokens, all four gates, all three channels, missing evidence and a proposed 72-hour experiment.
- `experiments/predictions/TEMPLATE.md` and `reports/DAILY_REPORT_TEMPLATE.md`: retained for human predictions and daily reporting.

Categories: `wellness`, `beauty`, `high-tech`. Marketplaces: `shopee`, `lazada`, `tiktok_shop`. Market/currency: `PH`/`PHP`. Methods: `manual_public`, `authorized_export`, `authorized_api`. Statuses: `observed`, `needs_verification`, `unavailable`; no new status was necessary. Channels: blank, `unknown`, `short_video`, `livestream`, `search`.

UTF-8 and optional UTF-8 BOM inputs are supported. Canonical cleaning trims surrounding whitespace and normalizes enum case; source URLs remain exact in raw storage. Numeric values must be finite, prices/counts nonnegative, ratings 0–5, conversion 0–100. Counts require integer digits. Blank always means unknown; zero is only an actually observed value. Signed negative numeric trends are valid, not spreadsheet formulas.

## Storage and validation safety

Every successful CLI mutation first creates an exclusive, timestamped, byte-for-byte backup under `data/raw/backups/` (or a sibling `backups/` for an alternate CSV). The existing `market_observations.backup.csv` is untouched. Writes replace the source atomically; invalid input leaves it unchanged. An edit preserves the ID, exact URL and original observation timestamp. A local edit is not a fresh marketplace observation. Use one writer at a time; this local CSV workflow is not a multi-user database. It detects changes while reading/editing, but does not provide transaction locking against other programs.

Errors include missing required fields, malformed headers/rows, invalid UTF-8, invalid enums/HTTPS URLs/numbers/timestamps, duplicate observation identities, conversion rate without a source, contradictory unavailable metrics, and spreadsheet formula/control risks. Missing price, sales, review, conversion, trend or competition evidence produces meaningful **warnings**, not rejection. `observed` with no metrics also warns. Empty datasets are valid structures but warn that no evidence exists. Validator exit status: 0 with no errors (warnings allowed), 1 with errors.

CSV text cells beginning with `=`, `+`, `-`, `@` after whitespace and embedded tab/newline/carriage-return/control/BOM characters are rejected. A finite negative numeric value is permitted only in numeric fields and still checked against its bounds. Do not weaken this for spreadsheet convenience. If a legitimate title starts with these characters, have a human document a safe transcription and its exact source; don't open untrusted raw CSV directly in a spreadsheet. Pipeline quarantine is JSON, not executable CSV. Formula protection is deliberately conservative; raw files edited outside the CLI remain untrusted until validated.

## Pipeline output

Each processor run creates a new `data/processed/<Asia-Manila timestamp>/` directory; previous runs and raw data are retained:

| Output | Contents |
|---|---|
| `cleaned_observations.csv` | valid normalized observations, no imputation; blank values retained |
| `quarantined_rows.json` | invalid/conflicting raw rows and reasons; all conflicting duplicates excluded |
| `category_marketplace_summary.csv` / `.json` | counts and price/rating/review descriptive stats by category and marketplace |
| `data_quality.json` / `.md` | raw/evidence SHA-256 hashes, errors, warnings, repeated listings, missing evidence and screening results |
| `screening.json` | four evidence states, independent channel scores, reasons, source IDs and pending review |
| `opportunity_cards/*.md` | generated cards using the existing template; safe filenames |

Statistics use valid rows marked `observed`, with per-metric availability counts. No values means blank/null descriptive statistics, never synthetic zero prices/ratings. Row count and available-value count may legitimately be zero. Statistics describe captured observations, may include repeated visits and variant-specific prices, and do not establish independent orders or market-wide demand. Unverified metrics are retained in cleaned rows but excluded from summaries. Screening requires separate reviewed evidence. Structural errors reject processing with a report; row errors produce partial valid outputs and quarantine, with exit status 1. Empty data yields empty outputs and an explicit warning.

With authorized reviewed evidence available:

```bash
.venv/bin/python scripts/process_observations.py \
  --input data/raw/market_observations.csv \
  --output-dir data/processed \
  --evidence research/screening_evidence.json
```

Create that evidence file only from real measurements using [docs/SCREENING.md](docs/SCREENING.md). It is intentionally absent until evidence exists. Four PASS gates require human-reviewed provenance and explicit proposed thresholds. No default demand/conversion/competition targets are invented. Seven-day change is calculated only from compatible measured order windows exactly seven days apart; zero baseline stays unknown. No sales-badge parsing, invented history or inferred conversion is performed. Each channel uses four fully explained 1–5 criteria with a proposed equal-weight mean and the requested 3.5 minimum. Scores do not prove conversion or authorize a launch.

## First observation and next collection block

The Perf & Co. record is named **Perf & Co. Reed Diffuser 50ml / 150ml**, category `wellness`, subcategory `home fragrance / reed diffuser`, status `needs_verification`. Sizes come from the existing title/URL, not a verified selected variant. The original exact tracking URL, ID `OBS-b8d7c4fd45e7` and timestamp `2026-11-30T14:41:13+08:00` are preserved. The original title's longevity wording is not an independently verified performance claim. Price, product rating, review count, sales indicator, measured conversion, seven-day demand and competition evidence remain absent. All four gates and all channel-fit assessments remain UNKNOWN; further research is required.

To reach 10 genuine Philippine listing observations:

1. Revisit the existing source manually through permitted access; if blocked, record the limitation and do not bypass it. Correct transcription with `edit`; a fresh visit belongs in `add --repeat` and counts as a visit, not an additional distinct listing.
2. Collect **9 additional distinct listings** so the sample contains 10 unique sources. Proposed sampling: make the total 4 wellness (including this diffuser), 3 beauty, 3 high-tech, spanning Shopee/Lazada/TikTok Shop where permitted. This is a practical sampling suggestion, not a representative market sample or company rule. Log any coverage gaps.
3. For each listing capture the exact title/URL, PH marketplace, current Manila timestamp, documented variant and displayed PHP price; transcribe product rating, review count, badge wording and stated sales period only when actually visible. Record missing/unverified fields and access limitations. Capture no unnecessary personal data.
4. Search/list before adding, retain source evidence through approved means, and check each record against its source. `observed` requires actual captured evidence; retain `needs_verification` where appropriate. Validate after each collection batch.
5. Document a consistent, bounded comparison query for competition. Ask for authorized aggregate orders/visitor analytics and attribution before making demand/conversion claims; public pages may never provide these.
6. Arrange genuinely comparable follow-up measurements seven days apart, with the same variant/source/population and equal reporting windows. One day of observations cannot demonstrate a seven-day rise.
7. Re-run the pipeline, review warnings/cards and have Ray review thresholds, channel judgments and any proposed experiment. No listing publication, advertising, spend or supplier/customer contact is authorized by collection or screening.

QA uses temporary fixtures exclusively; no synthetic rows enter production. See [reports/IMPLEMENTATION_REPORT.md](reports/IMPLEMENTATION_REPORT.md) for the actual validation/test results and first output paths.
