# Architecture

## Core principle
Use an explicit workflow, not an unconstrained autonomous agent. LLMs extract facts and optionally draft constrained text. Deterministic application code owns identity, policy, scoring, transitions, persistence, and side effects.

## Components
1. Ingress: FastAPI endpoints accept source-specific payloads.
2. Normalizer: map source fields to CanonicalLead; retain source and event ID.
3. Idempotency gate: unique source/event key; duplicate returns prior outcome.
4. Identity resolver: normalized email/phone exact match first; ambiguous match goes to review.
5. Precheck: opt-out, complaint/legal/abuse/human request, and sensitive-content rules.
6. Extractor: LLM returns schema-constrained candidate fields with evidence/confidence.
7. Validator: Pydantic validation, evidence checks, one repair retry, safe fallback.
8. Clarifier: ask at most 1–2 targeted questions for critical missing fields.
9. Scorer: deterministic rubric; LLM cannot override.
10. Repository: persist lead, status, audit events, and outbox transactionally.
11. Router: choose Hot/Warm/Cold, human review, or suppression.
12. Delivery: mock by default; approved templates; check suppression immediately before send.
13. Evaluator: fixed synthetic dataset, metrics, prompt/model comparison.

## Workflow diagram
```mermaid
flowchart TD
 A[Webhook] --> B[Normalize]
 B --> C{Event already processed?}
 C -->|Yes| D[Return stored outcome]
 C -->|No| E[Identity resolution]
 E --> F{Policy precheck}
 F -->|Opt-out| X[Suppress and audit]
 F -->|Human trigger| H[Human review]
 F -->|Safe| G[LLM extraction]
 G --> V{Schema and evidence valid?}
 V -->|Retry available| G
 V -->|Retries exhausted| H
 V -->|Valid| Q{Critical fields missing?}
 Q -->|Yes| K[Ask clarification]
 Q -->|No| S[Deterministic scoring]
 K --> S
 S --> P[(Persist lead and audit)]
 P --> R{Route}
 R -->|Hot| T[Consultation flow]
 R -->|Warm| W[Follow-up]
 R -->|Cold| N[Nurture or park]
 R -->|Review| H
 T --> O[Outbox]
 W --> O
 N --> O
 O --> Z[Re-check opt-out, deliver once, audit]
```

## Suggested package boundaries
```text
src/lead_automation/
  api/             # FastAPI routes
  domain/          # entities, enums, state machine, policies
  ingestion/       # source adapters and normalization
  qualification/   # extraction, validation, clarification
  scoring/         # deterministic scoring
  persistence/     # repository interfaces, SQLite, Supabase
  workflow/        # LangGraph orchestration
  routing/         # action selection and templates
  delivery/        # mock provider, outbox, retries, rate limits
  audit/           # activity events and redaction
  evaluation/      # dataset, runner, metrics, report
tests/
  unit/
  integration/
  evaluation/
```

## Failure behavior
| Failure | Required behavior |
|---|---|
| Invalid inbound payload | 4xx; do not invoke LLM |
| Duplicate webhook | Return existing outcome; no repeated side effect |
| Ambiguous identity | Human review; do not merge automatically |
| LLM timeout | Bounded retry, then fallback/review |
| Malformed output | Validate, one repair attempt, then review |
| Database write failure | Do not send; retry safely |
| Delivery failure | Durable outbox retry with same idempotency key |
| Opt-out | Suppress queued/retry actions before every delivery |
| Rate limit | 429 or deferred queue with retry-after |

## Privacy boundaries
Synthetic assessment records only. Store minimum necessary identifiers. Redact email/phone in logs. Never trace raw messages unnecessarily. Keep secrets out of source control and document retention.
