"""Ingestion package exports."""

from lead_automation.ingestion.identity import IdentityResolution, resolve_identity
from lead_automation.ingestion.normalizer import (
    make_event_key,
    normalize_email,
    normalize_handle,
    normalize_instagram_payload,
    normalize_phone,
    normalize_website_payload,
)
from lead_automation.ingestion.schemas import (
    InstagramWebhookPayload,
    WebsiteWebhookPayload,
)

__all__ = [
    "IdentityResolution",
    "InstagramWebhookPayload",
    "WebsiteWebhookPayload",
    "make_event_key",
    "normalize_email",
    "normalize_handle",
    "normalize_instagram_payload",
    "normalize_phone",
    "normalize_website_payload",
    "resolve_identity",
]
