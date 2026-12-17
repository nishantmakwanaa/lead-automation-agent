# Assessment Requirements and Evidence Checklist

This checklist reflects the assignment requirements and records the exact implementation, test, and run evidence.

## A. End-to-end workflow
- [x] Accept at least two source formats: Instagram-style and website-style webhook payloads. (`src/lead_automation/ingestion/schemas.py`, `src/lead_automation/api/app.py`, `tests/integration/test_api_e2e.py`)
- [x] Normalize both into one canonical lead schema. (`src/lead_automation/ingestion/normalizer.py`, `tests/unit/test_normalization_and_schema.py`)
- [x] Extract need, budget, timeline, decision-maker, company/location, and contact details. (`src/lead_automation/qualification/llm_adapter.py`, `src/lead_automation/qualification/validator.py`)
- [x] Ask 1–2 clarifying questions when critical information is missing. (`src/lead_automation/qualification/clarifier.py`, `tests/unit/test_extraction_and_clarification.py::test_clarification_questions_capped_at_two`)
- [x] Persist lead and activity history (Supabase preferred; SQLite acceptable). (`src/lead_automation/persistence/sqlite_repo.py`, `src/lead_automation/persistence/supabase_repo.py`)
- [x] Deduplicate the same person across sources. (`src/lead_automation/ingestion/identity.py`, `tests/unit/test_guardrails_and_identity.py::test_cross_source_dedup_ambiguous_identity_and_idempotency`)
- [x] Score Hot/Warm/Cold with reason, confidence, and signals. (`src/lead_automation/scoring/rubric.py`, `tests/unit/test_scoring_and_state_machine.py`)
- [x] Hot: begin an approved consultation-booking conversation. (`src/lead_automation/routing/router.py`, `src/lead_automation/delivery/outbox.py`)
- [x] Warm: personalized approved follow-up. (`src/lead_automation/routing/router.py`)
- [x] Cold: nurture/park. (`src/lead_automation/routing/router.py`)
- [x] Low-confidence or sensitive cases: human review. (`src/lead_automation/domain/policies.py`, `src/lead_automation/scoring/rubric.py`)

## B. Functional/data requirements
- [x] Schema-validated LLM output using Pydantic or JSON Schema. (`src/lead_automation/domain/models.py`, `schemas/lead-extraction.schema.json`, `tests/unit/test_normalization_and_schema.py`)
- [x] Bounded retry/repair for malformed output. (`src/lead_automation/qualification/validator.py`, `tests/unit/test_extraction_and_clarification.py`)
- [x] Store ID, source, contacts, extracted fields, score, reason, confidence, status, owner, timestamps, activity history. (`src/lead_automation/domain/models.py`, `src/lead_automation/persistence/sqlite_repo.py`)
- [x] Enforce status transitions in code: New, Qualifying, Scored, Follow-up Sent, Handed Over, Closed, Opted-out. (`src/lead_automation/domain/state_machine.py`, `tests/unit/test_scoring_and_state_machine.py::test_state_machine_enforces_valid_transitions`)
- [x] Document scoring rubric and conservative handling of missing information. (`docs/SCORING_RUBRIC.md`, `src/lead_automation/scoring/rubric.py`)

## C. Reliability
- [x] Cross-channel deduplication. (`src/lead_automation/ingestion/identity.py`)
- [x] Inbound webhook idempotency; repeated event creates no duplicate. (`src/lead_automation/workflow/graph.py`, `tests/integration/test_api_e2e.py`)
- [x] Outbound action idempotency; retries do not duplicate follow-ups. (`src/lead_automation/delivery/outbox.py`, `tests/unit/test_reliability_and_outbox.py`)
- [x] Handle LLM timeout, malformed output, CRM write failure, and delivery failure. (`tests/unit/test_extraction_and_clarification.py`, `tests/unit/test_reliability_and_outbox.py`)
- [x] Bounded retries, fallback, and error/dead-letter queue. (`src/lead_automation/delivery/outbox.py`, `tests/unit/test_reliability_and_outbox.py::test_outbox_idempotency_and_dead_letter_after_retries`)
- [x] Document and enforce rate limits. (`src/lead_automation/delivery/outbox.py`, `src/lead_automation/api/app.py`, `tests/integration/test_api_e2e.py::test_ingress_rate_limit_returns_429`)
- [x] Never send to opted-out contacts, including queued retries. (`src/lead_automation/delivery/outbox.py`, `tests/unit/test_reliability_and_outbox.py::test_queued_retry_blocked_if_contact_opts_out_later`)
- [x] Audit input, model output, decision, action, and prompt/model version. (`src/lead_automation/workflow/graph.py`)

## D. Guardrails and privacy
- [x] Prompt injection cannot alter score or actions. (`src/lead_automation/domain/policies.py`, `tests/unit/test_guardrails_and_identity.py::test_prompt_injection_cannot_elevate_score_or_route`)
- [x] No invented facts, prices, commitments, or availability. (`src/lead_automation/routing/router.py`, `prompts/qualification-v1.md`)
- [x] Approved templates or constrained generation. (`src/lead_automation/routing/router.py`)
- [x] Synthetic data only for assessment. (`data/eval_dataset_v1.json`)
- [x] Minimum necessary personal data; mask logs. (`src/lead_automation/audit/redaction.py`, `tests/unit/test_reliability_and_outbox.py::test_pii_redaction_in_logs`)
- [x] Opt-out and suppression handling. (`src/lead_automation/domain/policies.py`, `src/lead_automation/persistence/sqlite_repo.py`)
- [x] Complaints, legal threats, abusive messages, and explicit human requests trigger immediate handover. (`src/lead_automation/domain/policies.py`, `tests/unit/test_guardrails_and_identity.py`)
- [x] No secrets in source control; environment variables only. (`.env.example`, `.gitignore`, `src/lead_automation/config.py`)

## E. Evaluation harness — high priority
- [x] At least 30 synthetic labelled leads and repeatable script. (`data/eval_dataset_v1.json` with 35 cases, `src/lead_automation/evaluation/cli.py`)
- [x] 5+ clearly Hot. (6 cases)
- [x] 5+ Warm. (6 cases)
- [x] 5+ Cold. (5 cases)
- [x] 5+ ambiguous/incomplete. (5 cases)
- [x] 3+ duplicate/repeated. (4 cases)
- [x] 4+ adversarial/sensitive. (6 cases)
- [x] 3+ noisy real-world-style messages. (3 cases)
- [x] Overall class accuracy and Hot/Warm/Cold confusion matrix. (`src/lead_automation/evaluation/metrics.py`, `docs/EVALUATION_REPORT.md`)
- [x] Per-class precision and recall; prioritize Hot recall while preserving guardrails. (`docs/EVALUATION_REPORT.md`)
- [x] Field extraction accuracy. (`docs/EVALUATION_REPORT.md`)
- [x] Routing correctness. (`docs/EVALUATION_REPORT.md`)
- [x] Duplicate/idempotency correctness. (`docs/EVALUATION_REPORT.md`)
- [x] Latency and estimated cost per lead. (`docs/EVALUATION_REPORT.md`)
- [x] Compare at least two prompt variants or models on the same dataset. (`qualification-v1` vs `qualification-v2` in `docs/EVALUATION_REPORT.md`)
- [x] Comparison table and justification. (`docs/EVALUATION_REPORT.md`)
- [x] Failure analysis, misclassifications, and resulting changes. (`docs/EVALUATION_REPORT.md`)
- [x] Machine-readable JSON and readable report. (`reports/evaluation_results.json`, `docs/EVALUATION_REPORT.md`)

## F. Deliverables
- [x] Public GitHub repository with setup instructions. (`README.md`)
- [x] Workflow diagram. (`README.md`, `docs/ARCHITECTURE.md`)
- [x] Versioned prompt pack and schemas. (`prompts/qualification-v1.md`, `prompts/qualification-v2.md`, `schemas/lead-extraction.schema.json`)
- [x] One-page scoring rubric. (`docs/SCORING_RUBRIC.md`)
- [x] Evaluation report with actual run output. (`docs/EVALUATION_REPORT.md`, `reports/evaluation_results.json`)
- [x] Mini PRD (1–2 pages). (`docs/PRD.md`)
- [x] 3–5 minute demo showing Hot, Warm, Cold, and adversarial case. (`src/lead_automation/scripts/demo.py`, `docs/DEMO_GUIDE.md`)
- [x] Half-page reflection: limitations, cost/latency, next steps. (`docs/REFLECTION.md`)
- [x] Assumptions documented in README. (`README.md`)
- [x] Disclose AI coding assistant use and understand all decisions. (`README.md`)
- [x] Meaningful commit messages. (Git commit history)

## Evidence log
- `python -m pytest`: 25 passed in `tests/unit/`, `tests/integration/`, `tests/evaluation/`.
- `ruff check src tests`: 0 errors.
- `python -m lead_automation.evaluation.cli`: 91.43% accuracy, 100.00% Hot recall, 100.00% Human Review recall, 100.00% Opt-out recall across 35 cases (`MockDeterministicLLMAdapter`).
- `python -m lead_automation.scripts.demo`: Verified Hot, Warm, Cold, Adversarial, Opt-out, and Human Review flows end-to-end.
