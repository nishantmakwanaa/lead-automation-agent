"""Unit tests for payload normalization and Pydantic/JSON schema validation."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from lead_automation.domain.models import LeadExtraction
from lead_automation.ingestion.normalizer import (
    normalize_email,
    normalize_instagram_payload,
    normalize_phone,
    normalize_website_payload,
)
from lead_automation.ingestion.schemas import (
    InstagramWebhookPayload,
    WebsiteWebhookPayload,
)


def test_normalize_email_and_phone() -> None:
    assert normalize_email("  Alice.Smith@Example.COM ") == "alice.smith@example.com"
    assert normalize_email("not-an-email") is None
    assert normalize_phone("+1 (415) 555-0199") == "+14155550199"
    assert normalize_phone("123") is None


def test_normalize_website_and_instagram_into_canonical() -> None:
    web = WebsiteWebhookPayload(
        event_id="evt_w_1",
        full_name="  Maya   Lin ",
        email="MAYA@EXAMPLE.COM",
        phone="+1 (415) 555-0101",
        company="Northstar Ops",
        message="Need AI lead automation",
    )
    ig = InstagramWebhookPayload(
        event_id="evt_ig_1",
        ig_user_id="ig_123",
        ig_username="@Maya_Lin",
        sender_name="Maya Lin",
        contact_email="maya@example.com",
        message_text="Following up on Instagram",
    )
    c_web = normalize_website_payload(web)
    c_ig = normalize_instagram_payload(ig)

    assert c_web.email == "maya@example.com"
    assert c_web.phone == "+14155550101"
    assert c_web.name == "Maya Lin"
    assert c_ig.email == "maya@example.com"
    assert c_ig.instagram_handle == "maya_lin"
    assert c_ig.preferred_channel == "instagram_dm"


def test_invalid_webhook_payload_rejected() -> None:
    with pytest.raises(ValidationError):
        WebsiteWebhookPayload(event_id="evt_bad", message="   ")


def test_lead_extraction_forbids_extra_fields_and_matches_schema() -> None:
    schema_path = Path(__file__).resolve().parents[2] / "schemas" / "lead-extraction.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert set(schema["required"]).issubset(set(LeadExtraction.model_fields.keys()))

    with pytest.raises(ValidationError):
        LeadExtraction.model_validate(
            {
                "need": "CRM automation",
                "confidence": 0.8,
                "unexpected_field": "should_fail",
            }
        )
