"""Supabase PostgREST repository implementation matching LeadRepository."""

from datetime import UTC, datetime
from typing import Any

import httpx

from lead_automation.domain.enums import LeadSource, LeadStatus, OutboxStatus
from lead_automation.domain.models import ActivityEvent, LeadRecord, OutboxItem
from lead_automation.persistence.repository import LeadRepository, PersistenceError


class SupabaseLeadRepository(LeadRepository):
    """Repository backed by Supabase REST API (PostgREST)."""

    def __init__(
        self,
        supabase_url: str,
        service_role_key: str,
        timeout: float = 10.0,
        client: httpx.Client | None = None,
    ) -> None:
        if not supabase_url or not service_role_key:
            raise PersistenceError("Supabase URL and service role key are required")
        self._base_url = supabase_url.rstrip("/") + "/rest/v1"
        self._headers = {
            "apikey": service_role_key,
            "Authorization": f"Bearer {service_role_key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        self._client = client or httpx.Client(timeout=timeout, headers=self._headers)

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            resp = self._client.request(method, f"{self._base_url}/{path}", **kwargs)
            resp.raise_for_status()
            return resp.json() if resp.text else None
        except httpx.HTTPError as exc:
            raise PersistenceError(f"Supabase request failed: {exc}") from exc

    def get_event_outcome(self, source: LeadSource, event_id: str) -> dict[str, Any] | None:
        key = f"{source.value}:{event_id}"
        rows = self._request("GET", "inbound_events", params={"event_key": f"eq.{key}", "select": "outcome_json"})
        if not rows:
            return None
        return rows[0]["outcome_json"]

    def save_event_outcome(
        self,
        source: LeadSource,
        event_id: str,
        lead_id: str,
        outcome: dict[str, Any],
    ) -> None:
        key = f"{source.value}:{event_id}"
        self._request(
            "POST",
            "inbound_events",
            headers={**self._headers, "Prefer": "resolution=ignore-duplicates"},
            json={
                "event_key": key,
                "source": source.value,
                "event_id": event_id,
                "lead_id": lead_id,
                "outcome_json": outcome,
                "created_at": datetime.now(UTC).isoformat(),
            },
        )

    def find_by_normalized_contact(
        self,
        email: str | None,
        phone: str | None,
        instagram_handle: str | None,
    ) -> list[LeadRecord]:
        filters: list[str] = []
        if email:
            filters.append(f"email.eq.{email}")
        if phone:
            filters.append(f"phone.eq.{phone}")
        if instagram_handle:
            filters.append(f"instagram_handle.eq.{instagram_handle}")
        if not filters:
            return []
        rows = self._request(
            "GET",
            "leads",
            params={"or": f"({','.join(filters)})", "select": "payload_json"},
        )
        return [LeadRecord.model_validate(r["payload_json"]) for r in (rows or [])]

    def get_lead(self, lead_id: str) -> LeadRecord | None:
        rows = self._request("GET", "leads", params={"lead_id": f"eq.{lead_id}", "select": "payload_json"})
        if not rows:
            return None
        return LeadRecord.model_validate(rows[0]["payload_json"])

    def list_leads(self, status: LeadStatus | None = None, limit: int = 100) -> list[LeadRecord]:
        params: dict[str, Any] = {"select": "payload_json", "order": "updated_at.desc", "limit": limit}
        if status is not None:
            params["status"] = f"eq.{status.value}"
        rows = self._request("GET", "leads", params=params)
        return [LeadRecord.model_validate(r["payload_json"]) for r in (rows or [])]

    def upsert_lead(self, lead: LeadRecord) -> None:
        self._request(
            "POST",
            "leads",
            headers={**self._headers, "Prefer": "resolution=merge-duplicates"},
            json={
                "lead_id": lead.lead_id,
                "source": lead.source.value,
                "status": lead.status.value,
                "owner": lead.owner,
                "email": lead.canonical.email,
                "phone": lead.canonical.phone,
                "instagram_handle": lead.canonical.instagram_handle,
                "opted_out": lead.opted_out,
                "payload_json": lead.model_dump(mode="json"),
                "created_at": lead.created_at.isoformat(),
                "updated_at": lead.updated_at.isoformat(),
            },
        )

    def append_activity(self, event: ActivityEvent) -> None:
        self._request(
            "POST",
            "activity_events",
            json={
                "event_id": event.event_id,
                "lead_id": event.lead_id,
                "event_type": event.event_type,
                "actor": event.actor,
                "payload_json": event.model_dump(mode="json"),
                "created_at": event.created_at.isoformat(),
            },
        )

    def list_activities(self, lead_id: str) -> list[ActivityEvent]:
        rows = self._request(
            "GET",
            "activity_events",
            params={"lead_id": f"eq.{lead_id}", "select": "payload_json", "order": "created_at.asc"},
        )
        return [ActivityEvent.model_validate(r["payload_json"]) for r in (rows or [])]

    def is_opted_out(
        self,
        email: str | None,
        phone: str | None,
        instagram_handle: str | None,
    ) -> bool:
        filters: list[str] = []
        if email:
            filters.append(f"email.eq.{email}")
        if phone:
            filters.append(f"phone.eq.{phone}")
        if instagram_handle:
            filters.append(f"instagram_handle.eq.{instagram_handle}")
        if not filters:
            return False
        rows = self._request(
            "GET",
            "opt_outs",
            params={"or": f"({','.join(filters)})", "select": "id", "limit": 1},
        )
        return bool(rows)

    def record_opt_out(
        self,
        lead_id: str | None,
        email: str | None,
        phone: str | None,
        instagram_handle: str | None,
        reason: str,
    ) -> None:
        self._request(
            "POST",
            "opt_outs",
            json={
                "lead_id": lead_id,
                "email": email,
                "phone": phone,
                "instagram_handle": instagram_handle,
                "reason": reason,
                "created_at": datetime.now(UTC).isoformat(),
            },
        )

    def enqueue_outbox(self, item: OutboxItem) -> OutboxItem:
        existing = self.get_outbox_by_idempotency_key(item.idempotency_key)
        if existing:
            return existing
        self._request(
            "POST",
            "outbox",
            json={
                "outbox_id": item.outbox_id,
                "idempotency_key": item.idempotency_key,
                "lead_id": item.lead_id,
                "status": item.status.value,
                "payload_json": item.model_dump(mode="json"),
                "next_retry_at": item.next_retry_at.isoformat() if item.next_retry_at else None,
                "created_at": item.created_at.isoformat(),
                "updated_at": item.updated_at.isoformat(),
            },
        )
        return item

    def get_outbox_by_idempotency_key(self, idempotency_key: str) -> OutboxItem | None:
        rows = self._request(
            "GET",
            "outbox",
            params={"idempotency_key": f"eq.{idempotency_key}", "select": "payload_json"},
        )
        if not rows:
            return None
        return OutboxItem.model_validate(rows[0]["payload_json"])

    def list_pending_outbox(self, limit: int = 50) -> list[OutboxItem]:
        rows = self._request(
            "GET",
            "outbox",
            params={
                "status": f"in.({OutboxStatus.PENDING.value},{OutboxStatus.FAILED.value})",
                "select": "payload_json",
                "order": "created_at.asc",
                "limit": limit,
            },
        )
        return [OutboxItem.model_validate(r["payload_json"]) for r in (rows or [])]

    def update_outbox(self, item: OutboxItem) -> None:
        self._request(
            "PATCH",
            "outbox",
            params={"outbox_id": f"eq.{item.outbox_id}"},
            json={
                "status": item.status.value,
                "payload_json": item.model_dump(mode="json"),
                "next_retry_at": item.next_retry_at.isoformat() if item.next_retry_at else None,
                "updated_at": item.updated_at.isoformat(),
            },
        )

    def list_dead_letters(self, limit: int = 50) -> list[OutboxItem]:
        rows = self._request(
            "GET",
            "outbox",
            params={"status": f"eq.{OutboxStatus.DEAD_LETTER.value}", "select": "payload_json", "limit": limit},
        )
        return [OutboxItem.model_validate(r["payload_json"]) for r in (rows or [])]
