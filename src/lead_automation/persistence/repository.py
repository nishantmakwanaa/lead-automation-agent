"""Repository interface and persistence errors for CRM, audit, and outbox."""

from abc import ABC, abstractmethod
from typing import Any

from lead_automation.domain.enums import LeadSource, LeadStatus
from lead_automation.domain.models import ActivityEvent, LeadRecord, OutboxItem


class PersistenceError(RuntimeError):
    """Raised when a storage operation fails."""


class LeadRepository(ABC):
    """Abstract repository interface compatible with SQLite and Supabase."""

    @abstractmethod
    def get_event_outcome(self, source: LeadSource, event_id: str) -> dict[str, Any] | None:
        """Return stored outcome for an already-processed inbound event."""

    @abstractmethod
    def save_event_outcome(
        self,
        source: LeadSource,
        event_id: str,
        lead_id: str,
        outcome: dict[str, Any],
    ) -> None:
        """Persist inbound event idempotency record."""

    @abstractmethod
    def find_by_normalized_contact(
        self,
        email: str | None,
        phone: str | None,
        instagram_handle: str | None,
    ) -> list[LeadRecord]:
        """Find candidate lead records matching any normalized identifier."""

    @abstractmethod
    def get_lead(self, lead_id: str) -> LeadRecord | None:
        """Retrieve a lead by its ID."""

    @abstractmethod
    def list_leads(self, status: LeadStatus | None = None, limit: int = 100) -> list[LeadRecord]:
        """List leads, optionally filtered by status."""

    @abstractmethod
    def upsert_lead(self, lead: LeadRecord) -> None:
        """Insert or update a lead record."""

    @abstractmethod
    def append_activity(self, event: ActivityEvent) -> None:
        """Append an immutable audit event."""

    @abstractmethod
    def list_activities(self, lead_id: str) -> list[ActivityEvent]:
        """Return chronological activity events for a lead."""

    @abstractmethod
    def is_opted_out(
        self,
        email: str | None,
        phone: str | None,
        instagram_handle: str | None,
    ) -> bool:
        """Check whether any contact identifier is on the opt-out suppression list."""

    @abstractmethod
    def record_opt_out(
        self,
        lead_id: str | None,
        email: str | None,
        phone: str | None,
        instagram_handle: str | None,
        reason: str,
    ) -> None:
        """Persist an opt-out suppression entry."""

    @abstractmethod
    def enqueue_outbox(self, item: OutboxItem) -> OutboxItem:
        """Persist an outbox item idempotently by idempotency_key."""

    @abstractmethod
    def get_outbox_by_idempotency_key(self, idempotency_key: str) -> OutboxItem | None:
        """Fetch an outbox item by its idempotency key."""

    @abstractmethod
    def list_pending_outbox(self, limit: int = 50) -> list[OutboxItem]:
        """List outbox items ready for delivery or retry."""

    @abstractmethod
    def update_outbox(self, item: OutboxItem) -> None:
        """Update outbox delivery status, attempts, and error metadata."""

    @abstractmethod
    def list_dead_letters(self, limit: int = 50) -> list[OutboxItem]:
        """List dead-lettered outbox items."""
