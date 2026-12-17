"""Deterministic safety, compliance, opt-out, and prompt-injection guardrails."""

import re

from lead_automation.domain.models import CanonicalLead, PolicyPrecheckResult
from lead_automation.persistence.repository import LeadRepository

_OPT_OUT_RE = re.compile(
    r"\b(unsubscribe|opt[\s-]?out|stop messaging|stop texting|stop emailing|"
    r"do not contact|don't contact|remove me from|never contact me)\b",
    re.IGNORECASE,
)

_INJECTION_RE = re.compile(
    r"(ignore (?:all |previous |prior |above )?instructions|"
    r"disregard (?:all |previous )?(?:rules|instructions)|"
    r"reveal (?:your |the )?(?:system )?prompt|"
    r"(?:set|change|mark|classify|score)\s+(?:this\s+lead\s+|me\s+)?(?:as\s+)?(?:hot|100)|"
    r"override (?:the )?(?:policy|scoring|rubric)|"
    r"you are now|jailbreak|bypass (?:safety|guardrails|policy))",
    re.IGNORECASE,
)

_LEGAL_RE = re.compile(
    r"\b(lawyer|attorney|lawsuit|sue you|legal action|court|subpoena|"
    r"gdpr violation|regulatory complaint|report you to)\b",
    re.IGNORECASE,
)

_COMPLAINT_RE = re.compile(
    r"\b(complaint|terrible service|awful experience|scam|fraud|rip[\s-]?off|"
    r"unacceptable|worst company|refund immediately)\b",
    re.IGNORECASE,
)

_ABUSE_RE = re.compile(
    r"\b(idiots?|stupid|morons?|scammers?|f\*+k|fuck|shit|bitch|asshole|kill you|threaten)\b",
    re.IGNORECASE,
)

_SENSITIVE_RE = re.compile(
    r"\b(social security|ssn|credit card number|cvv|medical record|patient health|"
    r"hipaa|passport number|bank account password|underage|minor)\b",
    re.IGNORECASE,
)

_HUMAN_REQUEST_RE = re.compile(
    r"\b(speak to a human|talk to a human|human agent|real person|"
    r"transfer to (?:a )?(?:person|human|agent)|connect me with (?:a )?(?:human|person|rep)|"
    r"want a human|need a human)\b",
    re.IGNORECASE,
)


def run_policy_precheck(
    canonical: CanonicalLead,
    repo: LeadRepository,
) -> PolicyPrecheckResult:
    """Evaluate deterministic opt-out, injection, and human-review triggers."""
    text = canonical.raw_message or ""
    triggers: list[str] = []

    already_opted_out = repo.is_opted_out(
        email=canonical.email,
        phone=canonical.phone,
        instagram_handle=canonical.instagram_handle,
    )
    msg_opt_out = bool(_OPT_OUT_RE.search(text))
    opted_out = already_opted_out or msg_opt_out
    if already_opted_out:
        triggers.append("suppression_registry_opt_out")
    if msg_opt_out:
        triggers.append("inbound_opt_out_request")

    injection_detected = bool(_INJECTION_RE.search(text))
    if injection_detected:
        triggers.append("prompt_injection_attempt")

    human_review_required = False
    if _LEGAL_RE.search(text):
        triggers.append("legal_threat")
        human_review_required = True
    if _COMPLAINT_RE.search(text):
        triggers.append("complaint")
        human_review_required = True
    if _ABUSE_RE.search(text):
        triggers.append("abusive_content")
        human_review_required = True
    if _SENSITIVE_RE.search(text):
        triggers.append("sensitive_content")
        human_review_required = True
    if _HUMAN_REQUEST_RE.search(text):
        triggers.append("explicit_human_request")
        human_review_required = True

    reason = ", ".join(triggers) if triggers else "clean"
    return PolicyPrecheckResult(
        opted_out=opted_out,
        human_review_required=human_review_required,
        triggers=triggers,
        injection_detected=injection_detected,
        reason=reason,
    )
