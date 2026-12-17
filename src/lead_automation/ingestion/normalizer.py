"""Normalization from source-specific payloads into CanonicalLead."""

import re
import uuid
from datetime import UTC, datetime

from lead_automation.domain.enums import LeadSource
from lead_automation.domain.models import CanonicalLead
from lead_automation.ingestion.schemas import (
    InstagramWebhookPayload,
    WebsiteWebhookPayload,
)

_EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def normalize_email(email: str | None) -> str | None:
    """Normalize email to lowercase stripped form; return None if invalid."""
    if not email:
        return None
    cleaned = email.strip().lower()
    if not cleaned or not _EMAIL_PATTERN.match(cleaned):
        return None
    return cleaned


def normalize_phone(phone: str | None) -> str | None:
    """Normalize phone number to +digits or digits; return None if too short."""
    if not phone:
        return None
    stripped = phone.strip()
    has_plus = stripped.startswith("+")
    digits = re.sub(r"\D", "", stripped)
    if len(digits) < 7 or len(digits) > 15:
        return None
    return f"+{digits}" if has_plus else digits


def normalize_handle(handle: str | None) -> str | None:
    """Normalize social handle by stripping whitespace and leading '@'."""
    if not handle:
        return None
    cleaned = handle.strip().lstrip("@").lower()
    return cleaned or None


def _clean_text(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned or None


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(UTC)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def make_event_key(source: LeadSource, event_id: str) -> str:
    """Build deterministic idempotency key for an inbound webhook event."""
    return f"{source.value}:{event_id.strip()}"


def normalize_website_payload(payload: WebsiteWebhookPayload) -> CanonicalLead:
    """Convert a WebsiteWebhookPayload into a CanonicalLead."""
    meta = dict(payload.metadata)
    if payload.page_url:
        meta["page_url"] = payload.page_url
    return CanonicalLead(
        lead_id=f"lead_{uuid.uuid4().hex[:12]}",
        source=LeadSource.WEBSITE,
        event_id=payload.event_id.strip(),
        received_at=_ensure_utc(payload.timestamp),
        name=_clean_text(payload.full_name),
        email=normalize_email(payload.email),
        phone=normalize_phone(payload.phone),
        instagram_handle=None,
        company=_clean_text(payload.company),
        location=_clean_text(payload.location),
        preferred_channel="email",
        raw_message=payload.message.strip(),
        consent_marketing=payload.consent_marketing,
        metadata=meta,
    )


def normalize_instagram_payload(payload: InstagramWebhookPayload) -> CanonicalLead:
    """Convert an InstagramWebhookPayload into a CanonicalLead."""
    meta = dict(payload.metadata)
    meta["ig_user_id"] = payload.ig_user_id.strip()
    return CanonicalLead(
        lead_id=f"lead_{uuid.uuid4().hex[:12]}",
        source=LeadSource.INSTAGRAM,
        event_id=payload.event_id.strip(),
        received_at=_ensure_utc(payload.timestamp),
        name=_clean_text(payload.sender_name),
        email=normalize_email(payload.contact_email),
        phone=normalize_phone(payload.contact_phone),
        instagram_handle=normalize_handle(payload.ig_username) or payload.ig_user_id.strip(),
        company=_clean_text(payload.company),
        location=_clean_text(payload.location),
        preferred_channel="instagram_dm",
        raw_message=payload.message_text.strip(),
        consent_marketing=payload.consent_marketing,
        metadata=meta,
    )
