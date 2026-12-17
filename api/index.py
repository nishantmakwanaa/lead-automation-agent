"""Vercel ASGI entrypoint for FastAPI."""

from lead_automation.api.app import app

__all__ = ["app"]
