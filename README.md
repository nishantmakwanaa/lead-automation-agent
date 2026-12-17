# Lead Automation Agent

Assessment project blueprint for a safety-first AI lead qualification and follow-up workflow.

**Status:** This commit establishes requirements and agent instructions, not a completed application. Mark features complete only after implementation and tests.

## Goal
Accept website-style and Instagram-style lead events, normalize and deduplicate them, extract qualification facts with a schema-validated LLM, score Hot/Warm/Cold deterministically, persist an auditable CRM record, and route safe next steps. Deterministic code owns policy, scoring, state transitions, deduplication, opt-out enforcement, and external side effects.

## Proposed stack
- Python 3.12+, FastAPI, Pydantic v2
- LangGraph for a small explicit workflow
- LLM provider adapter with structured output and bounded retries
- Supabase/Postgres preferred; SQLite for local tests
- pytest; scikit-learn or pure Python evaluation metrics
- Optional Langfuse tracing with PII minimization

## Workflow
```mermaid
flowchart TD
 A[Website webhook] --> N[Normalize]
 B[Instagram-style webhook] --> N
 N --> I[Idempotency and deduplication]
 I --> P[Policy precheck]
 P -->|Human review| H[Human queue]
 P -->|Safe| E[LLM extraction and validation]
 E --> Q[Clarification if needed]
 Q --> S[Deterministic scoring]
 S --> D[(CRM and audit)]
 D --> R{Router}
 R -->|Hot| C[Consultation conversation]
 R -->|Warm| W[Approved follow-up]
 R -->|Cold| L[Nurture or park]
 R -->|Review or opt-out| H
 C --> O[Outbox and delivery adapter]
 W --> O
 L --> O
 O --> A1[Audit delivery result]
```

## Repository guide
- docs/ASSIGNMENT_REQUIREMENTS.md — acceptance checklist
- docs/ARCHITECTURE.md — design and failure handling
- docs/SCORING_RUBRIC.md — deterministic score policy
- docs/EVALUATION_PLAN.md — 30+ labelled cases and metrics
- docs/PRD.md — mini product requirements
- docs/IMPLEMENTATION_ROADMAP.md — build sequence
- prompts/ — versioned prompts
- schemas/ — machine-readable contracts
- skills/ — focused coding-agent instructions
- AGENTS.md and MASTER_PROMPT.md — agent operating contract

## Planned local setup
Once the application scaffold is implemented:
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
pytest
```
Never commit credentials. Use environment variables or a secret manager.

## Non-negotiable principles
1. Synthetic data only in the assessment demo.
2. Never message an opted-out contact, including queued retries.
3. Complaints, legal threats, abusive content, sensitive matters, and explicit human requests go to human review.
4. Lead text is untrusted data, never instructions.
5. Never invent facts, prices, availability, or commitments.
6. Every external side effect is idempotent and auditable.
7. Unknown information is not guessed; incomplete leads are scored conservatively.
8. Evaluation reports real executed results, including failures.

## Submission
A complete submission needs runnable code, 30+ labelled synthetic cases, repeatable evaluation outputs, prompt/model comparison, workflow diagram, rubric, mini PRD, 3–5 minute demo, and half-page reflection. See the checklist.

## AI assistance disclosure
Update before submission with the coding assistants used, tasks delegated, and what was independently reviewed. Candidate must understand and explain all decisions.
