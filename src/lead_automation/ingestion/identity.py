"""Cross-source identity resolution and conservative duplicate detection."""

from pydantic import BaseModel

from lead_automation.domain.models import CanonicalLead, LeadRecord
from lead_automation.persistence.repository import LeadRepository


class IdentityResolution(BaseModel):
    """Outcome of matching an inbound canonical lead against existing CRM records."""

    lead_id: str
    matched_existing: bool = False
    ambiguous: bool = False
    existing_lead: LeadRecord | None = None
    reason: str = "new_lead"


def resolve_identity(canonical: CanonicalLead, repo: LeadRepository) -> IdentityResolution:
    """Resolve whether the inbound lead matches an existing lead or is ambiguous.

    Rules:
    - Match on normalized email, normalized phone, or normalized instagram_handle.
    - Multiple distinct candidate leads -> ambiguous (send to human review, do not merge).
    - Single candidate lead with conflicting non-null email/phone -> ambiguous.
    - Single clean match -> merge onto existing lead_id.
    """
    candidates = repo.find_by_normalized_contact(
        email=canonical.email,
        phone=canonical.phone,
        instagram_handle=canonical.instagram_handle,
    )
    if not candidates:
        return IdentityResolution(
            lead_id=canonical.lead_id,
            matched_existing=False,
            ambiguous=False,
            reason="no_existing_match",
        )

    if len(candidates) > 1:
        return IdentityResolution(
            lead_id=canonical.lead_id,
            matched_existing=False,
            ambiguous=True,
            reason=f"multiple_candidate_leads_matched ({len(candidates)})",
        )

    existing = candidates[0]
    existing_email = existing.canonical.email
    existing_phone = existing.canonical.phone

    email_conflict = (
        canonical.email is not None
        and existing_email is not None
        and canonical.email != existing_email
    )
    phone_conflict = (
        canonical.phone is not None
        and existing_phone is not None
        and canonical.phone != existing_phone
    )
    if email_conflict or phone_conflict:
        return IdentityResolution(
            lead_id=canonical.lead_id,
            matched_existing=False,
            ambiguous=True,
            reason="conflicting_contact_identifiers",
        )

    return IdentityResolution(
        lead_id=existing.lead_id,
        matched_existing=True,
        ambiguous=False,
        existing_lead=existing,
        reason="exact_contact_match",
    )
