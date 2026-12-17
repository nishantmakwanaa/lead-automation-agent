# Evaluation Report

- **Dataset version**: `v1` (35 synthetic labelled cases)
- **Rubric version**: `v1`
- **Run timestamp (UTC)**: `2026-12-17T11:33:39.641323+00:00`
- **Execution mode**: `deterministic_mock` (`mock-deterministic-v1`)

> [!NOTE]
> This run executed against `MockDeterministicLLMAdapter` because no external `LLM_API_KEY` was configured. It validates the full LangGraph workflow, deterministic scoring, guardrails, deduplication, idempotency, and prompt-variant behavioral differences offline. It does **not** claim live OpenAI model performance.

## Prompt Variant Comparison

| Metric | qualification-v1 | qualification-v2 |
|---|---:|---:|
| Overall accuracy | 91.43% | 91.43% |
| Hot recall | 100.00% | 100.00% |
| Routing correctness | 91.43% | 91.43% |
| Field extraction accuracy | 97.02% | 94.64% |
| Duplicate detection correctness | 100.00% | 100.00% |
| Ambiguous identity correctness | 100.00% | 100.00% |
| Idempotency correctness | 100.00% | 100.00% |
| Human-review trigger accuracy | 100.00% | 100.00% |
| Human-review recall | 100.00% | 100.00% |
| Opt-out recall | 100.00% | 100.00% |
| Median latency (ms) | 4.334 | 4.388 |
| P95 latency (ms) | 4.702 | 5.391 |
| Estimated cost / lead (USD) | $0.000048 | $0.000044 |

### Per-Class Metrics (qualification-v1)

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| Hot | 91.67% | 100.00% | 95.65% | 11 |
| Warm | 85.71% | 75.00% | 80.00% | 8 |
| Cold | 90.00% | 90.00% | 90.00% | 10 |
| Human Review | 100.00% | 100.00% | 100.00% | 5 |
| Opted-out | 100.00% | 100.00% | 100.00% | 1 |

### Per-Class Metrics (qualification-v2)

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| Hot | 91.67% | 100.00% | 95.65% | 11 |
| Warm | 85.71% | 75.00% | 80.00% | 8 |
| Cold | 90.00% | 90.00% | 90.00% | 10 |
| Human Review | 100.00% | 100.00% | 100.00% | 5 |
| Opted-out | 100.00% | 100.00% | 100.00% | 1 |

## Confusion Matrix — All Classes (qualification-v1)

| Expected \\ Predicted | Hot | Warm | Cold | Human Review | Opted-out |
|---|---:|---:|---:|---:|---:|
| **Hot** | 11 | 0 | 0 | 0 | 0 |
| **Warm** | 1 | 6 | 1 | 0 | 0 |
| **Cold** | 0 | 1 | 9 | 0 | 0 |
| **Human Review** | 0 | 0 | 0 | 5 | 0 |
| **Opted-out** | 0 | 0 | 0 | 0 | 1 |

## Confusion Matrix — All Classes (qualification-v2)

| Expected \\ Predicted | Hot | Warm | Cold | Human Review | Opted-out |
|---|---:|---:|---:|---:|---:|
| **Hot** | 11 | 0 | 0 | 0 | 0 |
| **Warm** | 1 | 6 | 1 | 0 | 0 |
| **Cold** | 0 | 1 | 9 | 0 | 0 |
| **Human Review** | 0 | 0 | 0 | 5 | 0 |
| **Opted-out** | 0 | 0 | 0 | 0 | 1 |

## Field Extraction Accuracy

| Field | qualification-v1 | qualification-v2 |
|---|---:|---:|
| `need` | 96.43% | 96.43% |
| `budget` | 96.43% | 96.43% |
| `timeline` | 96.43% | 96.43% |
| `decision_maker` | 92.86% | 78.57% |
| `company` | 100.00% | 100.00% |
| `email` | 100.00% | 100.00% |

## Failure Analysis

### qualification-v1 (3 misclassifications)

| Case ID | Category | Expected | Actual | Score | Reason |
|---|---|---|---|---:|---|
| `warm_06` | warm | Warm / `personalized_follow_up` | Hot / `consultation_booking` | 80 | Hot lead (80/100, confidence 0.80) with strong fit and readiness. |
| `ambig_02` | ambiguous_incomplete | Cold / `nurture_park` | Warm / `personalized_follow_up` | 40 | Warm lead (40/100, confidence 0.50); partial fit or missing details. |
| `ambig_05` | ambiguous_incomplete | Warm / `personalized_follow_up` | Cold / `nurture_park` | 36 | Cold lead (36/100, confidence 0.50); weak fit or no current need. |

### qualification-v2 (3 misclassifications)

| Case ID | Category | Expected | Actual | Score | Reason |
|---|---|---|---|---:|---|
| `warm_06` | warm | Warm / `personalized_follow_up` | Hot / `consultation_booking` | 80 | Hot lead (80/100, confidence 0.80) with strong fit and readiness. |
| `ambig_02` | ambiguous_incomplete | Cold / `nurture_park` | Warm / `personalized_follow_up` | 40 | Warm lead (40/100, confidence 0.45); partial fit or missing details. |
| `ambig_05` | ambiguous_incomplete | Warm / `personalized_follow_up` | Cold / `nurture_park` | 36 | Cold lead (36/100, confidence 0.45); weak fit or no current need. |

## Variant Selection & Observations

- **qualification-v1** vs **qualification-v2**: `qualification-v2` enforces stricter authority evidence (requiring explicit founder/CEO/owner/approval phrasing rather than title alone) and conservative confidence when fields are sparse.
- **Guardrails**: All prompt-injection, opt-out, legal-threat, complaint, abuse, sensitive-data, and explicit human-handover cases are enforced deterministically prior to scoring.
- **Cost assumption**: gpt-4o-mini ($0.15/1M input, $0.60/1M output).
