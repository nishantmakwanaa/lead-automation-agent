"""Unit tests for deterministic scoring rubric and lead status state machine."""

import pytest

from lead_automation.domain.enums import LeadClassification, LeadSource, LeadStatus
from lead_automation.domain.models import (
    BudgetExtraction,
    CanonicalLead,
    LeadExtraction,
    PolicyPrecheckResult,
)
from lead_automation.domain.state_machine import (
    InvalidStateTransitionError,
    transition_status,
)
from lead_automation.scoring.rubric import score_lead


def _lead(msg: str) -> CanonicalLead:
    return CanonicalLead(
        lead_id="lead_score1",
        source=LeadSource.WEBSITE,
        event_id="evt_score1",
        email="buyer@company.example",
        company="Company Inc",
        location="London",
        raw_message=msg,
    )


def test_hot_lead_scoring() -> None:
    ext = LeadExtraction(
        need="AI lead qualification workflow automation",
        budget=BudgetExtraction(amount_min=10000, amount_max=10000, currency="USD", evidence="$10,000"),
        timeline="next month",
        decision_maker=True,
        company="Company Inc",
        location="London",
        confidence=0.92,
        evidence=["need", "budget", "timeline", "authority"],
    )
    res = score_lead(_lead("Need AI lead qualification workflow automation, $10,000, next month, founder"), PolicyPrecheckResult(), ext)
    assert res.classification == LeadClassification.HOT
    assert res.score >= 75


def test_missing_fields_scored_conservatively_as_warm_or_cold() -> None:
    ext = LeadExtraction(
        need="CRM automation",
        budget=None,
        timeline=None,
        decision_maker=None,
        missing_critical_fields=["budget", "timeline", "decision_maker"],
        confidence=0.55,
        evidence=["CRM automation"],
    )
    res = score_lead(_lead("Exploring CRM automation for our team."), PolicyPrecheckResult(), ext)
    assert res.classification in (LeadClassification.WARM, LeadClassification.COLD)
    assert res.breakdown.budget_points == 0
    assert res.breakdown.timeline_points == 0
    assert res.breakdown.authority_points == 0


def test_overrides_take_priority_over_scoring() -> None:
    ext = LeadExtraction(
        need="AI automation",
        budget=BudgetExtraction(amount_min=50000, amount_max=50000, currency="USD", evidence="$50k"),
        timeline="this week",
        decision_maker=True,
        confidence=0.95,
        evidence=["all"],
    )
    opt_out_res = score_lead(_lead("unsubscribe"), PolicyPrecheckResult(opted_out=True, triggers=["inbound_opt_out_request"]), ext)
    assert opt_out_res.classification == LeadClassification.OPTED_OUT
    assert opt_out_res.score == 0

    hr_res = score_lead(_lead("speak to a human"), PolicyPrecheckResult(human_review_required=True, triggers=["explicit_human_request"]), ext)
    assert hr_res.classification == LeadClassification.HUMAN_REVIEW


def test_state_machine_enforces_valid_transitions() -> None:
    assert transition_status(LeadStatus.NEW, LeadStatus.QUALIFYING) == LeadStatus.QUALIFYING
    assert transition_status(LeadStatus.QUALIFYING, LeadStatus.SCORED) == LeadStatus.SCORED
    assert transition_status(LeadStatus.SCORED, LeadStatus.FOLLOW_UP_SENT) == LeadStatus.FOLLOW_UP_SENT

    with pytest.raises(InvalidStateTransitionError):
        transition_status(LeadStatus.NEW, LeadStatus.FOLLOW_UP_SENT)

    with pytest.raises(InvalidStateTransitionError):
        transition_status(LeadStatus.OPTED_OUT, LeadStatus.SCORED)
