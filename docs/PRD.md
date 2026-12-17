# Mini PRD — Lead Automation Agent

## Problem
Small sales teams receive enquiries across channels. Manual entry, inconsistent qualification, slow follow-up, duplicate records, and poor auditability cause missed opportunities. Unconstrained autonomous messaging creates additional risk when facts are missing or a contact opts out.

## Users
- Sales/operations owner prioritizing the lead queue.
- Sales representative handling qualified and human-review cases.
- Developer/operator configuring integrations, policies, and evaluation.

## Outcome
A reproducible workflow that turns inbound events into normalized, deduplicated, auditable lead records and safe next-step recommendations. Reduce repetitive qualification work without delegating policy or customer commitments to an LLM.

## Scope
In scope: two simulated webhook sources, canonical schema, structured extraction, clarification, deterministic scoring, CRM persistence, status machine, Hot/Warm/Cold routing, human review, opt-out suppression, retries/idempotency, audit trail, synthetic evaluation.

Out of scope for baseline: production Instagram permissions, real WhatsApp/SMS sends, actual calendar booking, autonomous price quoting, and unapproved CRM integrations. Do not claim an integration is live unless configured and tested.

## Functional requirements
Accept and normalize both payloads; extract need, budget, timeline, authority, company/location, and contact; ask up to two clarifying questions; persist lead and activity history; deduplicate and process idempotently; score with evidence; route Hot to consultation flow, Warm to follow-up, Cold to park/nurture, and uncertain/sensitive to review; enforce state, consent, opt-out, and rate limits.

## Non-functional requirements
Reliability under provider failures, bounded retries, auditable decisions, privacy minimization/redaction, deterministic tests, schema validation, maintainable modules, reproducible evaluation.

## Success measures
Class accuracy, Hot recall, per-class precision/recall, extraction accuracy, routing correctness, duplicate/idempotency correctness, human-review trigger recall, median/p95 latency, and estimated cost per lead. Set numeric targets after baseline measurement rather than inventing them.

## Risks and mitigations
- LLM hallucination: evidence-backed extraction, null unknowns, validation.
- Prompt injection: isolate inbound content as untrusted data; deterministic policy.
- Duplicate outreach: idempotency keys, transactional outbox, pre-send suppression.
- Bad identity merge: conservative matching and human review.
- Mishandled complaint: deterministic precheck and human handover.
- Model drift: versioned prompts and regression dataset.

## Assumptions
Assessment demo uses synthetic leads, simulated webhooks, mocked outbound delivery, and no real customer communications. Supabase is preferred; SQLite supports local evaluation. Update these assumptions if implementation differs.
