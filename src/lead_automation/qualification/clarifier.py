"""Clarification question generator for missing critical qualification fields."""

from lead_automation.domain.models import LeadExtraction

_CLARIFICATION_TEMPLATES: dict[str, str] = {
    "need": "Could you share a bit more about the specific workflow or problem you are looking to automate?",
    "budget": "Do you have an approximate budget range allocated for this project?",
    "timeline": "What is your target timeline for getting started or launching?",
    "decision_maker": "Will you be the primary decision-maker for this project, or will others be involved in the approval?",
}

_PRIORITY_ORDER = ("need", "budget", "timeline", "decision_maker")


def generate_clarification_questions(
    extraction: LeadExtraction,
    max_questions: int = 2,
) -> list[str]:
    """Generate at most `max_questions` (default 2) concise, non-leading questions."""
    if max_questions <= 0:
        return []

    missing_set = set(extraction.missing_critical_fields)
    if extraction.need is None:
        missing_set.add("need")
    if extraction.budget is None:
        missing_set.add("budget")
    if extraction.timeline is None:
        missing_set.add("timeline")
    if extraction.decision_maker is None:
        missing_set.add("decision_maker")

    questions: list[str] = []
    for field in _PRIORITY_ORDER:
        if field in missing_set and field in _CLARIFICATION_TEMPLATES:
            questions.append(_CLARIFICATION_TEMPLATES[field])
        if len(questions) >= max_questions:
            break
    return questions
