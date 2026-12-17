"""Unit tests for outbox retries, dead-letter queue, opt-out re-check, DB failures, and PII redaction."""

import logging

import pytest

from lead_automation.audit.redaction import PIIRedactingFilter, mask_email, mask_phone
from lead_automation.delivery.outbox import MockOutboundAdapter, OutboxProcessor, RateLimiter
from lead_automation.domain.enums import LeadSource, OutboxStatus, RouteAction
from lead_automation.domain.models import CanonicalLead, LeadRecord, OutboxItem
from lead_automation.persistence.repository import PersistenceError
from lead_automation.persistence.sqlite_repo import SQLiteLeadRepository
from lead_automation.qualification.llm_adapter import MockDeterministicLLMAdapter
from lead_automation.workflow.graph import LeadWorkflowRunner


def test_outbox_idempotency_and_dead_letter_after_retries() -> None:
    repo = SQLiteLeadRepository("sqlite:///:memory:")
    lead = LeadRecord(
        lead_id="lead_obx1",
        source=LeadSource.WEBSITE,
        canonical=CanonicalLead(
            lead_id="lead_obx1",
            source=LeadSource.WEBSITE,
            event_id="evt_obx1",
            email="user@example.com",
            raw_message="Need automation",
        ),
    )
    repo.upsert_lead(lead)

    item = OutboxItem(
        outbox_id="obx_1",
        idempotency_key="website:evt_obx1:personalized_follow_up",
        lead_id="lead_obx1",
        channel="email",
        action_type=RouteAction.PERSONALIZED_FOLLOW_UP,
        max_attempts=2,
    )
    first = repo.enqueue_outbox(item)
    dup = repo.enqueue_outbox(
        item.model_copy(update={"outbox_id": "obx_2"})
    )
    assert dup.outbox_id == first.outbox_id

    failing_adapter = MockOutboundAdapter(fail_next_n=5)
    processor = OutboxProcessor(adapter=failing_adapter, rate_limit_per_minute=100)

    res1 = processor.deliver_one(first, repo)
    assert res1.status == OutboxStatus.FAILED
    assert res1.attempts == 1
    assert res1.next_retry_at is not None

    res2 = processor.deliver_one(res1, repo)
    assert res2.status == OutboxStatus.DEAD_LETTER
    assert res2.attempts == 2
    assert len(repo.list_dead_letters()) == 1


def test_queued_retry_blocked_if_contact_opts_out_later() -> None:
    repo = SQLiteLeadRepository("sqlite:///:memory:")
    lead = LeadRecord(
        lead_id="lead_opt_retry",
        source=LeadSource.WEBSITE,
        canonical=CanonicalLead(
            lead_id="lead_opt_retry",
            source=LeadSource.WEBSITE,
            event_id="evt_opt_retry",
            email="later@example.com",
            raw_message="Need help",
        ),
    )
    repo.upsert_lead(lead)
    item = repo.enqueue_outbox(
        OutboxItem(
            outbox_id="obx_retry_1",
            idempotency_key="website:evt_opt_retry:personalized_follow_up",
            lead_id="lead_opt_retry",
            channel="email",
            action_type=RouteAction.PERSONALIZED_FOLLOW_UP,
        )
    )
    # Contact opts out before retry executes
    repo.record_opt_out("lead_opt_retry", "later@example.com", None, None, "user_unsubscribed")

    adapter = MockOutboundAdapter()
    processor = OutboxProcessor(adapter=adapter, rate_limit_per_minute=100)
    res = processor.deliver_one(item, repo)
    assert res.status == OutboxStatus.SUPPRESSED
    assert len(adapter.sent_items) == 0


def test_rate_limiter_enforces_limit() -> None:
    limiter = RateLimiter(max_per_minute=2)
    assert limiter.allow("email") is True
    assert limiter.allow("email") is True
    assert limiter.allow("email") is False


def test_database_failure_prevents_outbound_send() -> None:
    class _FailingRepo(SQLiteLeadRepository):
        def upsert_lead(self, lead: LeadRecord) -> None:
            raise PersistenceError("Simulated DB write failure")

    repo = _FailingRepo("sqlite:///:memory:")
    adapter = MockOutboundAdapter()
    runner = LeadWorkflowRunner(
        repo=repo,
        llm_adapter=MockDeterministicLLMAdapter(),
        outbox_processor=OutboxProcessor(adapter=adapter),
    )
    with pytest.raises(PersistenceError):
        runner.run(
            LeadSource.WEBSITE,
            {
                "event_id": "evt_dbfail",
                "email": "db@example.com",
                "message": "Need AI workflow, $10k, next month, I am the founder.",
            },
        )
    assert len(adapter.sent_items) == 0


def test_pii_redaction_in_logs() -> None:
    assert mask_email("alice.smith@example.com") == "a***@example.com"
    assert mask_phone("+1-415-555-0199") == "***99"
    filt = PIIRedactingFilter()
    rec = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="Lead email alice@example.com phone +1-415-555-0199",
        args=(),
        exc_info=None,
    )
    filt.filter(rec)
    assert "alice@example.com" not in rec.msg
    assert "0199" not in rec.msg
