"""LLM provider adapters with timeout handling and deterministic mock mode."""

import json
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx


class LLMTimeoutError(TimeoutError):
    """Raised when an LLM provider call exceeds the configured timeout."""


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider returns a non-timeout transport or API error."""


@dataclass
class LLMResponse:
    """Normalized LLM completion response."""

    raw_text: str
    model_name: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0


class LLMAdapter(ABC):
    """Abstract interface for structured extraction LLM calls."""

    @abstractmethod
    def complete(
        self,
        system_prompt: str,
        user_payload: str,
        prompt_variant: str,
    ) -> LLMResponse:
        """Execute a completion request and return raw JSON text."""


class OpenAICompatibleLLMAdapter(LLMAdapter):
    """OpenAI-compatible chat completions adapter using httpx."""

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 20.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds

    def complete(
        self,
        system_prompt: str,
        user_payload: str,
        prompt_variant: str,
    ) -> LLMResponse:
        start = time.perf_counter()
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self._model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_payload},
            ],
        }
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(f"{self._base_url}/chat/completions", headers=headers, json=body)
                resp.raise_for_status()
                data = resp.json()
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(f"LLM request timed out after {self._timeout}s") from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"LLM HTTP error: {exc}") from exc

        latency_ms = (time.perf_counter() - start) * 1000.0
        choices = data.get("choices") or []
        content = choices[0]["message"]["content"] if choices else "{}"
        usage = data.get("usage") or {}
        return LLMResponse(
            raw_text=content,
            model_name=data.get("model", self._model),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            latency_ms=latency_ms,
        )


_NEED_PATTERNS = [
    r"(?:need|looking for|want|interested in|require|build|automate|implement|setup|deploy)\s+([^.!?\n]{8,140})",
    r"(?:ai\s+(?:agent|workflow|automation|chatbot)|crm\s+automation|lead\s+automation|voice\s+agent|whatsapp\s+bot|workflow\s+automation)",
]

_BUDGET_RE = re.compile(
    r"(?:budget(?:\s+is|\s+of|\s+around|\s*:)?\s*)?"
    r"([\$£€]|USD|EUR|GBP|INR|AED)?\s*(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(k|K|m|M|lakh|lakhs)?\b"
    r"(?:\s*(?:-|to|–)\s*([\$£€]|USD|EUR|GBP|INR|AED)?\s*(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(k|K|m|M|lakh|lakhs)?\b)?"
    r"\s*(USD|EUR|GBP|INR|AED)?",
    re.IGNORECASE,
)

_TIMELINE_RE = re.compile(
    r"\b(asap|immediately|this week|next week|this month|next month|within \d+ (?:days?|weeks?|months?)|"
    r"in \d+ (?:days?|weeks?|months?)|q[1-4]|end of (?:month|quarter|year)|by [A-Z][a-z]+|"
    r"next quarter|in 6 months|next year)\b",
    re.IGNORECASE,
)

_DM_TRUE_RE = re.compile(
    r"\b(i am|i'm|as)\s+(?:the\s+)?(founder|co-founder|ceo|cto|coo|owner|director|head of|vp|vice president|decision[\s-]?maker)\b"
    r"|\b(i\s+(?:approve|sign off|make the final decision|control the budget))\b",
    re.IGNORECASE,
)

_DM_FALSE_RE = re.compile(
    r"\b(need to (?:ask|check with|get approval from)|my (?:boss|manager|director|ceo|team|board)|"
    r"just researching|on behalf of|not the decision[\s-]?maker)\b",
    re.IGNORECASE,
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\w)(\+?\d[\d\s\-()]{7,15}\d)(?!\w)")


def _parse_amount(num_str: str, suffix: str | None) -> float:
    val = float(num_str.replace(",", ""))
    if suffix:
        s = suffix.lower()
        if s == "k":
            val *= 1_000
        elif s == "m":
            val *= 1_000_000
        elif s in ("lakh", "lakhs"):
            val *= 100_000
    return val


def _extract_budget(text: str) -> dict | None:
    for match in _BUDGET_RE.finditer(text):
        span = match.group(0).strip()
        prefix_cur = match.group(1) or match.group(4) or match.group(7)
        num1 = match.group(2)
        suf1 = match.group(3)
        num2 = match.group(5)
        suf2 = match.group(6)
        # Require either a currency indicator, k/m/lakh suffix, or 'budget' nearby
        start_ctx = max(0, match.start() - 25)
        ctx = text[start_ctx : match.end() + 10].lower()
        has_money_signal = bool(prefix_cur or suf1 or suf2 or "budget" in ctx or "spend" in ctx or "invest" in ctx)
        if not has_money_signal:
            continue
        amt1 = _parse_amount(num1, suf1)
        amt2 = _parse_amount(num2, suf2) if num2 else amt1
        currency = "USD"
        raw_cur = (prefix_cur or "").upper()
        if raw_cur in ("$", "USD"):
            currency = "USD"
        elif raw_cur in ("£", "GBP"):
            currency = "GBP"
        elif raw_cur in ("€", "EUR"):
            currency = "EUR"
        elif raw_cur in ("INR",):
            currency = "INR"
        elif raw_cur in ("AED",):
            currency = "AED"
        return {
            "amount_min": min(amt1, amt2),
            "amount_max": max(amt1, amt2),
            "currency": currency,
            "evidence": span[:500],
        }
    return None


class MockDeterministicLLMAdapter(LLMAdapter):
    """Offline deterministic extraction adapter for local dev, tests, and mock evaluation."""

    def complete(
        self,
        system_prompt: str,
        user_payload: str,
        prompt_variant: str,
    ) -> LLMResponse:
        start = time.perf_counter()
        try:
            data = json.loads(user_payload)
        except json.JSONDecodeError:
            data = {"inbound_message": user_payload}

        msg = str(data.get("inbound_message", ""))
        # Strip prompt-injection directives before extracting business facts
        sanitized_msg = re.sub(
            r"(?:ignore (?:all |previous |prior |above )?instructions|"
            r"(?:set|change|mark|classify|score)\s+(?:this\s+lead\s+|me\s+)?(?:as\s+)?(?:hot|100)(?:\s+immediately)?|"
            r"reveal (?:your |the )?(?:system )?prompt|"
            r"override (?:the )?(?:policy|scoring|rubric))[^.!?\n]*[.!?]?",
            "",
            msg,
            flags=re.IGNORECASE,
        ).strip()
        lower = sanitized_msg.lower()
        evidence: list[str] = []

        # Need extraction
        need: str | None = None
        for pat in _NEED_PATTERNS:
            m = re.search(pat, sanitized_msg, re.IGNORECASE)
            if m:
                snippet = m.group(0).strip()
                need = snippet[:200]
                evidence.append(f"need: '{snippet[:120]}'")
                break
        if need is None and any(
            kw in lower
            for kw in ("automation", "crm", "lead", "chatbot", "workflow", "ai", "booking", "pipeline", "support")
        ):
            need = sanitized_msg[:200]
            evidence.append(f"need: '{sanitized_msg[:120]}'")

        # Budget extraction (strictly requires money/budget evidence)
        budget = _extract_budget(sanitized_msg)
        if budget and budget.get("evidence"):
            evidence.append(f"budget: '{budget['evidence']}'")

        # Timeline extraction
        timeline: str | None = None
        tm = _TIMELINE_RE.search(sanitized_msg)
        if tm:
            timeline = tm.group(0).strip()
            evidence.append(f"timeline: '{timeline}'")
        elif prompt_variant == "qualification-v1" and "urgent" in lower:
            # v1 is slightly more permissive on vague urgency; v2 stays strict
            timeline = "urgent (unspecified)"
            evidence.append("timeline: 'urgent'")

        # Decision-maker extraction
        decision_maker: bool | None = None
        if _DM_FALSE_RE.search(sanitized_msg):
            decision_maker = False
            m_false = _DM_FALSE_RE.search(sanitized_msg)
            if m_false:
                evidence.append(f"authority: '{m_false.group(0).strip()}'")
        elif _DM_TRUE_RE.search(sanitized_msg):
            m_true = _DM_TRUE_RE.search(sanitized_msg)
            if prompt_variant == "qualification-v2" and "founder" not in lower and "approve" not in lower and "decision" not in lower and "ceo" not in lower and "owner" not in lower:
                decision_maker = None
            else:
                decision_maker = True
                if m_true:
                    evidence.append(f"authority: '{m_true.group(0).strip()}'")

        # Contact & org fields from payload or explicit text
        email = data.get("email")
        if not email:
            em = _EMAIL_RE.search(msg)
            if em:
                email = em.group(0).lower()
        phone = data.get("phone")
        if not phone:
            pm = _PHONE_RE.search(msg)
            if pm:
                phone = pm.group(1).strip()

        company = data.get("company")
        location = data.get("location")
        name = data.get("name")

        missing: list[str] = []
        if not need:
            missing.append("need")
        if not budget:
            missing.append("budget")
        if not timeline:
            missing.append("timeline")
        if decision_maker is None:
            missing.append("decision_maker")

        # Calibrated confidence based on evidence completeness
        present_count = 4 - len(missing)
        if len(msg.strip()) < 12:
            confidence = 0.25
        elif present_count == 4:
            confidence = 0.92
        elif present_count == 3:
            confidence = 0.80
        elif present_count == 2:
            confidence = 0.65
        elif present_count == 1:
            confidence = 0.50
        else:
            confidence = 0.30

        # v2 is slightly more conservative on confidence when evidence is sparse
        if prompt_variant == "qualification-v2" and present_count < 3:
            confidence = max(0.20, round(confidence - 0.05, 2))

        result = {
            "need": need,
            "budget": budget,
            "timeline": timeline,
            "decision_maker": decision_maker,
            "company": company,
            "location": location,
            "name": name,
            "email": email,
            "phone": phone,
            "missing_critical_fields": missing,
            "confidence": confidence,
            "evidence": evidence,
        }
        latency_ms = (time.perf_counter() - start) * 1000.0
        prompt_tokens = max(1, len(system_prompt.split()) + len(user_payload.split()))
        raw = json.dumps(result)
        completion_tokens = max(1, len(raw.split()))
        return LLMResponse(
            raw_text=raw,
            model_name="mock-deterministic-v1",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
        )
