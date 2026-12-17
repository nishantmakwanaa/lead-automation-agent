"""Durable outbox processor, rate limiting, and mocked delivery/booking adapters."""

import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Any

from lead_automation.domain.enums import OutboxStatus, RouteAction
from lead_automation.domain.models import ActivityEvent, OutboxItem
from lead_automation.persistence.repository import LeadRepository


class DeliveryError(RuntimeError):
    """Raised when an outbound delivery attempt fails."""


class RateLimiter:
    """Thread-safe sliding-window per-minute rate limiter."""

    def __init__(self, max_per_minute: int) -> None:
        self._max = max(1, max_per_minute)
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            q = self._events[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self._max:
                return False
            q.append(now)
            return True


class OutboundAdapter(ABC):
    """Abstract delivery adapter for outbound messages and consultation bookings."""

    @abstractmethod
    def send(self, item: OutboxItem) -> dict[str, Any]:
        """Deliver an outbox item and return provider receipt metadata."""


class MockOutboundAdapter(OutboundAdapter):
    """Safe default mock adapter that never sends real external messages."""

    def __init__(self, fail_next_n: int = 0) -> None:
        self.fail_next_n = fail_next_n
        self.sent_items: list[OutboxItem] = []

    def send(self, item: OutboxItem) -> dict[str, Any]:
        if self.fail_next_n > 0:
            self.fail_next_n -= 1
            raise DeliveryError("Simulated transient outbound delivery failure")
        self.sent_items.append(item)
        if item.action_type == RouteAction.CONSULTATION_BOOKING:
            return {
                "provider": "mock_booking",
                "booking_request_id": f"bk_{uuid.uuid4().hex[:10]}",
                "simulated": True,
                "availability_claimed": False,
            }
        return {
            "provider": "mock_messaging",
            "message_id": f"msg_{uuid.uuid4().hex[:10]}",
            "simulated": True,
        }


class OutboxProcessor:
    """Processes durable outbox items with pre-send opt-out checks, backoff, and DLQ."""

    def __init__(
        self,
        adapter: OutboundAdapter | None = None,
        rate_limit_per_minute: int = 10,
    ) -> None:
        self._adapter = adapter or MockOutboundAdapter()
        self._rate_limiter = RateLimiter(rate_limit_per_minute)

    def process_pending(self, repo: LeadRepository, limit: int = 50) -> list[OutboxItem]:
        """Process ready outbox items idempotently."""
        items = repo.list_pending_outbox(limit=limit)
        processed: list[OutboxItem] = []
        for item in items:
            processed.append(self.deliver_one(item, repo))
        return processed

    def deliver_one(self, item: OutboxItem, repo: LeadRepository) -> OutboxItem:
        """Attempt delivery of a single outbox item with opt-out and retry guards."""
        now = datetime.now(UTC)

        # Always re-check opt-out immediately before every send attempt (including retries)
        lead = repo.get_lead(item.lead_id)
        is_opted_out = False
        if lead is not None:
            is_opted_out = lead.opted_out or repo.is_opted_out(
                email=lead.canonical.email,
                phone=lead.canonical.phone,
                instagram_handle=lead.canonical.instagram_handle,
            )

        if is_opted_out or item.action_type == RouteAction.SUPPRESS_OPT_OUT:
            item.status = OutboxStatus.SUPPRESSED
            item.last_error = "Suppressed due to opt-out"
            item.updated_at = now
            repo.update_outbox(item)
            repo.append_activity(
                ActivityEvent(
                    event_id=f"evt_{uuid.uuid4().hex[:12]}",
                    lead_id=item.lead_id,
                    event_type="outbound_suppressed_opt_out",
                    details={"outbox_id": item.outbox_id, "idempotency_key": item.idempotency_key},
                )
            )
            return item

        if not self._rate_limiter.allow(item.channel):
            item.next_retry_at = now + timedelta(seconds=60)
            item.last_error = "Rate limit exceeded; deferred"
            item.updated_at = now
            repo.update_outbox(item)
            return item

        item.attempts += 1
        try:
            receipt = self._adapter.send(item)
            item.status = OutboxStatus.SENT
            item.last_error = None
            item.next_retry_at = None
            item.updated_at = now
            repo.update_outbox(item)
            repo.append_activity(
                ActivityEvent(
                    event_id=f"evt_{uuid.uuid4().hex[:12]}",
                    lead_id=item.lead_id,
                    event_type="outbound_delivered",
                    details={
                        "outbox_id": item.outbox_id,
                        "action_type": item.action_type.value,
                        "receipt": receipt,
                    },
                )
            )
        except DeliveryError as exc:
            item.last_error = str(exc)
            item.updated_at = now
            if item.attempts >= item.max_attempts:
                item.status = OutboxStatus.DEAD_LETTER
                item.next_retry_at = None
                event_type = "outbound_dead_lettered"
            else:
                item.status = OutboxStatus.FAILED
                backoff_seconds = 2 ** item.attempts
                item.next_retry_at = now + timedelta(seconds=backoff_seconds)
                event_type = "outbound_retry_scheduled"
            repo.update_outbox(item)
            repo.append_activity(
                ActivityEvent(
                    event_id=f"evt_{uuid.uuid4().hex[:12]}",
                    lead_id=item.lead_id,
                    event_type=event_type,
                    details={
                        "outbox_id": item.outbox_id,
                        "attempts": item.attempts,
                        "error": str(exc),
                    },
                )
            )
        return item
