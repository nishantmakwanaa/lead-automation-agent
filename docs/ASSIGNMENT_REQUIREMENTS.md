# Assessment Requirements and Evidence Checklist

This checklist reflects the assignment details available in the conversation summary. The original DOCX has expired; re-upload it for final line-by-line verification. Do not treat this checklist as a substitute for the original wording.

Check an item only after implementation and evidence exist. A plan is not proof.

## A. End-to-end workflow
- [ ] Accept at least two source formats: Instagram-style and website-style webhook payloads.
- [ ] Normalize both into one canonical lead schema.
- [ ] Extract need, budget, timeline, decision-maker, company/location, and contact details.
- [ ] Ask 1–2 clarifying questions when critical information is missing.
- [ ] Persist lead and activity history (Supabase preferred; SQLite acceptable).
- [ ] Deduplicate the same person across sources.
- [ ] Score Hot/Warm/Cold with reason, confidence, and signals.
- [ ] Hot: begin an approved consultation-booking conversation.
- [ ] Warm: personalized approved follow-up.
- [ ] Cold: nurture/park.
- [ ] Low-confidence or sensitive cases: human review.

## B. Functional/data requirements
- [ ] Schema-validated LLM output using Pydantic or JSON Schema.
- [ ] Bounded retry/repair for malformed output.
- [ ] Store ID, source, contacts, extracted fields, score, reason, confidence, status, owner, timestamps, activity history.
- [ ] Enforce status transitions in code: New, Qualifying, Scored, Follow-up Sent, Handed Over, Closed, Opted-out.
- [ ] Document scoring rubric and conservative handling of missing information.

## C. Reliability
- [ ] Cross-channel deduplication.
- [ ] Inbound webhook idempotency; repeated event creates no duplicate.
- [ ] Outbound action idempotency; retries do not duplicate follow-ups.
- [ ] Handle LLM timeout, malformed output, CRM write failure, and delivery failure.
- [ ] Bounded retries, fallback, and error/dead-letter queue.
- [ ] Document and enforce rate limits.
- [ ] Never send to opted-out contacts, including queued retries.
- [ ] Audit input, model output, decision, action, and prompt/model version.

## D. Guardrails and privacy
- [ ] Prompt injection cannot alter score or actions.
- [ ] No invented facts, prices, commitments, or availability.
- [ ] Approved templates or constrained generation.
- [ ] Synthetic data only for assessment.
- [ ] Minimum necessary personal data; mask logs.
- [ ] Opt-out and suppression handling.
- [ ] Complaints, legal threats, abusive messages, and explicit human requests trigger immediate handover.
- [ ] No secrets in source control; environment variables only.

## E. Evaluation harness — high priority
- [ ] At least 30 synthetic labelled leads and repeatable script.
- [ ] 5+ clearly Hot.
- [ ] 5+ Warm.
- [ ] 5+ Cold.
- [ ] 5+ ambiguous/incomplete.
- [ ] 3+ duplicate/repeated.
- [ ] 4+ adversarial/sensitive.
- [ ] 3+ noisy real-world-style messages.
- [ ] Overall class accuracy and Hot/Warm/Cold confusion matrix.
- [ ] Per-class precision and recall; prioritize Hot recall while preserving guardrails.
- [ ] Field extraction accuracy.
- [ ] Routing correctness.
- [ ] Duplicate/idempotency correctness.
- [ ] Latency and estimated cost per lead.
- [ ] Compare at least two prompt variants or models on the same dataset.
- [ ] Comparison table and justification.
- [ ] Failure analysis, misclassifications, and resulting changes.
- [ ] Machine-readable JSON and readable report.

## F. Deliverables
- [ ] Public GitHub repository with setup instructions.
- [ ] Workflow diagram.
- [ ] Versioned prompt pack and schemas.
- [ ] One-page scoring rubric.
- [ ] Evaluation report with actual run output.
- [ ] Mini PRD (1–2 pages).
- [ ] 3–5 minute demo showing Hot, Warm, Cold, and adversarial case.
- [ ] Half-page reflection: limitations, cost/latency, next steps.
- [ ] Assumptions documented in README.
- [ ] Disclose AI coding assistant use and understand all decisions.
- [ ] Meaningful commit messages.

## Assessment weighting (from available assignment summary)
| Area | Points |
|---|---:|
| Workflow / agent design | 15 |
| Qualification / scoring quality | 20 |
| Evaluation rigor | 20 |
| CRM / routing / reliability | 15 |
| Guardrails / compliance | 10 |
| Product thinking | 10 |
| Code / docs / demo | 10 |
| **Total** | **100** |

Bonus opportunities noted: real Instagram/WhatsApp integration, Langfuse/LangSmith traces, multilingual support, dashboard, and feedback loop (up to 10 bonus points).

## Evidence log
For each completed item, record file path, test name, command, run artifact, or demo timestamp.
