"""Domain layer exports."""

from lead_automation.domain.enums import (
    LeadClassification,
    LeadSource,
    LeadStatus,
    OutboxStatus,
    RouteAction,
)
from lead_automation.domain.models import (
    ActivityEvent,
    BudgetExtraction,
    CanonicalLead,
    LeadExtraction,
    LeadRecord,
    OutboxItem,
    PolicyPrecheckResult,
    ScoreBreakdown,
    ScoreResult,
)
from lead_automation.domain.state_machine import (
    ALLOWED_TRANSITIONS,
    InvalidStateTransitionError,
    can_transition,
    transition_status,
)

__all__ = [
    "ALLOWED_TRANSITIONS",
    "ActivityEvent",
    "BudgetExtraction",
    "CanonicalLead",
    "InvalidStateTransitionError",
    "LeadClassification",
    "LeadExtraction",
    "LeadRecord",
    "LeadSource",
    "LeadStatus",
    "OutboxItem",
    "OutboxStatus",
    "PolicyPrecheckResult",
    "RouteAction",
    "ScoreBreakdown",
    "ScoreResult",
    "can_transition",
    "transition_status",
]
