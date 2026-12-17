"""Pydantic v2 domain models for canonical leads, extraction, scoring, and CRM."""

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from lead_automation.domain.enums import (
    LeadClassification,
    LeadSource,
    LeadStatus,
    OutboxStatus,
    RouteAction,
)


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(UTC)


class CanonicalLead(BaseModel):
    """Normalized lead event across all supported webhook sources."""

    lead_id: str
    source: LeadSource
    event_id: str
    received_at: datetime = Field(default_factory=utc_now)
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    instagram_handle: str | None = None
    company: str | None = None
    location: str | None = None
    preferred_channel: str | None = None
    raw_message: str = ""
    consent_marketing: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


class BudgetExtraction(BaseModel):
    """Structured budget extraction matching schemas/lead-extraction.schema.json."""

    model_config = ConfigDict(extra="forbid")

    amount_min: float | None = Field(default=None, ge=0)
    amount_max: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    evidence: str | None = Field(default=None, max_length=500)


class LeadExtraction(BaseModel):
    """Structured LLM extraction matching schemas/lead-extraction.schema.json."""

    model_config = ConfigDict(extra="forbid")

    need: str | None = Field(default=None, max_length=1000)
    budget: BudgetExtraction | None = None
    timeline: str | None = Field(default=None, max_length=300)
    decision_maker: bool | None = None
    company: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    missing_critical_fields: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)

    @field_validator("missing_critical_fields")
    @classmethod
    def _dedup_missing_fields(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(value))

    @field_validator("evidence")
    @classmethod
    def _validate_evidence_lengths(cls, value: list[str]) -> list[str]:
        return [item[:500] for item in value if item and item.strip()]


class PolicyPrecheckResult(BaseModel):
    """Result of deterministic safety and compliance prechecks."""

    opted_out: bool = False
    human_review_required: bool = False
    triggers: list[str] = Field(default_factory=list)
    injection_detected: bool = False
    reason: str = ""


class ScoreBreakdown(BaseModel):
    """Component-level points from docs/SCORING_RUBRIC.md."""

    need_points: int = Field(default=0, ge=0, le=25)
    budget_points: int = Field(default=0, ge=0, le=20)
    timeline_points: int = Field(default=0, ge=0, le=15)
    authority_points: int = Field(default=0, ge=0, le=15)
    fit_points: int = Field(default=0, ge=0, le=15)
    engagement_points: int = Field(default=0, ge=0, le=10)

    @property
    def total(self) -> int:
        return (
            self.need_points
            + self.budget_points
            + self.timeline_points
            + self.authority_points
            + self.fit_points
            + self.engagement_points
        )


class ScoreResult(BaseModel):
    """Deterministic scoring decision."""

    score: int = Field(ge=0, le=100)
    classification: LeadClassification
    breakdown: ScoreBreakdown
    reason: str
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_signals: list[str] = Field(default_factory=list)
    rubric_version: str = "v1"


class ActivityEvent(BaseModel):
    """Immutable audit log event for a lead."""

    event_id: str
    lead_id: str
    event_type: str
    actor: str = "system"
    details: dict[str, Any] = Field(default_factory=dict)
    prompt_version: str | None = None
    model_name: str | None = None
    rubric_version: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class OutboxItem(BaseModel):
    """Durable outbound action record for idempotent delivery."""

    outbox_id: str
    idempotency_key: str
    lead_id: str
    channel: str
    action_type: RouteAction
    payload: dict[str, Any] = Field(default_factory=dict)
    status: OutboxStatus = OutboxStatus.PENDING
    attempts: int = 0
    max_attempts: int = 3
    last_error: str | None = None
    next_retry_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class LeadRecord(BaseModel):
    """Persisted CRM lead record."""

    lead_id: str
    source: LeadSource
    status: LeadStatus = LeadStatus.NEW
    owner: str = "unassigned"
    canonical: CanonicalLead
    extraction: LeadExtraction | None = None
    clarification_questions: list[str] = Field(default_factory=list)
    score_result: ScoreResult | None = None
    route_action: RouteAction | None = None
    opted_out: bool = False
    ambiguous_identity: bool = False
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
