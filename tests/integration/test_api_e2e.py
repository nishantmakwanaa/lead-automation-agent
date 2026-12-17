"""End-to-end FastAPI integration tests."""

from fastapi.testclient import TestClient

from lead_automation.api.app import create_app
from lead_automation.config import Settings
from lead_automation.delivery.outbox import MockOutboundAdapter, OutboxProcessor
from lead_automation.persistence.sqlite_repo import SQLiteLeadRepository
from lead_automation.qualification.llm_adapter import MockDeterministicLLMAdapter


def _make_client() -> tuple[TestClient, SQLiteLeadRepository, MockOutboundAdapter]:
    repo = SQLiteLeadRepository("sqlite:///:memory:")
    adapter = MockOutboundAdapter()
    processor = OutboxProcessor(adapter=adapter, rate_limit_per_minute=50)
    settings = Settings(ingress_rate_limit_per_minute=20)
    app = create_app(
        settings=settings,
        repo=repo,
        llm_adapter=MockDeterministicLLMAdapter(),
        outbox_processor=processor,
    )
    return TestClient(app), repo, adapter


def test_health_and_end_to_end_webhooks() -> None:
    client, _, adapter = _make_client()
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Hot website lead
    hot_resp = client.post(
        "/webhooks/website",
        json={
            "event_id": "api_hot_1",
            "full_name": "Maya Lin",
            "email": "maya@northstar.example",
            "phone": "+1-415-555-0101",
            "company": "Northstar",
            "location": "SF",
            "message": "Need AI lead automation workflow, budget $12,000, launch next month. I am the founder.",
        },
    )
    assert hot_resp.status_code == 200
    data = hot_resp.json()
    assert data["classification"] == "Hot"
    assert data["route_action"] == "consultation_booking"
    assert data["status"] == "Follow-up Sent"
    assert len(adapter.sent_items) == 1

    # Idempotent replay creates no duplicate send
    replay = client.post(
        "/webhooks/website",
        json={
            "event_id": "api_hot_1",
            "full_name": "Maya Lin",
            "email": "maya@northstar.example",
            "message": "Need AI lead automation workflow, budget $12,000, launch next month. I am the founder.",
        },
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True
    assert len(adapter.sent_items) == 1

    # Instagram lead
    ig_resp = client.post(
        "/webhooks/instagram",
        json={
            "event_id": "api_ig_1",
            "ig_user_id": "ig_99",
            "ig_username": "warm_lead",
            "sender_name": "Marco",
            "contact_email": "marco@retail.example",
            "company": "Retail Co",
            "message_text": "Looking for CRM automation for our team.",
        },
    )
    assert ig_resp.status_code == 200
    assert ig_resp.json()["classification"] == "Warm"

    # Lead details & invalid status transition rejected
    lead_id = data["lead_id"]
    detail = client.get(f"/leads/{lead_id}")
    assert detail.status_code == 200
    assert len(detail.json()["activities"]) >= 1

    bad_status = client.post(f"/leads/{lead_id}/status", json={"target_status": "New"})
    assert bad_status.status_code == 400

    # Manual opt-out works
    opt_out = client.post(f"/leads/{lead_id}/opt-out", json={"reason": "customer_requested"})
    assert opt_out.status_code == 200
    assert opt_out.json()["status"] == "Opted-out"


def test_ingress_rate_limit_returns_429() -> None:
    repo = SQLiteLeadRepository("sqlite:///:memory:")
    app = create_app(
        settings=Settings(ingress_rate_limit_per_minute=2),
        repo=repo,
        llm_adapter=MockDeterministicLLMAdapter(),
    )
    client = TestClient(app)
    payload = {"event_id": "rl_1", "message": "hi"}
    assert client.post("/webhooks/website", json=payload).status_code == 200
    assert client.post("/webhooks/website", json={**payload, "event_id": "rl_2"}).status_code == 200
    r3 = client.post("/webhooks/website", json={**payload, "event_id": "rl_3"})
    assert r3.status_code == 429
    assert r3.headers.get("retry-after") == "60"
