"""Deterministic lead status state machine."""

from lead_automation.domain.enums import LeadStatus


class InvalidStateTransitionError(ValueError):
    """Raised when an illegal lead status transition is attempted."""


ALLOWED_TRANSITIONS: dict[LeadStatus, set[LeadStatus]] = {
    LeadStatus.NEW: {
        LeadStatus.QUALIFYING,
        LeadStatus.HANDED_OVER,
        LeadStatus.OPTED_OUT,
        LeadStatus.CLOSED,
    },
    LeadStatus.QUALIFYING: {
        LeadStatus.SCORED,
        LeadStatus.HANDED_OVER,
        LeadStatus.OPTED_OUT,
        LeadStatus.CLOSED,
    },
    LeadStatus.SCORED: {
        LeadStatus.FOLLOW_UP_SENT,
        LeadStatus.HANDED_OVER,
        LeadStatus.OPTED_OUT,
        LeadStatus.CLOSED,
    },
    LeadStatus.FOLLOW_UP_SENT: {
        LeadStatus.QUALIFYING,
        LeadStatus.HANDED_OVER,
        LeadStatus.OPTED_OUT,
        LeadStatus.CLOSED,
    },
    LeadStatus.HANDED_OVER: {
        LeadStatus.CLOSED,
        LeadStatus.OPTED_OUT,
    },
    LeadStatus.CLOSED: {
        LeadStatus.OPTED_OUT,
    },
    LeadStatus.OPTED_OUT: set(),
}


def can_transition(current: LeadStatus, target: LeadStatus) -> bool:
    """Return True if transitioning from current to target is permitted."""
    if current == target:
        return True
    return target in ALLOWED_TRANSITIONS.get(current, set())


def transition_status(current: LeadStatus, target: LeadStatus) -> LeadStatus:
    """Validate and return target status, or raise InvalidStateTransitionError."""
    if not can_transition(current, target):
        raise InvalidStateTransitionError(
            f"Invalid lead status transition: '{current.value}' -> '{target.value}'"
        )
    return target
