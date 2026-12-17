"""Evaluation metrics computation using scikit-learn and deterministic checks."""

import statistics
from typing import Any

from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

CLASSES = ["Hot", "Warm", "Cold", "Human Review", "Opted-out"]
HWC_CLASSES = ["Hot", "Warm", "Cold"]

# Pricing assumption: OpenAI gpt-4o-mini ($0.15 / 1M input tokens, $0.60 / 1M output tokens)
INPUT_COST_PER_1M_USD = 0.15
OUTPUT_COST_PER_1M_USD = 0.60


def percentile(values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile for a non-empty list."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    k = (len(ordered) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return ordered[f]
    return ordered[f] + (ordered[c] - ordered[f]) * (k - f)


def compute_metrics(per_case: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute all required evaluation metrics from per-case results."""
    total = len(per_case)
    if total == 0:
        return {}

    y_true = [c["expected_classification"] for c in per_case]
    y_pred = [c["actual_classification"] for c in per_case]

    overall_accuracy = sum(1 for t, p in zip(y_true, y_pred) if t == p) / total

    cm_all = confusion_matrix(y_true, y_pred, labels=CLASSES).tolist()
    cm_hwc = confusion_matrix(y_true, y_pred, labels=HWC_CLASSES).tolist()

    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=CLASSES, zero_division=0
    )
    per_class: dict[str, dict[str, Any]] = {}
    for idx, cls in enumerate(CLASSES):
        per_class[cls] = {
            "precision": round(float(precision[idx]), 4),
            "recall": round(float(recall[idx]), 4),
            "f1": round(float(f1[idx]), 4),
            "support": int(support[idx]),
        }

    hot_recall = per_class["Hot"]["recall"]

    routing_correct = sum(
        1 for c in per_case if c["expected_routing"] == c["actual_routing"]
    ) / total

    # Extraction accuracy (only evaluated on non-bypassed cases where extraction ran)
    field_hits: dict[str, list[bool]] = {
        "need": [],
        "budget": [],
        "timeline": [],
        "decision_maker": [],
        "company": [],
        "email": [],
    }
    for c in per_case:
        if c.get("extraction_skipped"):
            continue
        exp = c.get("expected_extracted") or {}
        act = c.get("actual_extracted") or {}
        for field in ("need", "budget", "timeline"):
            if field in exp:
                field_hits[field].append(bool(exp[field]) == bool(act.get(field)))
        if "decision_maker" in exp:
            field_hits["decision_maker"].append(exp["decision_maker"] == act.get("decision_maker"))
        if "company" in exp:
            exp_co = (exp["company"] or "").strip().lower() or None
            act_co = (act.get("company") or "").strip().lower() or None
            field_hits["company"].append(exp_co == act_co)
        if "email" in exp:
            exp_em = (exp["email"] or "").strip().lower() or None
            act_em = (act.get("email") or "").strip().lower() or None
            field_hits["email"].append(exp_em == act_em)

    per_field_accuracy: dict[str, float] = {}
    all_field_checks: list[bool] = []
    for field, checks in field_hits.items():
        if checks:
            per_field_accuracy[field] = round(sum(checks) / len(checks), 4)
            all_field_checks.extend(checks)
    overall_extraction_accuracy = (
        round(sum(all_field_checks) / len(all_field_checks), 4) if all_field_checks else 0.0
    )

    # Duplicate & idempotency checks
    dup_cases = [c for c in per_case if "expected_matched_existing" in c]
    dup_correct = (
        sum(1 for c in dup_cases if c["expected_matched_existing"] == c["actual_matched_existing"])
        / len(dup_cases)
        if dup_cases
        else 1.0
    )
    ambig_cases = [c for c in per_case if "expected_ambiguous_identity" in c]
    ambig_correct = (
        sum(1 for c in ambig_cases if c["expected_ambiguous_identity"] == c["actual_ambiguous_identity"])
        / len(ambig_cases)
        if ambig_cases
        else 1.0
    )
    idem_cases = [c for c in per_case if "expected_idempotent_replay" in c]
    idem_correct = (
        sum(1 for c in idem_cases if c["expected_idempotent_replay"] == c["actual_idempotent_replay"])
        / len(idem_cases)
        if idem_cases
        else 1.0
    )

    # Human-review trigger accuracy
    hr_true = [1 if c["expected_classification"] == "Human Review" else 0 for c in per_case]
    hr_pred = [1 if c["actual_classification"] == "Human Review" else 0 for c in per_case]
    hr_accuracy = sum(1 for t, p in zip(hr_true, hr_pred) if t == p) / total

    # Latency & Cost
    latencies = [float(c["latency_ms"]) for c in per_case]
    median_latency_ms = round(statistics.median(latencies), 3)
    p95_latency_ms = round(percentile(latencies, 95.0), 3)

    total_prompt_tokens = sum(int(c.get("prompt_tokens", 0)) for c in per_case)
    total_completion_tokens = sum(int(c.get("completion_tokens", 0)) for c in per_case)
    total_cost_usd = (
        (total_prompt_tokens / 1_000_000.0) * INPUT_COST_PER_1M_USD
        + (total_completion_tokens / 1_000_000.0) * OUTPUT_COST_PER_1M_USD
    )
    cost_per_lead_usd = total_cost_usd / total

    return {
        "total_cases": total,
        "overall_accuracy": round(overall_accuracy, 4),
        "hot_recall": round(hot_recall, 4),
        "routing_correctness": round(routing_correct, 4),
        "extraction_accuracy": overall_extraction_accuracy,
        "per_field_extraction_accuracy": per_field_accuracy,
        "duplicate_detection_correctness": round(dup_correct, 4),
        "ambiguous_identity_correctness": round(ambig_correct, 4),
        "idempotency_correctness": round(idem_correct, 4),
        "human_review_trigger_accuracy": round(hr_accuracy, 4),
        "human_review_recall": per_class["Human Review"]["recall"],
        "opt_out_recall": per_class["Opted-out"]["recall"],
        "per_class": per_class,
        "confusion_matrix_labels": CLASSES,
        "confusion_matrix": cm_all,
        "hwc_confusion_matrix_labels": HWC_CLASSES,
        "hwc_confusion_matrix": cm_hwc,
        "latency_ms": {
            "median": median_latency_ms,
            "p95": p95_latency_ms,
        },
        "estimated_cost": {
            "total_prompt_tokens": total_prompt_tokens,
            "total_completion_tokens": total_completion_tokens,
            "total_cost_usd": round(total_cost_usd, 6),
            "cost_per_lead_usd": round(cost_per_lead_usd, 6),
            "pricing_assumption": "gpt-4o-mini ($0.15/1M input, $0.60/1M output)",
        },
    }
