"""Domain enumerations for lead lifecycle, classification, and routing."""

from enum import StrEnum


class LeadSource(StrEnum):
    WEBSITE = "website"
    INSTAGRAM = "instagram"


class LeadStatus(StrEnum):
    NEW = "New"
    QUALIFYING = "Qualifying"
    SCORED = "Scored"
    FOLLOW_UP_SENT = "Follow-up Sent"
    HANDED_OVER = "Handed Over"
    CLOSED = "Closed"
    OPTED_OUT = "Opted-out"


class LeadClassification(StrEnum):
    HOT = "Hot"
    WARM = "Warm"
    COLD = "Cold"
    HUMAN_REVIEW = "Human Review"
    OPTED_OUT = "Opted-out"


class RouteAction(StrEnum):
    CONSULTATION_BOOKING = "consultation_booking"
    PERSONALIZED_FOLLOW_UP = "personalized_follow_up"
    NURTURE_PARK = "nurture_park"
    HUMAN_HANDOVER = "human_handover"
    SUPPRESS_OPT_OUT = "suppress_opt_out"


class OutboxStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"
    SUPPRESSED = "suppressed"
