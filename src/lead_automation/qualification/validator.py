"""Schema validation, bounded repair retry, and safe fallback for LLM extraction."""

import json
import re
from dataclasses import dataclass

from pydantic import ValidationError

from lead_automation.domain.models import CanonicalLead, LeadExtraction
from lead_automation.qualification.llm_adapter import (
    LLMAdapter,
    LLMProviderError,
    LLMTimeoutError,
)
from lead_automation.qualification.prompts import (
    build_extraction_user_payload,
    load_prompt_text,
)


@dataclass
class ExtractionOutcome:
    """Result of LLM extraction + schema validation."""

    extraction: LeadExtraction | None
    valid: bool
    attempts: int
    repaired: bool
    error: str | None
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int
    model_name: str
    prompt_variant: str


def _strip_json_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _validate_evidence_rules(extraction: LeadExtraction) -> None:
    """Ensure non-null business facts are backed by evidence."""
    has_business_fact = any(
        [
            extraction.need is not None,
            extraction.budget is not None,
            extraction.timeline is not None,
            extraction.decision_maker is not None,
        ]
    )
    if has_business_fact and not extraction.evidence:
        raise ValueError("Extracted business facts must include supporting evidence.")
    if extraction.budget is not None:
        has_budget_val = (
            extraction.budget.amount_min is not None or extraction.budget.amount_max is not None
        )
        if has_budget_val and not extraction.budget.evidence:
            raise ValueError("Extracted budget amount must include supporting budget.evidence.")


def extract_and_validate(
    canonical: CanonicalLead,
    adapter: LLMAdapter,
    prompt_variant: str = "qualification-v1",
    max_retries: int = 1,
) -> ExtractionOutcome:
    """Run LLM extraction with bounded repair retry and safe fallback."""
    system_prompt = load_prompt_text(prompt_variant)
    user_payload = build_extraction_user_payload(canonical)

    total_latency = 0.0
    total_prompt_tokens = 0
    total_completion_tokens = 0
    model_name = "unknown"
    last_error = ""
    attempts = 0

    current_payload = user_payload
    for attempt in range(max_retries + 1):
        attempts = attempt + 1
        try:
            resp = adapter.complete(
                system_prompt=system_prompt,
                user_payload=current_payload,
                prompt_variant=prompt_variant,
            )
            total_latency += resp.latency_ms
            total_prompt_tokens += resp.prompt_tokens
            total_completion_tokens += resp.completion_tokens
            model_name = resp.model_name
        except LLMTimeoutError as exc:
            return ExtractionOutcome(
                extraction=None,
                valid=False,
                attempts=attempts,
                repaired=False,
                error=f"llm_timeout: {exc}",
                latency_ms=total_latency,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                model_name=model_name,
                prompt_variant=prompt_variant,
            )
        except LLMProviderError as exc:
            return ExtractionOutcome(
                extraction=None,
                valid=False,
                attempts=attempts,
                repaired=False,
                error=f"llm_provider_error: {exc}",
                latency_ms=total_latency,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                model_name=model_name,
                prompt_variant=prompt_variant,
            )

        try:
            cleaned = _strip_json_fences(resp.raw_text)
            parsed = json.loads(cleaned)
            extraction = LeadExtraction.model_validate(parsed)
            _validate_evidence_rules(extraction)
            return ExtractionOutcome(
                extraction=extraction,
                valid=True,
                attempts=attempts,
                repaired=attempt > 0,
                error=None,
                latency_ms=total_latency,
                prompt_tokens=total_prompt_tokens,
                completion_tokens=total_completion_tokens,
                model_name=model_name,
                prompt_variant=prompt_variant,
            )
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_error = str(exc)
            if attempt < max_retries:
                repair_request = {
                    "repair_instruction": (
                        "Your previous JSON output failed schema/evidence validation. "
                        "Return ONLY valid JSON matching LeadExtraction schema."
                    ),
                    "validation_error": last_error[:400],
                    "original_payload": json.loads(user_payload),
                }
                current_payload = json.dumps(repair_request, ensure_ascii=False)

    return ExtractionOutcome(
        extraction=None,
        valid=False,
        attempts=attempts,
        repaired=False,
        error=f"validation_failed: {last_error}",
        latency_ms=total_latency,
        prompt_tokens=total_prompt_tokens,
        completion_tokens=total_completion_tokens,
        model_name=model_name,
        prompt_variant=prompt_variant,
    )
