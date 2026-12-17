# Skill: Evaluation

- Maintain 30+ labelled synthetic cases with stable IDs and category tags.
- Cover every category minimum in docs/EVALUATION_PLAN.md.
- Freeze dataset and rubric versions per run.
- Run prompt/model variants on identical cases.
- Report confusion matrix, per-class precision/recall/F1, Hot recall, extraction, routing, duplicate/idempotency, latency, and estimated cost.
- Report human-review and opt-out failures separately.
- Generate JSON and Markdown reports from the same result data.
- Analyze misclassifications and add regression tests.
- Never invent results or tune on a hidden test set. State limitations and assumptions.
