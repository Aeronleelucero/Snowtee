# Screening and channel-fit contract

The four gates use `PASS`, `FAIL`, `UNKNOWN`. Missing evidence always yields `UNKNOWN`; contradictory verified measurements yield `FAIL`. The current listing has four UNKNOWN gates. These are research screens, not a permission to launch or a statistical proof of market-wide demand.

Raw `observed` means the collector captured visible evidence. It does not certify analytics, conversion, trend or competition. A review/sold badge cannot establish independently verified orders, a visitor denominator, or a rate. A row's `seven_day_trend_pct` is a recorded claim, not a trusted calculation.

## Proposed rules and evidence

No company-approved numeric thresholds for demand, conversion or competition were supplied. The implementation deliberately has no default numeric cutoffs. A user-provided threshold and rationale are mandatory for every gate, including trend. Every result states that its rule is proposed. Thresholds should be reviewed by Ray before interpreting a result commercially. The framework evaluates documented thresholds; it does not infer or assert their approval.

| Gate | Measurement | Proposed comparison | Required additional evidence |
|---|---|---|---|
| Demand | Authorized measured orders, in a stated window/scope | value >= positive threshold, in orders | authorization, measurement window; public badges alone are insufficient |
| Trend | Percent change of comparable measured order totals | change > nonnegative threshold, in percent | exactly two endpoints seven elapsed days apart; equal bounded reporting windows; identical source, metric, comparison key and count basis |
| Conversion | Converted unique visitors / eligible unique visitors * 100 | rate >= positive threshold <=100 | authorization, positive visitor denominator, converted visitors <= visitors, attribution window |
| Competition | Comparable distinct seller count | count <= nonnegative threshold, in sellers | reviewed query/geography/product-variant scope and counting method; cannot infer from one listing |

A seven-day percent change is `(current - baseline) / baseline * 100`. Each point must count orders **within a reporting window**, not lifetime cumulative badges. The current implementation supports two explicit endpoints with window durations of 1–168 hours. Endpoints must be exactly 168 elapsed hours apart, with identical `window_hours`. Baseline zero, missing points, differing variants/windows/sources or insufficient history yield UNKNOWN. It does not interpolate or treat price/rating changes as demand trends. More advanced trend models are deliberately out of scope.

## Optional evidence JSON

Run the pipeline once to find the concept key in `screening.json`. If raw `opportunity_id` is populated it is the concept key; otherwise the pipeline derives a stable `LISTING-...` key from canonical listing identity. This never changes raw observation IDs or assigns a raw opportunity ID.

Create your own UTF-8 JSON file with `{"opportunities": {}}` initially. Do not invent measurements to fill it. The following is a shape reference, **not valid measurement data**; replace placeholders only with authorized, reviewed evidence. Omit unknown gates. Test-only numerical examples live exclusively in `tests/test_workflows.py`.

```json
{
  "opportunities": {
    "<concept key from screening.json>": {
      "policy": {
        "demand": {"threshold": null, "unit": "orders", "rationale": ""},
        "trend": {"threshold": null, "unit": "percent", "rationale": ""},
        "conversion": {"threshold": null, "unit": "percent", "rationale": ""},
        "competition": {"threshold": null, "unit": "sellers", "rationale": ""}
      },
      "evidence": {},
      "channel_fit": {}
    }
  }
}
```

Each evidence gate is an object requiring these common fields:

| Field | Meaning |
|---|---|
| `verified` | literal `true` only after an accountable human review |
| `reviewed_by` | accountable reviewer role/name; no unnecessary personal data |
| `verified_at` | timezone-aware review timestamp; at or after evidence observation and all trend endpoints |
| `observed_at` | timezone-aware evidence observation timestamp; not in future |
| `source` | authorized HTTPS analytics/report/product source; don't embed credentials or tokens |
| `source_listing_ids` | nonempty list of raw observation IDs belonging to this concept |
| `method` | how measurement and verification were performed; scope, counting and source reconciliation details |
| `scope` | geography, product/variant, channel, measurement population, and for competition the query and seller deduplication procedure |
| `metric`, `unit` | exact values from the table below |

Linked rows must have `evidence_status=observed` and valid fields. `verified=true` is a **human attestation**, not an automated verification of a website. The tools have no marketplace/analytics access and cannot detect a dishonest attestation. Reviewers must reconcile sources and actual raw measurements; accessible URLs alone do not prove their contents. Thresholds and evidence must describe the same period/population and appropriate business context. Avoid extrapolating a single listing to a whole category.

| Gate | `metric` | `unit` | Extra fields |
|---|---|---|---|
| `demand` | `measured_orders` | `orders` | `value`: nonnegative integer; `authorized`: true; `window`: explicit measurement period |
| `trend` | `measured_orders` | `percent` | `points`: exactly two point objects as below |
| `conversion` | `attributed_orders_per_visitor` | `percent` | `authorized`: true; `visitors`: positive integer; `converted_visitors`: nonnegative integer; `attribution_window`: definition |
| `competition` | `comparable_sellers` | `sellers` | `value`: nonnegative integer; complete method and scope |

Each trend point needs `observed_at`, `value` (nonnegative integer order count), `source` (identical authorized HTTPS endpoint/report URL), `comparison_key` (listing/variant, geography, population and metric scope), `window` (matching measurement-window definition), `window_hours` (matching numeric duration), `metric: "measured_orders"`, and `count_basis: "window_total"`. Cumulative/lifetime counts are unsupported. A bad/partial dossier yields UNKNOWN; structurally invalid JSON, duplicate JSON keys or non-finite constants produce a reported input error and a nonzero pipeline exit status.

## Independent channel fit

Assess `short_video`, `livestream`, and `search` separately. Each channel object requires `reviewed_by`, a `scores` object with **all four** keys below, and a `rationale` object with a nonempty explanation for each matching key:

- `demonstrability`: clarity of a truthful product-use/value demonstration for that channel.
- `audience_fit`: supported match between the channel audience and use case.
- `purchase_convenience`: variant/price clarity and ease of the permitted purchase journey; higher means easier.
- `execution_feasibility`: available creative, live-host or search assets and operational ability.

Every score must be 1–5 (fractional values allowed). Anchor 1 = weak/unsupported fit, 3 = plausible with material limitations, 5 = strong fit supported by specific observations/resources. The mean gives each criterion 25% weight. **These weights and anchors are proposed**, not company-approved. Minimum passing score is 3.5/5 as requested. All criteria require rationales; missing scores are UNKNOWN and never become zero or 5. Do not assign an audience score from imagined demographics. For fragrance, explicitly note that video cannot transmit scent. Channel fit never substitutes for measured conversion or the four evidence gates.

## Decision and approvals

- Any UNKNOWN gate: `requires_further_research`, including when another gate fails; individual failures remain visible.
- Complete evidence with any FAIL: `does_not_meet_proposed_screen`.
- Four PASS gates: `candidate_for_human_review`; channel fit, red lines, economics and approvals still apply.

A small learning experiment with UNKNOWN gates requires an explicit human decision on the unresolved risks and what will be learned. Scaling requires four PASS gates, a reviewed channel >=3.5, adequate sample/economics and human approval. No output authorizes spend, publishing, supplier/customer contact or collection of restricted data.
