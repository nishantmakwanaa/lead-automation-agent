"""Persistence layer exports."""

from lead_automation.persistence.repository import LeadRepository, PersistenceError
from lead_automation.persistence.sqlite_repo import SQLiteLeadRepository
from lead_automation.persistence.supabase_repo import SupabaseLeadRepository

__all__ = [
    "LeadRepository",
    "PersistenceError",
    "SQLiteLeadRepository",
    "SupabaseLeadRepository",
]
