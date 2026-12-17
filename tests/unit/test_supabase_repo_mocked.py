"""Mocked unit tests for SupabaseLeadRepository using httpx.MockTransport.

NOTE: These tests verify the PostgREST HTTP adapter logic offline using mocks.
They do NOT claim live Supabase network integration.
"""

import json

import httpx
import pytest

from lead_automation.domain.enums import LeadSource, LeadStatus, OutboxStatus, RouteAction
from lead_automation.domain.models import CanonicalLead, LeadRecord, OutboxItem
from lead_automation.persistence.repository import PersistenceError
from lead_automation.persistence.supabase_repo import SupabaseLeadRepository


def _sample_lead() -> LeadRecord:
    return LeadRecord(
        lead_id="lead_supa_1",
        source=LeadSource.WEBSITE,
        status=LeadStatus.SCORED,
        canonical=CanonicalLead(
            lead_id="lead_supa_1",
            source=LeadSource.WEBSITE,
            event_id="evt_supa_1",
            email="supa@example.com",
            phone="+14155550101",
            raw_message="Need CRM automation",
        ),
    )


def test_supabase_repo_mocked_crud_and_opt_out() -> None:
    lead = _sample_lead()
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.method == "POST" and request.url.path.endswith("/leads"):
            return httpx.Response(200, json=[{"lead_id": lead.lead_id}])
        if request.method == "GET" and request.url.path.endswith("/leads"):
            return httpx.Response(200, json=[{"payload_json": lead.model_dump(mode="json")}])
        if request.method == "GET" and request.url.path.endswith("/opt_outs"):
            return httpx.Response(200, json=[{"id": 1}])
        if request.method == "POST" and request.url.path.endswith("/inbound_events"):
            return httpx.Response(201, json=[])
        if request.method == "GET" and request.url.path.endswith("/inbound_events"):
            return httpx.Response(200, json=[{"outcome_json": {"lead_id": lead.lead_id}}])
        if request.method == "GET" and request.url.path.endswith("/outbox"):
            return httpx.Response(200, json=[])
        if request.method == "POST" and request.url.path.endswith("/outbox"):
            body = json.loads(request.content.decode())
            return httpx.Response(201, json=[body])
        return httpx.Response(200, json=[])

    client = httpx.Client(transport=httpx.MockTransport(handler))
    repo = SupabaseLeadRepository(
        supabase_url="https://example.supabase.co",
        service_role_key="mock-service-role-key",
        client=client,
    )

    repo.upsert_lead(lead)
    fetched = repo.get_lead(lead.lead_id)
    assert fetched is not None
    assert fetched.lead_id == lead.lead_id

    matches = repo.find_by_normalized_contact("supa@example.com", None, None)
    assert len(matches) == 1

    assert repo.is_opted_out("supa@example.com", None, None) is True

    repo.save_event_outcome(LeadSource.WEBSITE, "evt_supa_1", lead.lead_id, {"lead_id": lead.lead_id})
    outcome = repo.get_event_outcome(LeadSource.WEBSITE, "evt_supa_1")
    assert outcome == {"lead_id": lead.lead_id}

    item = OutboxItem(
        outbox_id="obx_supa_1",
        idempotency_key="website:evt_supa_1:personalized_follow_up",
        lead_id=lead.lead_id,
        channel="email",
        action_type=RouteAction.PERSONALIZED_FOLLOW_UP,
        status=OutboxStatus.PENDING,
    )
    enqueued = repo.enqueue_outbox(item)
    assert enqueued.outbox_id == "obx_supa_1"


def test_supabase_repo_raises_persistence_error_on_http_500() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"message": "Internal error"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    repo = SupabaseLeadRepository(
        supabase_url="https://example.supabase.co",
        service_role_key="mock-service-role-key",
        client=client,
    )
    with pytest.raises(PersistenceError):
        repo.get_lead("lead_missing")
