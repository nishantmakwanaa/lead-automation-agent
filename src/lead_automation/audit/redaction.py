"""PII redaction utilities and privacy-safe logging setup."""

import logging
import re
from typing import Any

_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_PHONE_RE = re.compile(r"(?<!\w)(\+?\d[\d\s\-()]{6,}\d)(?!\w)")

SENSITIVE_KEYS = {"email", "phone", "raw_message", "message", "contact", "api_key", "token"}


def mask_email(email: str | None) -> str | None:
    """Mask an email address while keeping domain for diagnostics."""
    if not email or "@" not in email:
        return email
    local, domain = email.split("@", 1)
    prefix = local[0] if local else "*"
    return f"{prefix}***@{domain}"


def mask_phone(phone: str | None) -> str | None:
    """Mask all but the last 2 digits of a phone number."""
    if not phone:
        return phone
    digits = re.sub(r"\D", "", phone)
    if len(digits) <= 2:
        return "***"
    return f"***{digits[-2:]}"


def redact_pii_in_text(text: str) -> str:
    """Redact emails and phone numbers from arbitrary text."""
    masked = _EMAIL_RE.sub(r"\1***@\2", text)
    masked = _PHONE_RE.sub(lambda m: mask_phone(m.group(1)) or "***", masked)
    return masked


def redact_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Return a shallow-redacted copy of a dictionary for safe logging."""
    out: dict[str, Any] = {}
    for key, value in data.items():
        lower_key = key.lower()
        if lower_key == "email" and isinstance(value, str):
            out[key] = mask_email(value)
        elif lower_key == "phone" and isinstance(value, str):
            out[key] = mask_phone(value)
        elif lower_key in ("api_key", "token", "secret") and value:
            out[key] = "***REDACTED***"
        elif isinstance(value, dict):
            out[key] = redact_dict(value)
        elif isinstance(value, str):
            out[key] = redact_pii_in_text(value)
        else:
            out[key] = value
    return out


class PIIRedactingFilter(logging.Filter):
    """Logging filter that masks PII patterns in log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_pii_in_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_pii_in_text(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = redact_dict(record.args)
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with PII redaction."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not root.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        handler.addFilter(PIIRedactingFilter())
        root.addHandler(handler)
    else:
        for handler in root.handlers:
            if not any(isinstance(f, PIIRedactingFilter) for f in handler.filters):
                handler.addFilter(PIIRedactingFilter())
