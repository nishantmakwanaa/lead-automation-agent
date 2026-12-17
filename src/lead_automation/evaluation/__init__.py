"""Evaluation package exports."""

from lead_automation.evaluation.metrics import compute_metrics
from lead_automation.evaluation.report import generate_markdown_report
from lead_automation.evaluation.runner import run_comparison, run_variant_evaluation

__all__ = [
    "compute_metrics",
    "generate_markdown_report",
    "run_comparison",
    "run_variant_evaluation",
]
