# Lead Automation Agent

Safety-first AI lead qualification, deterministic scoring, and auditable CRM routing workflow built for the Prewise Digital AI Engineer (AI Workflows) assessment.

**Status:** Implemented, tested (27/27 pytest tests passing), evaluated (35 synthetic labelled cases across `qualification-v1` and `qualification-v2`, 94.29% accuracy in mock mode), and deployment-ready for Render/Docker/Vercel + Supabase.

## Goal
Accept website-style and Instagram-style lead events, normalize and deduplicate them, extract qualification facts with a schema-validated LLM, score Hot/Warm/Cold deterministically, persist an auditable CRM record, and route safe next steps. Deterministic code owns policy, scoring, state transitions, deduplication, opt-out enforcement, and external side effects.

## Implemented stack
- Python 3.12+, FastAPI, Pydantic v2, pydantic-settings
- LangGraph (`StateGraph`) for an explicit 12-node workflow
- LLM provider adapter (`MockDeterministicLLMAdapter` offline default + `OpenAICompatibleLLMAdapter` via `httpx`)
- Repository interface (`LeadRepository`) with `SQLiteLeadRepository` (local/tests) and `SupabaseLeadRepository` (PostgREST)
- `pytest` + `ruff` + `scikit-learn` evaluation metrics

## Workflow
```mermaid
flowchart TD
 A[Website / Instagram Webhook] --> B[receive_lead -> normalize_payload]
 B --> C{check_idempotency}
 C -->|Hit| D[Return stored outcome]
 C -->|Miss| E[resolve_duplicate_identity]
 E --> F{apply_safety_prechecks}
 F -->|Opt-out / Human trigger / Ambiguous| S[calculate_deterministic_score]
 F -->|Safe| G[extract_qualification_data]
 G --> V[validate_extraction]
 V -->|Missing critical fields| Q[generate_clarification]
 V -->|Complete| S
 Q --> S
 S --> P[persist_lead]
 P --> R[route_lead]
 R --> O[Outbox + pre-send opt-out recheck]
 O --> Z[record_action_and_audit]
```

## Quickstart (fresh clone)
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

### Run tests & linter
```powershell
python -m pytest
ruff check src tests
```

### Run evaluation harness (35 synthetic cases, v1 vs v2)
```powershell
python -m lead_automation.evaluation.cli
```
Outputs are written to `reports/evaluation_results.json` and `docs/EVALUATION_REPORT.md`.

### Run the 3–5 minute demo
```powershell
python -m lead_automation.scripts.demo
```

### Seed local SQLite database & start FastAPI server
```powershell
python -m lead_automation.scripts.seed
uvicorn lead_automation.api.app:app --reload
```
Open Swagger UI at `http://127.0.0.1:8000/docs`.

## Assumptions & limitations
- Runs in deterministic mock mode (`MockDeterministicLLMAdapter`, `MockOutboundAdapter`) when `LLM_API_KEY` is unset and `OUTBOUND_ENABLED=false`.
- Supports free-tier-friendly OpenAI-compatible LLM providers (`groq`, `gemini`, `openrouter`, `openai`) via `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, and optional `LLM_BASE_URL`.
- Synthetic data only; PII (email/phone) is masked in logs via `PIIRedactingFilter`.
- Live Instagram Graph API, WhatsApp sending, and Google Calendar booking are mocked by design.

## Production Deployment (Render + Supabase)
1. **Supabase Setup**:
   - Open the Supabase SQL Editor and run [supabase/schema.sql](file:///C:/Users/nisha/Downloads/lead-automation-agent/supabase/schema.sql) to create `leads`, `inbound_events`, `activity_events`, `opt_outs`, and `outbox` with RLS enabled.
   - Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` (the server-side secret key, **not** the publishable/anon key) as environment secrets in your hosting platform.
2. **Render Deployment** (recommended for FastAPI):
   - Connect this GitHub repo in Render as a Blueprint (`render.yaml` is included) or Web Service using `Dockerfile`.
   - Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in Render Environment Variables (leave `LLM_API_KEY` empty for mock mode, or set `LLM_PROVIDER=groq`/`gemini` with an API key).
   - Verify `GET /health` returns `{"status": "ok", "database_backend": "supabase", ...}`.
3. **Vercel Deployment** (alternative serverless option):
   - `vercel.json` and `api/index.py` are included; set the same environment variables in Vercel Project Settings. Note that Vercel serverless functions are stateless and have execution time limits, whereas Render runs a persistent Uvicorn process.

## Live Deployment
- **Production API:** https://lead-automation-agent-irh9.onrender.com
- **Health Endpoint:** https://lead-automation-agent-irh9.onrender.com/health
- **Interactive Swagger Docs:** https://lead-automation-agent-irh9.onrender.com/docs

### Render Keep-Alive Workflow
To reduce cold starts on the Render Free Web Service (which sleeps after 15 minutes of inactivity), [render-keepalive.yml](file:///C:/Users/nisha/Downloads/lead-automation-agent/.github/workflows/render-keepalive.yml) pings `/health` every 10 minutes (`3,13,23,33,43,53 * * * *`) and validates `status == "ok"`, `database_backend == "supabase"`, and `environment == "production"`.

- **Manual trigger:** Go to **GitHub Actions → Render Keep-Alive → Run workflow** (or `gh workflow run render-keepalive.yml`).
- **Honest limitations:** This does **not** guarantee 24/7 availability. GitHub scheduled workflows can experience cron delays, public repo schedules can be disabled after 60 days without repository activity, Render can restart or suspend free services independently, and keeping a free instance awake consumes ~720–744 free instance-hours/month within Render's free-tier limits. For guaranteed always-on production uptime, upgrade to a paid Render instance.

## Repository guide
- [docs/ASSIGNMENT_REQUIREMENTS.md](file:///C:/Users/nisha/Downloads/lead-automation-agent/docs/ASSIGNMENT_REQUIREMENTS.md) — acceptance checklist with evidence
- [docs/ARCHITECTURE.md](file:///C:/Users/nisha/Downloads/lead-automation-agent/docs/ARCHITECTURE.md) — design and failure handling
- [docs/SCORING_RUBRIC.md](file:///C:/Users/nisha/Downloads/lead-automation-agent/docs/SCORING_RUBRIC.md) — deterministic score policy
- [docs/EVALUATION_PLAN.md](file:///C:/Users/nisha/Downloads/lead-automation-agent/docs/EVALUATION_PLAN.md) — 30+ labelled cases and metrics plan
- [docs/EVALUATION_REPORT.md](file:///C:/Users/nisha/Downloads/lead-automation-agent/docs/EVALUATION_REPORT.md) — actual measured evaluation results
- [docs/PRD.md](file:///C:/Users/nisha/Downloads/lead-automation-agent/docs/PRD.md) — mini product requirements
- [docs/DEMO_GUIDE.md](file:///C:/Users/nisha/Downloads/lead-automation-agent/docs/DEMO_GUIDE.md) — 3–5 minute demo walkthrough
- [docs/REFLECTION.md](file:///C:/Users/nisha/Downloads/lead-automation-agent/docs/REFLECTION.md) — half-page reflection

## AI assistance disclosure
Developed with AI coding assistance (architecture scaffolding, test generation, and evaluation harness implementation). All deterministic scoring rules, state machine transitions, guardrail regexes, evaluation cases, and test assertions were independently reviewed and verified by running `pytest`, `ruff`, `lead-eval`, and `lead-demo`.
