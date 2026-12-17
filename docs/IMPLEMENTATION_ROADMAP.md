# Implementation Roadmap

Build in this order and keep commits focused.

## 0. Foundation
- [ ] Python package, pyproject, settings, logging, lint/test setup.
- [ ] Canonical Pydantic models and exported JSON Schema.
- [ ] CI running lint and tests.
Gate: clean install and passing minimal suite.

## 1. Ingestion and identity
- [ ] Instagram-style and website-style request models.
- [ ] Normalizers into canonical lead.
- [ ] Event idempotency and duplicate identity resolution.
- [ ] SQLite repository and repository interface.
Gate: cross-source same-person match is safe; repeated event has no duplicate effect.

## 2. Qualification
- [ ] LLM adapter and two prompt variants.
- [ ] Structured extraction with evidence and confidence.
- [ ] Schema validation, timeout, repair retry, safe fallback.
- [ ] Clarification policy, maximum two questions.
Gate: malformed output and timeout tests pass.

## 3. Scoring and workflow
- [ ] Deterministic rubric.
- [ ] Explicit state machine and transition tests.
- [ ] Small LangGraph/orchestrator with observable nodes.
- [ ] Routing and human-review overrides.
Gate: prompt injection cannot alter score; illegal transitions rejected.

## 4. Reliability and guardrails
- [ ] Opt-out/suppression registry.
- [ ] Transactional outbox, mock delivery, retries, dead-letter handling.
- [ ] Pre-send opt-out check, rate limits, action idempotency.
- [ ] Audit history and PII redaction.
Gate: no duplicate send on retry and no send after opt-out.

## 5. Evaluation — prioritize early
- [ ] 30+ labelled synthetic cases across required categories.
- [ ] Repeatable runner and machine-readable output.
- [ ] Confusion matrix, per-class metrics, Hot recall, extraction/routing/dedup metrics.
- [ ] Two prompt/model variants on identical data.
- [ ] Error analysis and regression cases.
Gate: report generated from committed run output.

## 6. API, docs, demo
- [ ] End-to-end FastAPI tests.
- [ ] README setup and architecture.
- [ ] Rubric, 1–2 page PRD.
- [ ] 3–5 minute demo showing Hot, Warm, Cold, adversarial case.
- [ ] Half-page reflection with measured cost/latency and limitations.
- [ ] Update checklist with evidence.

## Submission freeze
- [ ] Fresh clone setup works.
- [ ] Tests and evaluation run from documented commands.
- [ ] No secrets or real PII.
- [ ] Demo link works and shows actual behavior.
- [ ] Candidate can explain every decision and AI-assisted contribution.
