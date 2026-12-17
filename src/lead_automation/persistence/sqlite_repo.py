"""SQLite implementation of LeadRepository for local development and testing."""

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lead_automation.domain.enums import LeadSource, LeadStatus, OutboxStatus
from lead_automation.domain.models import ActivityEvent, LeadRecord, OutboxItem
from lead_automation.persistence.repository import LeadRepository, PersistenceError


def _sqlite_path_from_url(database_url: str) -> str:
    if database_url == ":memory:" or database_url == "sqlite:///:memory:":
        return ":memory:"
    if database_url.startswith("sqlite:///"):
        return database_url[len("sqlite:///") :]
    return database_url


class SQLiteLeadRepository(LeadRepository):
    """Thread-safe SQLite repository for leads, audit events, opt-outs, and outbox."""

    def __init__(self, database_url: str = "sqlite:///./lead_automation.db") -> None:
        self._db_path = _sqlite_path_from_url(database_url)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        try:
            with self._lock, self._conn:
                self._conn.execute("PRAGMA journal_mode=WAL;")
                self._conn.execute("PRAGMA foreign_keys=ON;")
                self._conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS leads (
                        lead_id TEXT PRIMARY KEY,
                        source TEXT NOT NULL,
                        status TEXT NOT NULL,
                        owner TEXT NOT NULL,
                        email TEXT,
                        phone TEXT,
                        instagram_handle TEXT,
                        opted_out INTEGER NOT NULL DEFAULT 0,
                        payload_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_leads_email ON leads(email);
                    CREATE INDEX IF NOT EXISTS idx_leads_phone ON leads(phone);
                    CREATE INDEX IF NOT EXISTS idx_leads_ig ON leads(instagram_handle);

                    CREATE TABLE IF NOT EXISTS inbound_events (
                        event_key TEXT PRIMARY KEY,
                        source TEXT NOT NULL,
                        event_id TEXT NOT NULL,
                        lead_id TEXT NOT NULL,
                        outcome_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS activity_events (
                        event_id TEXT PRIMARY KEY,
                        lead_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_activity_lead ON activity_events(lead_id);

                    CREATE TABLE IF NOT EXISTS opt_outs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        lead_id TEXT,
                        email TEXT,
                        phone TEXT,
                        instagram_handle TEXT,
                        reason TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_optouts_email ON opt_outs(email);
                    CREATE INDEX IF NOT EXISTS idx_optouts_phone ON opt_outs(phone);
                    CREATE INDEX IF NOT EXISTS idx_optouts_ig ON opt_outs(instagram_handle);

                    CREATE TABLE IF NOT EXISTS outbox (
                        outbox_id TEXT PRIMARY KEY,
                        idempotency_key TEXT UNIQUE NOT NULL,
                        lead_id TEXT NOT NULL,
                        status TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        next_retry_at TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_outbox_status ON outbox(status);
                    """
                )
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to initialize SQLite schema: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def get_event_outcome(self, source: LeadSource, event_id: str) -> dict[str, Any] | None:
        key = f"{source.value}:{event_id}"
        try:
            with self._lock:
                row = self._conn.execute(
                    "SELECT outcome_json FROM inbound_events WHERE event_key = ?",
                    (key,),
                ).fetchone()
                if not row:
                    return None
                return json.loads(row["outcome_json"])
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to query inbound event: {exc}") from exc

    def save_event_outcome(
        self,
        source: LeadSource,
        event_id: str,
        lead_id: str,
        outcome: dict[str, Any],
    ) -> None:
        key = f"{source.value}:{event_id}"
        now = datetime.now(UTC).isoformat()
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO inbound_events
                    (event_key, source, event_id, lead_id, outcome_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (key, source.value, event_id, lead_id, json.dumps(outcome), now),
                )
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to save inbound event: {exc}") from exc

    def find_by_normalized_contact(
        self,
        email: str | None,
        phone: str | None,
        instagram_handle: str | None,
    ) -> list[LeadRecord]:
        clauses: list[str] = []
        params: list[str] = []
        if email:
            clauses.append("email = ?")
            params.append(email)
        if phone:
            clauses.append("phone = ?")
            params.append(phone)
        if instagram_handle:
            clauses.append("instagram_handle = ?")
            params.append(instagram_handle)
        if not clauses:
            return []
        query = f"SELECT payload_json FROM leads WHERE {' OR '.join(clauses)}"
        try:
            with self._lock:
                rows = self._conn.execute(query, params).fetchall()
                return [LeadRecord.model_validate_json(r["payload_json"]) for r in rows]
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to find matching leads: {exc}") from exc

    def get_lead(self, lead_id: str) -> LeadRecord | None:
        try:
            with self._lock:
                row = self._conn.execute(
                    "SELECT payload_json FROM leads WHERE lead_id = ?",
                    (lead_id,),
                ).fetchone()
                if not row:
                    return None
                return LeadRecord.model_validate_json(row["payload_json"])
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to get lead: {exc}") from exc

    def list_leads(self, status: LeadStatus | None = None, limit: int = 100) -> list[LeadRecord]:
        try:
            with self._lock:
                if status is not None:
                    rows = self._conn.execute(
                        "SELECT payload_json FROM leads WHERE status = ? ORDER BY updated_at DESC LIMIT ?",
                        (status.value, limit),
                    ).fetchall()
                else:
                    rows = self._conn.execute(
                        "SELECT payload_json FROM leads ORDER BY updated_at DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
                return [LeadRecord.model_validate_json(r["payload_json"]) for r in rows]
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to list leads: {exc}") from exc

    def upsert_lead(self, lead: LeadRecord) -> None:
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    """
                    INSERT INTO leads (
                        lead_id, source, status, owner, email, phone,
                        instagram_handle, opted_out, payload_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(lead_id) DO UPDATE SET
                        source = excluded.source,
                        status = excluded.status,
                        owner = excluded.owner,
                        email = excluded.email,
                        phone = excluded.phone,
                        instagram_handle = excluded.instagram_handle,
                        opted_out = excluded.opted_out,
                        payload_json = excluded.payload_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        lead.lead_id,
                        lead.source.value,
                        lead.status.value,
                        lead.owner,
                        lead.canonical.email,
                        lead.canonical.phone,
                        lead.canonical.instagram_handle,
                        1 if lead.opted_out else 0,
                        lead.model_dump_json(),
                        lead.created_at.isoformat(),
                        lead.updated_at.isoformat(),
                    ),
                )
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to upsert lead: {exc}") from exc

    def append_activity(self, event: ActivityEvent) -> None:
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    """
                    INSERT INTO activity_events (
                        event_id, lead_id, event_type, actor, payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.event_id,
                        event.lead_id,
                        event.event_type,
                        event.actor,
                        event.model_dump_json(),
                        event.created_at.isoformat(),
                    ),
                )
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to append activity event: {exc}") from exc

    def list_activities(self, lead_id: str) -> list[ActivityEvent]:
        try:
            with self._lock:
                rows = self._conn.execute(
                    "SELECT payload_json FROM activity_events WHERE lead_id = ? ORDER BY created_at ASC",
                    (lead_id,),
                ).fetchall()
                return [ActivityEvent.model_validate_json(r["payload_json"]) for r in rows]
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to list activities: {exc}") from exc

    def is_opted_out(
        self,
        email: str | None,
        phone: str | None,
        instagram_handle: str | None,
    ) -> bool:
        clauses: list[str] = []
        params: list[str] = []
        if email:
            clauses.append("email = ?")
            params.append(email)
        if phone:
            clauses.append("phone = ?")
            params.append(phone)
        if instagram_handle:
            clauses.append("instagram_handle = ?")
            params.append(instagram_handle)
        if not clauses:
            return False
        query = f"SELECT 1 FROM opt_outs WHERE {' OR '.join(clauses)} LIMIT 1"
        try:
            with self._lock:
                row = self._conn.execute(query, params).fetchone()
                return row is not None
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to check opt-out status: {exc}") from exc

    def record_opt_out(
        self,
        lead_id: str | None,
        email: str | None,
        phone: str | None,
        instagram_handle: str | None,
        reason: str,
    ) -> None:
        now = datetime.now(UTC).isoformat()
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    """
                    INSERT INTO opt_outs (lead_id, email, phone, instagram_handle, reason, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (lead_id, email, phone, instagram_handle, reason, now),
                )
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to record opt-out: {exc}") from exc

    def enqueue_outbox(self, item: OutboxItem) -> OutboxItem:
        try:
            with self._lock, self._conn:
                existing = self._conn.execute(
                    "SELECT payload_json FROM outbox WHERE idempotency_key = ?",
                    (item.idempotency_key,),
                ).fetchone()
                if existing:
                    return OutboxItem.model_validate_json(existing["payload_json"])
                self._conn.execute(
                    """
                    INSERT INTO outbox (
                        outbox_id, idempotency_key, lead_id, status,
                        payload_json, next_retry_at, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.outbox_id,
                        item.idempotency_key,
                        item.lead_id,
                        item.status.value,
                        item.model_dump_json(),
                        item.next_retry_at.isoformat() if item.next_retry_at else None,
                        item.created_at.isoformat(),
                        item.updated_at.isoformat(),
                    ),
                )
                return item
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to enqueue outbox item: {exc}") from exc

    def get_outbox_by_idempotency_key(self, idempotency_key: str) -> OutboxItem | None:
        try:
            with self._lock:
                row = self._conn.execute(
                    "SELECT payload_json FROM outbox WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if not row:
                    return None
                return OutboxItem.model_validate_json(row["payload_json"])
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to fetch outbox item: {exc}") from exc

    def list_pending_outbox(self, limit: int = 50) -> list[OutboxItem]:
        now = datetime.now(UTC).isoformat()
        try:
            with self._lock:
                rows = self._conn.execute(
                    """
                    SELECT payload_json FROM outbox
                    WHERE status IN (?, ?)
                      AND (next_retry_at IS NULL OR next_retry_at <= ?)
                    ORDER BY created_at ASC
                    LIMIT ?
                    """,
                    (OutboxStatus.PENDING.value, OutboxStatus.FAILED.value, now, limit),
                ).fetchall()
                return [OutboxItem.model_validate_json(r["payload_json"]) for r in rows]
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to list pending outbox: {exc}") from exc

    def update_outbox(self, item: OutboxItem) -> None:
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    """
                    UPDATE outbox
                    SET status = ?, payload_json = ?, next_retry_at = ?, updated_at = ?
                    WHERE outbox_id = ?
                    """,
                    (
                        item.status.value,
                        item.model_dump_json(),
                        item.next_retry_at.isoformat() if item.next_retry_at else None,
                        item.updated_at.isoformat(),
                        item.outbox_id,
                    ),
                )
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to update outbox item: {exc}") from exc

    def list_dead_letters(self, limit: int = 50) -> list[OutboxItem]:
        try:
            with self._lock:
                rows = self._conn.execute(
                    "SELECT payload_json FROM outbox WHERE status = ? ORDER BY updated_at DESC LIMIT ?",
                    (OutboxStatus.DEAD_LETTER.value, limit),
                ).fetchall()
                return [OutboxItem.model_validate_json(r["payload_json"]) for r in rows]
        except sqlite3.Error as exc:
            raise PersistenceError(f"Failed to list dead-letter outbox items: {exc}") from exc
