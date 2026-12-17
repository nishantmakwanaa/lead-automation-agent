"""Deterministic lead routing and approved message template generation."""

from typing import Any

from lead_automation.domain.enums import LeadClassification, RouteAction
from lead_automation.domain.models import CanonicalLead, ScoreResult


def select_route(score_result: ScoreResult, canonical: CanonicalLead) -> RouteAction:
    """Select deterministic route action from ScoreResult and consent."""
    cls = score_result.classification
    if cls == LeadClassification.OPTED_OUT:
        return RouteAction.SUPPRESS_OPT_OUT
    if cls == LeadClassification.HUMAN_REVIEW:
        return RouteAction.HUMAN_HANDOVER
    if cls == LeadClassification.HOT:
        return RouteAction.CONSULTATION_BOOKING
    if cls == LeadClassification.WARM:
        return RouteAction.PERSONALIZED_FOLLOW_UP
    if not canonical.consent_marketing:
        return RouteAction.SUPPRESS_OPT_OUT
    return RouteAction.NURTURE_PARK


def build_outbound_payload(
    route_action: RouteAction,
    canonical: CanonicalLead,
    clarification_questions: list[str],
    score_result: ScoreResult,
) -> dict[str, Any]:
    """Build constrained, template-based outbound payload without inventing facts."""
    greeting_name = canonical.name or "there"
    channel = canonical.preferred_channel or "email"

    if route_action == RouteAction.SUPPRESS_OPT_OUT:
        return {
            "channel": channel,
            "suppressed": True,
            "reason": score_result.reason,
        }

    if route_action == RouteAction.HUMAN_HANDOVER:
        return {
            "channel": "internal_review_queue",
            "queue": "human_review",
            "lead_id": canonical.lead_id,
            "reason": score_result.reason,
            "signals": score_result.supporting_signals,
        }

    if route_action == RouteAction.CONSULTATION_BOOKING:
        message = (
            f"Hi {greeting_name}, thank you for reaching out with your workflow automation enquiry. "
            "We would be glad to arrange a consultation call with our team to review your requirements. "
            "Please share a couple of times that work for you so we can confirm availability."
        )
        return {
            "channel": channel,
            "template_id": "hot_consultation_v1",
            "booking_mode": "mock_consultation_request",
            "availability_claimed": False,
            "message": message,
        }

    if route_action == RouteAction.PERSONALIZED_FOLLOW_UP:
        questions_block = ""
        if clarification_questions:
            formatted = " ".join(clarification_questions[:2])
            questions_block = f" To help us prepare the right next steps: {formatted}"
        message = (
            f"Hi {greeting_name}, thank you for your message.{questions_block} "
            "Once we have those details, we can recommend the most suitable next step."
        )
        return {
            "channel": channel,
            "template_id": "warm_followup_v1",
            "clarification_questions": clarification_questions[:2],
            "message": message,
        }

    # RouteAction.NURTURE_PARK
    message = (
        f"Hi {greeting_name}, thank you for getting in touch. "
        "We have logged your enquiry and will keep you updated with helpful resources "
        "when you are ready to explore automation."
    )
    return {
        "channel": channel,
        "template_id": "cold_nurture_v1",
        "message": message,
    }
