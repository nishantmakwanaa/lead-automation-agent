"""Unit tests for LLM extraction, malformed JSON repair, timeouts, and clarification."""

import json

from lead_automation.domain.enums import LeadSource
from lead_automation.domain.models import CanonicalLead, LeadExtraction
from lead_automation.qualification.clarifier import generate_clarification_questions
from lead_automation.qualification.llm_adapter import (
    LLMAdapter,
    LLMResponse,
    LLMTimeoutError,
)
from lead_automation.qualification.validator import extract_and_validate


class _RepairOnceAdapter(LLMAdapter):
    def __init__(self) -> None:
        self.calls = 0

    def complete(self, system_prompt: str, user_payload: str, prompt_variant: str) -> LLMResponse:
        self.calls += 1
        if self.calls == 1:
            return LLMResponse(raw_text="{malformed json", model_name="test-model")
        valid = {
            "need": "CRM automation",
            "budget": None,
            "timeline": "next month",
            "decision_maker": True,
            "company": "Acme",
            "location": None,
            "name": "Sam",
            "email": "sam@acme.example",
            "phone": None,
            "missing_critical_fields": ["budget"],
            "confidence": 0.78,
            "evidence": ["need: 'CRM automation'", "timeline: 'next month'"],
        }
        return LLMResponse(raw_text=json.dumps(valid), model_name="test-model")


class _AlwaysBrokenAdapter(LLMAdapter):
    def complete(self, system_prompt: str, user_payload: str, prompt_variant: str) -> LLMResponse:
        return LLMResponse(raw_text="not json at all", model_name="test-model")


class _TimeoutAdapter(LLMAdapter):
    def complete(self, system_prompt: str, user_payload: str, prompt_variant: str) -> LLMResponse:
        raise LLMTimeoutError("Simulated timeout")


def _sample_lead() -> CanonicalLead:
    return CanonicalLead(
        lead_id="lead_test1",
        source=LeadSource.WEBSITE,
        event_id="evt_test1",
        name="Sam",
        email="sam@acme.example",
        raw_message="We need CRM automation next month. I am the founder.",
    )


def test_malformed_json_repaired_within_one_retry() -> None:
    adapter = _RepairOnceAdapter()
    outcome = extract_and_validate(_sample_lead(), adapter, max_retries=1)
    assert outcome.valid is True
    assert outcome.repaired is True
    assert outcome.attempts == 2
    assert outcome.extraction is not None
    assert outcome.extraction.need == "CRM automation"


def test_malformed_json_exhausts_retries_safely() -> None:
    outcome = extract_and_validate(_sample_lead(), _AlwaysBrokenAdapter(), max_retries=1)
    assert outcome.valid is False
    assert outcome.extraction is None
    assert outcome.attempts == 2
    assert outcome.error is not None and "validation_failed" in outcome.error


def test_llm_timeout_returns_safe_fallback() -> None:
    outcome = extract_and_validate(_sample_lead(), _TimeoutAdapter(), max_retries=1)
    assert outcome.valid is False
    assert outcome.extraction is None
    assert outcome.error is not None and "llm_timeout" in outcome.error


def test_clarification_questions_capped_at_two() -> None:
    extraction = LeadExtraction(
        need=None,
        budget=None,
        timeline=None,
        decision_maker=None,
        missing_critical_fields=["need", "budget", "timeline", "decision_maker"],
        confidence=0.3,
        evidence=[],
    )
    questions = generate_clarification_questions(extraction, max_questions=2)
    assert len(questions) == 2
