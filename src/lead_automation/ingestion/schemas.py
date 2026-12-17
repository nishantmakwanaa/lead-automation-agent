"""Inbound webhook payload schemas for website and Instagram-style sources."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


class WebsiteWebhookPayload(BaseModel):
    """Simulated website contact/lead form webhook payload."""

    event_id: str = Field(min_length=1, max_length=128)
    timestamp: datetime | None = None
    full_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    message: str = Field(min_length=1, max_length=5000)
    page_url: str | None = Field(default=None, max_length=500)
    consent_marketing: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("message")
    @classmethod
    def _strip_message(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("message must not be empty")
        return stripped


class InstagramWebhookPayload(BaseModel):
    """Simulated Instagram DM/lead-ad webhook payload."""

    event_id: str = Field(min_length=1, max_length=128)
    timestamp: datetime | None = None
    ig_user_id: str = Field(min_length=1, max_length=128)
    ig_username: str | None = Field(default=None, max_length=100)
    sender_name: str | None = Field(default=None, max_length=200)
    message_text: str = Field(min_length=1, max_length=5000)
    contact_email: str | None = Field(default=None, max_length=254)
    contact_phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    consent_marketing: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("message_text")
    @classmethod
    def _strip_message_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("message_text must not be empty")
        return stripped
