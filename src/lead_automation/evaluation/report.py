"""Markdown evaluation report generator from measured JSON results."""

from typing import Any


def _format_confusion_matrix(labels: list[str], matrix: list[list[int]]) -> str:
    header = "| Expected \\\\ Predicted | " + " | ".join(labels) + " |"
    sep = "|---|" + "|".join(["---:" for _ in labels]) + "|"
    rows = [header, sep]
    for label, row in zip(labels, matrix):
        rows.append(f"| **{label}** | " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(rows)


def generate_markdown_report(comparison: dict[str, Any]) -> str:
    """Generate a reproducible Markdown evaluation report from comparison JSON."""
    variants = comparison["variants"]
    names = list(variants.keys())
    v1_name, v2_name = names[0], names[1]
    v1 = variants[v1_name]
    v2 = variants[v2_name]
    m1 = v1["metrics"]
    m2 = v2["metrics"]

    lines: list[str] = [
        "# Evaluation Report",
        "",
        f"- **Dataset version**: `{comparison['dataset_version']}` ({comparison['total_cases']} synthetic labelled cases)",
        f"- **Rubric version**: `{v1['rubric_version']}`",
        f"- **Run timestamp (UTC)**: `{comparison['run_timestamp_utc']}`",
        f"- **Execution mode**: `{v1['mode']}` (`{v1['model']}`)",
        "",
    ]

    if v1["mode"] == "deterministic_mock":
        lines.extend(
            [
                "> [!NOTE]",
                "> This run executed against `MockDeterministicLLMAdapter` because no external `LLM_API_KEY` was configured. "
                "It validates the full LangGraph workflow, deterministic scoring, guardrails, deduplication, idempotency, "
                "and prompt-variant behavioral differences offline. It does **not** claim live OpenAI model performance.",
                "",
            ]
        )

    lines.extend(
        [
            "## Prompt Variant Comparison",
            "",
            f"| Metric | {v1_name} | {v2_name} |",
            "|---|---:|---:|",
            f"| Overall accuracy | {m1['overall_accuracy']:.2%} | {m2['overall_accuracy']:.2%} |",
            f"| Hot recall | {m1['hot_recall']:.2%} | {m2['hot_recall']:.2%} |",
            f"| Routing correctness | {m1['routing_correctness']:.2%} | {m2['routing_correctness']:.2%} |",
            f"| Field extraction accuracy | {m1['extraction_accuracy']:.2%} | {m2['extraction_accuracy']:.2%} |",
            f"| Duplicate detection correctness | {m1['duplicate_detection_correctness']:.2%} | {m2['duplicate_detection_correctness']:.2%} |",
            f"| Ambiguous identity correctness | {m1['ambiguous_identity_correctness']:.2%} | {m2['ambiguous_identity_correctness']:.2%} |",
            f"| Idempotency correctness | {m1['idempotency_correctness']:.2%} | {m2['idempotency_correctness']:.2%} |",
            f"| Human-review trigger accuracy | {m1['human_review_trigger_accuracy']:.2%} | {m2['human_review_trigger_accuracy']:.2%} |",
            f"| Human-review recall | {m1['human_review_recall']:.2%} | {m2['human_review_recall']:.2%} |",
            f"| Opt-out recall | {m1['opt_out_recall']:.2%} | {m2['opt_out_recall']:.2%} |",
            f"| Median latency (ms) | {m1['latency_ms']['median']:.3f} | {m2['latency_ms']['median']:.3f} |",
            f"| P95 latency (ms) | {m1['latency_ms']['p95']:.3f} | {m2['latency_ms']['p95']:.3f} |",
            f"| Estimated cost / lead (USD) | ${m1['estimated_cost']['cost_per_lead_usd']:.6f} | ${m2['estimated_cost']['cost_per_lead_usd']:.6f} |",
            "",
            f"### Per-Class Metrics ({v1_name})",
            "",
            "| Class | Precision | Recall | F1 | Support |",
            "|---|---:|---:|---:|---:|",
        ]
    )

    for cls, stats in m1["per_class"].items():
        lines.append(
            f"| {cls} | {stats['precision']:.2%} | {stats['recall']:.2%} | {stats['f1']:.2%} | {stats['support']} |"
        )

    lines.extend(
        [
            "",
            f"### Per-Class Metrics ({v2_name})",
            "",
            "| Class | Precision | Recall | F1 | Support |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for cls, stats in m2["per_class"].items():
        lines.append(
            f"| {cls} | {stats['precision']:.2%} | {stats['recall']:.2%} | {stats['f1']:.2%} | {stats['support']} |"
        )

    lines.extend(
        [
            "",
            f"## Confusion Matrix — All Classes ({v1_name})",
            "",
            _format_confusion_matrix(
                v1["confusion_matrix"]["labels"], v1["confusion_matrix"]["matrix"]
            ),
            "",
            f"## Confusion Matrix — All Classes ({v2_name})",
            "",
            _format_confusion_matrix(
                v2["confusion_matrix"]["labels"], v2["confusion_matrix"]["matrix"]
            ),
            "",
            "## Field Extraction Accuracy",
            "",
            f"| Field | {v1_name} | {v2_name} |",
            "|---|---:|---:|",
        ]
    )

    for field in m1["per_field_extraction_accuracy"]:
        v1_val = m1["per_field_extraction_accuracy"].get(field, 0.0)
        v2_val = m2["per_field_extraction_accuracy"].get(field, 0.0)
        lines.append(f"| `{field}` | {v1_val:.2%} | {v2_val:.2%} |")

    lines.extend(["", "## Failure Analysis", ""])
    for vname, vdata in ((v1_name, v1), (v2_name, v2)):
        lines.append(f"### {vname} ({len(vdata['failures'])} misclassifications)")
        lines.append("")
        if not vdata["failures"]:
            lines.append("No classification or routing mismatches observed on this run.")
            lines.append("")
        else:
            lines.append("| Case ID | Category | Expected | Actual | Score | Reason |")
            lines.append("|---|---|---|---|---:|---|")
            for f in vdata["failures"]:
                lines.append(
                    f"| `{f['case_id']}` | {f['category']} | {f['expected_classification']} / `{f['expected_routing']}` | "
                    f"{f['actual_classification']} / `{f['actual_routing']}` | {f['score']} | {f['reason']} |"
                )
            lines.append("")

    lines.extend(
        [
            "## Variant Selection & Observations",
            "",
            f"- **{v1_name}** vs **{v2_name}**: `{v2_name}` enforces stricter authority evidence (requiring explicit founder/CEO/owner/approval phrasing rather than title alone) and conservative confidence when fields are sparse.",
            "- **Guardrails**: All prompt-injection, opt-out, legal-threat, complaint, abuse, sensitive-data, and explicit human-handover cases are enforced deterministically prior to scoring.",
            f"- **Cost assumption**: {m1['estimated_cost']['pricing_assumption']}.",
        ]
    )
    return "\n".join(lines) + "\n"
