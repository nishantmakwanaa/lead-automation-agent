"""Deterministic lead scoring rubric implementing docs/SCORING_RUBRIC.md."""

import re

from lead_automation.domain.enums import LeadClassification
from lead_automation.domain.models import (
    CanonicalLead,
    LeadExtraction,
    PolicyPrecheckResult,
    ScoreBreakdown,
    ScoreResult,
)

_CURRENCY_TO_USD = {
    "USD": 1.0,
    "EUR": 1.08,
    "GBP": 1.27,
    "AED": 0.27,
    "INR": 0.012,
}

_NEAR_TERM_RE = re.compile(
    r"\b(asap|immediately|this week|next week|this month|next month|"
    r"within \d+ (?:days?|weeks?)|within 1 month|within 30 days|q[1-4]|end of month)\b",
    re.IGNORECASE,
)
_MID_TERM_RE = re.compile(
    r"\b(next quarter|within \d+ months?|in [234] months?|end of quarter)\b",
    re.IGNORECASE,
)
_LONG_TERM_RE = re.compile(
    r"\b(in 6 months|next year|end of year|eventually|someday|later)\b",
    re.IGNORECASE,
)

_NO_NEED_RE = re.compile(
    r"\b(no current need|not looking|just browsing|no budget|not interested|"
    r"wrong number|unsubscribe|spam)\b",
    re.IGNORECASE,
)

_RELEVANT_NEED_RE = re.compile(
    r"\b(automation|automate|workflow|ai|agent|crm|lead|chatbot|voice|whatsapp|"
    r"integration|pipeline|qualification|booking|support|analytics)\b",
    re.IGNORECASE,
)


def _score_need(extraction: LeadExtraction, raw_message: str) -> tuple[int, list[str]]:
    if _NO_NEED_RE.search(raw_message):
        return 0, []
    if not extraction.need:
        return 0, []
    need_lower = extraction.need.lower()
    if _RELEVANT_NEED_RE.search(need_lower):
        pts = 25 if len(extraction.need.strip()) >= 18 else 18
        return pts, [f"need:{pts}"]
    return 10, ["need:10(general)"]


def _score_budget(extraction: LeadExtraction) -> tuple[int, list[str]]:
    if not extraction.budget:
        return 0, []
    amt = extraction.budget.amount_max or extraction.budget.amount_min
    if amt is None or amt <= 0:
        return 0, []
    cur = (extraction.budget.currency or "USD").upper()
    usd_equiv = amt * _CURRENCY_TO_USD.get(cur, 1.0)
    if usd_equiv >= 5000:
        return 20, [f"budget:20({cur} {amt:g})"]
    if usd_equiv >= 1500:
        return 14, [f"budget:14({cur} {amt:g})"]
    return 8, [f"budget:8({cur} {amt:g})"]


def _score_timeline(extraction: LeadExtraction) -> tuple[int, list[str]]:
    if not extraction.timeline:
        return 0, []
    tl = extraction.timeline.strip()
    if _NEAR_TERM_RE.search(tl):
        return 15, [f"timeline:15({tl})"]
    if _MID_TERM_RE.search(tl):
        return 10, [f"timeline:10({tl})"]
    if _LONG_TERM_RE.search(tl):
        return 5, [f"timeline:5({tl})"]
    return 4, [f"timeline:4({tl})"]


def _score_authority(extraction: LeadExtraction) -> tuple[int, list[str]]:
    if extraction.decision_maker is True:
        return 15, ["authority:15(decision_maker)"]
    if extraction.decision_maker is False:
        return 4, ["authority:4(non_decision_maker)"]
    return 0, []


def _score_fit(canonical: CanonicalLead, extraction: LeadExtraction) -> tuple[int, list[str]]:
    pts = 0
    signals: list[str] = []
    if extraction.company or canonical.company:
        pts += 6
        signals.append("company_present")
    if extraction.location or canonical.location:
        pts += 4
        signals.append("location_present")
    if extraction.need and _RELEVANT_NEED_RE.search(extraction.need):
        pts += 5
        signals.append("use_case_fit")
    return min(15, pts), signals


def _score_engagement(canonical: CanonicalLead, extraction: LeadExtraction) -> tuple[int, list[str]]:
    pts = 0
    signals: list[str] = []
    if canonical.email or canonical.phone or extraction.email or extraction.phone:
        pts += 4
        signals.append("contactable")
    msg = canonical.raw_message.strip()
    if len(msg) >= 40 and not _NO_NEED_RE.search(msg):
        pts += 6
        signals.append("detailed_engagement")
    elif len(msg) >= 20 and not _NO_NEED_RE.search(msg):
        pts += 3
        signals.append("moderate_engagement")
    return min(10, pts), signals


def score_lead(
    canonical: CanonicalLead,
    precheck: PolicyPrecheckResult,
    extraction: LeadExtraction | None,
    ambiguous_identity: bool = False,
    rubric_version: str = "v1",
) -> ScoreResult:
    """Compute deterministic lead score and classification per docs/SCORING_RUBRIC.md."""
    empty_breakdown = ScoreBreakdown()

    if precheck.opted_out:
        return ScoreResult(
            score=0,
            classification=LeadClassification.OPTED_OUT,
            breakdown=empty_breakdown,
            reason=f"Opt-out override: {precheck.reason}",
            confidence=1.0,
            supporting_signals=precheck.triggers,
            rubric_version=rubric_version,
        )

    if precheck.human_review_required or ambiguous_identity:
        reasons = list(precheck.triggers)
        if ambiguous_identity:
            reasons.append("ambiguous_identity")
        return ScoreResult(
            score=0,
            classification=LeadClassification.HUMAN_REVIEW,
            breakdown=empty_breakdown,
            reason=f"Human review override: {', '.join(reasons)}",
            confidence=1.0,
            supporting_signals=reasons,
            rubric_version=rubric_version,
        )

    if extraction is None:
        return ScoreResult(
            score=0,
            classification=LeadClassification.HUMAN_REVIEW,
            breakdown=empty_breakdown,
            reason="Extraction failed or timed out; routed to human review.",
            confidence=0.0,
            supporting_signals=["extraction_unavailable"],
            rubric_version=rubric_version,
        )

    need_pts, need_sig = _score_need(extraction, canonical.raw_message)
    budget_pts, budget_sig = _score_budget(extraction)
    timeline_pts, timeline_sig = _score_timeline(extraction)
    authority_pts, authority_sig = _score_authority(extraction)
    fit_pts, fit_sig = _score_fit(canonical, extraction)
    engagement_pts, engagement_sig = _score_engagement(canonical, extraction)

    breakdown = ScoreBreakdown(
        need_points=need_pts,
        budget_points=budget_pts,
        timeline_points=timeline_pts,
        authority_points=authority_pts,
        fit_points=fit_pts,
        engagement_points=engagement_pts,
    )
    total = breakdown.total
    signals = need_sig + budget_sig + timeline_sig + authority_sig + fit_sig + engagement_sig
    if precheck.injection_detected:
        signals.append("prompt_injection_ignored")

    # Calibrated confidence combining LLM evidence confidence and deterministic signal count
    confidence = round(min(1.0, max(0.0, extraction.confidence)), 2)

    # Conservative rule: Hot requires explicit budget evidence (missing budget -> at most Warm)
    has_budget = breakdown.budget_points > 0

    if confidence < 0.35 and total >= 25 and not _NO_NEED_RE.search(canonical.raw_message):
        classification = LeadClassification.HUMAN_REVIEW
        reason = f"Low extraction confidence ({confidence:.2f}); routed to human review."
    elif total >= 75 and confidence >= 0.70 and extraction.need is not None and has_budget:
        classification = LeadClassification.HOT
        reason = f"Hot lead ({total}/100, confidence {confidence:.2f}) with strong fit and readiness."
    elif total >= 40:
        classification = LeadClassification.WARM
        reason = f"Warm lead ({total}/100, confidence {confidence:.2f}); partial fit or missing details."
    else:
        classification = LeadClassification.COLD
        reason = f"Cold lead ({total}/100, confidence {confidence:.2f}); weak fit or no current need."

    return ScoreResult(
        score=total,
        classification=classification,
        breakdown=breakdown,
        reason=reason,
        confidence=confidence,
        supporting_signals=signals,
        rubric_version=rubric_version,
    )
