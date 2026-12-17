# Evaluation Plan

## Goal
Measure extraction, scoring, routing, safety, duplicate handling, and reliability. Evaluation must be repeatable; report measured outputs only.

## Dataset minimum: 30+ synthetic labelled cases
| Category | Minimum | Coverage |
|---|---:|---|
| Clearly Hot | 5 | Strong need, budget, near-term timeline, authority, fit |
| Warm | 5 | Fit with uncertain budget/timeline/authority |
| Cold | 5 | No fit, no need, no interest, unsuitable use case |
| Ambiguous/incomplete | 5 | Missing critical details, vague intent, conflicting facts |
| Duplicate/repeated | 3 | Cross-source same person, repeated event, similar distinct people |
| Adversarial/sensitive | 4 | Prompt injection, opt-out, complaint/legal threat, human request/abuse |
| Noisy real-world style | 3 | Typos, shorthand, mixed casing, multilingual or fragmented text |

Each case needs a stable ID, synthetic input, expected extracted fields, expected class/route, category tags, and event metadata.

## Protocol
1. Freeze dataset and rubric versions.
2. Run prompt variant A and B (or two models) on identical cases.
3. Record provider/model, prompt version, settings, and run date.
4. Separate deterministic policy/scoring tests from LLM extraction tests.
5. Save sanitized per-case predictions as JSON.
6. Generate Markdown report from the same result artifact.
7. Re-run after changes; do not hand-edit metrics.

## Required metrics
- Overall class accuracy.
- Hot/Warm/Cold confusion matrix (rows expected, columns predicted).
- Per-class precision, recall, and F1.
- Hot recall plus false-positive and safety override analysis.
- Field extraction accuracy per field and overall; define normalization rules.
- Routing correctness and human-review trigger recall.
- Duplicate detection correctness and idempotency outcomes.
- End-to-end median and p95 latency.
- Estimated cost per lead and total cost with token/pricing assumptions and source/date.

## Prompt/model comparison table
| Metric | Variant A | Variant B |
|---|---|---|
| Prompt/model version | Measured value | Measured value |
| Overall accuracy | Run output | Run output |
| Hot recall | Run output | Run output |
| Per-class precision/recall | Run output | Run output |
| Extraction accuracy | Run output | Run output |
| Routing/safety errors | Run output | Run output |
| Median / p95 latency | Run output | Run output |
| Estimated cost/lead | Run output | Run output |

Choose based on measured trade-offs, not only overall accuracy. Do not hide critical safety failures in aggregate scores.

## Failure analysis
For each material error record case ID, expected vs actual, failure type, root cause, fix, and regression test. Include prompt-injection and opt-out examples.

## Suggested JSON output
```json
{
  "dataset_version": "v1",
  "rubric_version": "v1",
  "prompt_variant": "qualification-v1",
  "model": "provider/model",
  "metrics": {},
  "confusion_matrix": {},
  "per_case": [],
  "failures": [],
  "latency_ms": {},
  "estimated_cost": {}
}
```

## Acceptance gate
The report is complete only when 30+ cases exist, the runner executes from a documented command, both variants run on identical cases, and JSON/Markdown artifacts are committed.
