"""FastAPI application with simulated webhook endpoints, CRM views, and outbox controls."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from lead_automation.audit.redaction import configure_logging
from lead_automation.config import Settings, get_settings
from lead_automation.delivery.outbox import MockOutboundAdapter, OutboxProcessor, RateLimiter
from lead_automation.domain.enums import LeadSource, LeadStatus
from lead_automation.domain.models import ActivityEvent
from lead_automation.domain.state_machine import (
    InvalidStateTransitionError,
    transition_status,
)
from lead_automation.ingestion.schemas import (
    InstagramWebhookPayload,
    WebsiteWebhookPayload,
)
from lead_automation.persistence.repository import LeadRepository, PersistenceError
from lead_automation.persistence.sqlite_repo import SQLiteLeadRepository
from lead_automation.persistence.supabase_repo import SupabaseLeadRepository
from lead_automation.qualification.llm_adapter import (
    LLMAdapter,
    MockDeterministicLLMAdapter,
    OpenAICompatibleLLMAdapter,
)
from lead_automation.workflow.graph import LeadWorkflowRunner

logger = logging.getLogger(__name__)


class StatusUpdateRequest(BaseModel):
    target_status: LeadStatus


class OptOutRequest(BaseModel):
    reason: str = "manual_opt_out"


def _build_repo(settings: Settings) -> tuple[LeadRepository, str]:
    if settings.supabase_url and settings.supabase_service_role_key:
        return (
            SupabaseLeadRepository(
                supabase_url=settings.supabase_url,
                service_role_key=settings.supabase_service_role_key,
            ),
            "supabase",
        )
    if settings.supabase_url and settings.supabase_anon_key:
        logger.warning(
            "Using SUPABASE_ANON_KEY without SUPABASE_SERVICE_ROLE_KEY; "
            "requires explicit RLS policies on all CRM tables."
        )
        return (
            SupabaseLeadRepository(
                supabase_url=settings.supabase_url,
                service_role_key=settings.supabase_anon_key,
            ),
            "supabase",
        )
    return SQLiteLeadRepository(database_url=settings.database_url), "sqlite"


def _build_llm_adapter(settings: Settings) -> LLMAdapter:
    if settings.effective_llm_provider != "mock":
        return OpenAICompatibleLLMAdapter(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            base_url=settings.effective_llm_base_url,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    return MockDeterministicLLMAdapter()


def create_app(
    settings: Settings | None = None,
    repo: LeadRepository | None = None,
    llm_adapter: LLMAdapter | None = None,
    outbox_processor: OutboxProcessor | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    if repo is not None:
        repository = repo
        db_backend = "supabase" if isinstance(repo, SupabaseLeadRepository) else "sqlite"
    else:
        repository, db_backend = _build_repo(cfg)
    adapter = llm_adapter or _build_llm_adapter(cfg)
    processor = outbox_processor or OutboxProcessor(
        adapter=MockOutboundAdapter(),
        rate_limit_per_minute=cfg.outbound_rate_limit_per_minute,
    )
    ingress_limiter = RateLimiter(cfg.ingress_rate_limit_per_minute)

    runner = LeadWorkflowRunner(
        repo=repository,
        llm_adapter=adapter,
        outbox_processor=processor,
        prompt_variant=cfg.prompt_variant,
        rubric_version=cfg.rubric_version,
        max_llm_retries=cfg.llm_max_retries,
    )

    app = FastAPI(
        title="Lead Automation Agent API",
        version="0.1.0",
        description="Safety-first AI lead qualification, deterministic scoring, and auditable CRM routing.",
    )
    origins = [o.strip() for o in cfg.cors_allow_origins.split(",") if o.strip()] or ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    app.state.repo = repository
    app.state.runner = runner
    app.state.outbox_processor = processor

    def _check_ingress_rate_limit(request: Request, source: str) -> None:
        client_host = request.client.host if request.client else "unknown"
        if not ingress_limiter.allow(f"{source}:{client_host}"):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Ingress rate limit exceeded",
                headers={"Retry-After": "60"},
            )

    @app.get("/health")
    def health() -> dict[str, Any]:
        llm_provider = cfg.effective_llm_provider
        return {
            "status": "ok",
            "environment": cfg.app_env,
            "database_backend": db_backend,
            "llm_mode": "mock" if llm_provider == "mock" else "live",
            "llm_provider": llm_provider,
            "prompt_variant": cfg.prompt_variant,
            "rubric_version": cfg.rubric_version,
            "outbound_enabled": cfg.outbound_enabled,
        }

    @app.post("/webhooks/website")
    def ingest_website(payload: WebsiteWebhookPayload, request: Request) -> dict[str, Any]:
        _check_ingress_rate_limit(request, "website")
        try:
            state = runner.run(LeadSource.WEBSITE, payload.model_dump(mode="json"))
            return state["final_outcome"]
        except PersistenceError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Database error: {exc}",
            ) from exc

    @app.post("/webhooks/instagram")
    def ingest_instagram(payload: InstagramWebhookPayload, request: Request) -> dict[str, Any]:
        _check_ingress_rate_limit(request, "instagram")
        try:
            state = runner.run(LeadSource.INSTAGRAM, payload.model_dump(mode="json"))
            return state["final_outcome"]
        except PersistenceError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Database error: {exc}",
            ) from exc

    @app.get("/leads")
    def list_leads(
        lead_status: LeadStatus | None = Query(default=None, alias="status"),
        limit: int = Query(default=100, ge=1, le=500),
    ) -> list[dict[str, Any]]:
        leads = repository.list_leads(status=lead_status, limit=limit)
        return [lead.model_dump(mode="json") for lead in leads]

    @app.get("/leads/{lead_id}")
    def get_lead(lead_id: str) -> dict[str, Any]:
        lead = repository.get_lead(lead_id)
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        activities = repository.list_activities(lead_id)
        return {
            "lead": lead.model_dump(mode="json"),
            "activities": [a.model_dump(mode="json") for a in activities],
        }

    @app.post("/leads/{lead_id}/status")
    def update_lead_status(lead_id: str, body: StatusUpdateRequest) -> dict[str, Any]:
        lead = repository.get_lead(lead_id)
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        try:
            new_status = transition_status(lead.status, body.target_status)
        except InvalidStateTransitionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        old_status = lead.status
        lead.status = new_status
        lead.updated_at = datetime.now(UTC)
        repository.upsert_lead(lead)
        repository.append_activity(
            ActivityEvent(
                event_id=f"act_{uuid.uuid4().hex[:12]}",
                lead_id=lead_id,
                event_type="status_changed",
                actor="operator",
                details={"from": old_status.value, "to": new_status.value},
            )
        )
        return {"lead_id": lead_id, "status": new_status.value}

    @app.post("/leads/{lead_id}/opt-out")
    def opt_out_lead(lead_id: str, body: OptOutRequest) -> dict[str, Any]:
        lead = repository.get_lead(lead_id)
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found")
        lead.opted_out = True
        if lead.status != LeadStatus.OPTED_OUT:
            lead.status = transition_status(lead.status, LeadStatus.OPTED_OUT)
        lead.updated_at = datetime.now(UTC)
        repository.upsert_lead(lead)
        repository.record_opt_out(
            lead_id=lead.lead_id,
            email=lead.canonical.email,
            phone=lead.canonical.phone,
            instagram_handle=lead.canonical.instagram_handle,
            reason=body.reason,
        )
        repository.append_activity(
            ActivityEvent(
                event_id=f"act_{uuid.uuid4().hex[:12]}",
                lead_id=lead_id,
                event_type="manual_opt_out",
                actor="operator",
                details={"reason": body.reason},
            )
        )
        return {"lead_id": lead_id, "opted_out": True, "status": lead.status.value}

    @app.post("/outbox/process")
    def process_outbox(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
        items = processor.process_pending(repository, limit=limit)
        return {
            "processed_count": len(items),
            "items": [i.model_dump(mode="json") for i in items],
        }

    @app.get("/outbox/dead-letters")
    def list_dead_letters(limit: int = Query(default=50, ge=1, le=200)) -> list[dict[str, Any]]:
        items = repository.list_dead_letters(limit=limit)
        return [i.model_dump(mode="json") for i in items]

    return app


app = create_app()
