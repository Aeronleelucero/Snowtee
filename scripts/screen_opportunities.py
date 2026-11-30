"""Evidence gates and proposed channel fit. Human attestations are never inferred."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from observation_common import timestamp, valid_url, validate_row

GATES = ("demand", "trend", "conversion", "competition")
FIT_CRITERIA = ("demonstrability", "audience_fit", "purchase_convenience", "execution_feasibility")
FIT_CHANNELS = ("short_video", "livestream", "search")
METRICS = {
    "demand": ("measured_orders", "orders"),
    "trend": ("measured_orders", "percent"),
    "conversion": ("attributed_orders_per_visitor", "percent"),
    "competition": ("comparable_sellers", "sellers"),
}


def finite(value, *, minimum=None, maximum=None, integer=False):
    if isinstance(value, bool) or value is None or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError("numeric value required")
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("numeric value required") from None
    if not number.is_finite() or not math.isfinite(float(number)):
        raise ValueError("finite value required")
    if minimum is not None and number < minimum:
        raise ValueError("value below minimum")
    if maximum is not None and number > maximum:
        raise ValueError("value above maximum")
    if integer and number != number.to_integral_value():
        raise ValueError("integer count required")
    return number


def nonempty_string(value):
    return isinstance(value, str) and bool(value.strip())


def past_stamp(value):
    if not isinstance(value, str):
        raise ValueError("timestamp string required")
    stamp = timestamp(value)
    if stamp > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError("evidence timestamp is in future")
    return stamp


def provenance(evidence, source_ids):
    if not isinstance(evidence, dict) or evidence.get("verified") is not True:
        raise ValueError("no human-verified evidence dossier")
    for field in ("reviewed_by", "method", "scope", "source"):
        if not nonempty_string(evidence.get(field)):
            raise ValueError(f"evidence {field} required")
    if not valid_url(evidence["source"]):
        raise ValueError("evidence requires an authorized HTTPS source")
    observed = past_stamp(evidence.get("observed_at"))
    if past_stamp(evidence.get("verified_at")) < observed:
        raise ValueError("verification precedes evidence observation")
    ids = evidence.get("source_listing_ids")
    if not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids) or not set(ids) <= source_ids:
        raise ValueError("evidence must reference observations in this opportunity")


def seven_day_change(points):
    """Two measured equal-window order counts exactly seven days apart.

    No interpolation, annualization, badge parsing or zero-baseline substitution.
    comparison_key must encode listing/variant, source, geography and metric scope.
    """
    if not isinstance(points, list) or len(points) != 2 or not all(isinstance(p, dict) for p in points):
        raise ValueError("exactly two comparable seven-day endpoints required")
    ordered = sorted(points, key=lambda p: past_stamp(p.get("observed_at")))
    first, last = ordered
    if past_stamp(last.get("observed_at")) - past_stamp(first.get("observed_at")) != timedelta(days=7):
        raise ValueError("trend endpoints must be exactly seven elapsed days apart")
    for field in ("comparison_key", "window", "metric", "source", "count_basis"):
        if not nonempty_string(first.get(field)) or first[field] != last.get(field):
            raise ValueError(f"trend endpoints have missing/incompatible {field}")
    if first["metric"] != "measured_orders" or not valid_url(first["source"]):
        raise ValueError("trend needs authorized measured order counts from one source")
    if first["count_basis"] != "window_total":
        raise ValueError("trend counts must be window totals; cumulative/lifetime badges are not comparable demand windows")
    hours = finite(first.get("window_hours"), minimum=1, maximum=168)
    if hours != finite(last.get("window_hours"), minimum=1, maximum=168):
        raise ValueError("trend windows must have identical duration")
    baseline = finite(first.get("value"), minimum=0, integer=True)
    current = finite(last.get("value"), minimum=0, integer=True)
    if baseline == 0:
        raise ValueError("zero baseline: percent change undefined")
    return float((current - baseline) / baseline * 100)


def gate_result(gate, evidence, policy, rows):
    unknown = lambda reason: {"state": "UNKNOWN", "reason": reason, "value": None}
    try:
        provenance(evidence, {r["listing_id"] for r in rows})
        linked = set(evidence["source_listing_ids"])
        if any(r["evidence_status"] != "observed" for r in rows if r["listing_id"] in linked):
            raise ValueError("linked observations are not marked observed")
        if not isinstance(policy, dict) or not nonempty_string(policy.get("rationale")):
            raise ValueError("explicit proposed threshold and rationale required; company approval not assumed")
        metric, unit = METRICS[gate]
        if evidence.get("metric") != metric or evidence.get("unit") != unit or policy.get("unit") != unit:
            raise ValueError(f"gate requires metric {metric} with threshold unit {unit}")
        minimum = None if gate == "trend" else 0
        threshold = finite(policy.get("threshold"), minimum=minimum,
                           maximum=100 if gate == "conversion" else None)
        if gate == "trend":
            if threshold < 0:
                raise ValueError("rising trend threshold cannot be negative")
            value = finite(seven_day_change(evidence.get("points")))
            if any(past_stamp(point["observed_at"]) > past_stamp(evidence["verified_at"]) for point in evidence["points"]):
                raise ValueError("trend endpoint occurs after verification")
        elif gate == "conversion":
            if evidence.get("authorized") is not True or not nonempty_string(evidence.get("attribution_window")):
                raise ValueError("conversion needs authorization and a defined attribution window")
            visitors = finite(evidence.get("visitors"), minimum=1, integer=True)
            orders = finite(evidence.get("converted_visitors"), minimum=0, maximum=visitors, integer=True)
            value = orders / visitors * 100
        else:
            value = finite(evidence.get("value"), minimum=0, integer=True)
            if gate == "demand" and (evidence.get("authorized") is not True or not nonempty_string(evidence.get("window"))):
                raise ValueError("demand needs authorized measured orders and a measurement window; badges alone are insufficient")
        if gate in {"demand", "conversion"} and threshold <= 0:
            raise ValueError("positive threshold required for proven demand/high conversion")
        passed = value <= threshold if gate == "competition" else (value > threshold if gate == "trend" else value >= threshold)
        operator = "<=" if gate == "competition" else (">" if gate == "trend" else ">=")
        return {"state": "PASS" if passed else "FAIL", "value": float(value),
                "reason": f"{metric}: {value} {unit}; proposed rule {operator} {threshold} {unit}. {policy['rationale']}",
                "source": evidence["source"], "observed_at": evidence["observed_at"],
                "reviewed_by": evidence["reviewed_by"], "verified_at": evidence["verified_at"]}
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        return unknown(str(exc))


def channel_fit(assessment):
    result = {}
    for channel in FIT_CHANNELS:
        data = assessment.get(channel, {}) if isinstance(assessment, dict) else {}
        try:
            if not isinstance(data, dict) or not nonempty_string(data.get("reviewed_by")):
                raise ValueError("human assessment and per-criterion rationale required")
            scores, reasons = data.get("scores", {}), data.get("rationale", {})
            if not isinstance(scores, dict) or not isinstance(reasons, dict):
                raise ValueError("scores and rationale must be objects")
            values = []
            for criterion in FIT_CRITERIA:
                values.append(finite(scores.get(criterion), minimum=1, maximum=5))
                if not nonempty_string(reasons.get(criterion)):
                    raise ValueError(f"rationale missing for {criterion}")
            score = float(sum(values) / len(FIT_CRITERIA))
            result[channel] = {"state": "PASS" if score >= 3.5 else "FAIL", "score": score,
                               "reason": "Proposed equal-weight average; threshold 3.5/5. Human assessment, not measured conversion.",
                               "assessment": data}
        except (ValueError, TypeError) as exc:
            result[channel] = {"state": "UNKNOWN", "score": None, "reason": str(exc)}
    return result


def screen(rows, dossier=None):
    dossier = dossier if isinstance(dossier, dict) else {}
    evidence = dossier.get("evidence", {})
    policies = dossier.get("policy", {})
    evidence = evidence if isinstance(evidence, dict) else {}
    policies = policies if isinstance(policies, dict) else {}
    gates = {gate: gate_result(gate, evidence.get(gate), policies.get(gate), rows) for gate in GATES}
    if not rows or any(validate_row(row)[0] for row in rows):
        gates = {gate: {"state": "UNKNOWN", "reason": "no valid observations" if not rows else "invalid observation input", "value": None} for gate in GATES}
    states = [value["state"] for value in gates.values()]
    decision = ("requires_further_research" if "UNKNOWN" in states else
                "does_not_meet_proposed_screen" if "FAIL" in states else "candidate_for_human_review")
    return {"gates": gates, "channel_fit": channel_fit(dossier.get("channel_fit", {})),
            "decision": decision, "red_lines": "pending human review",
            "policy_status": "Proposed screening thresholds and equal weights; company approval not assumed."}
