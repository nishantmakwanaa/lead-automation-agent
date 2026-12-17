"""Repeatable evaluation runner executing the full LangGraph workflow on synthetic data."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lead_automation.delivery.outbox import MockOutboundAdapter, OutboxProcessor
from lead_automation.domain.enums import LeadSource
from lead_automation.evaluation.metrics import compute_metrics
from lead_automation.persistence.sqlite_repo import SQLiteLeadRepository
from lead_automation.qualification.llm_adapter import (
    LLMAdapter,
    MockDeterministicLLMAdapter,
)
from lead_automation.workflow.graph import LeadWorkflowRunner


def load_dataset(dataset_path: Path) -> dict[str, Any]:
    """Load synthetic evaluation dataset JSON."""
    return json.loads(dataset_path.read_text(encoding="utf-8"))


def run_variant_evaluation(
    dataset: dict[str, Any],
    prompt_variant: str,
    llm_adapter: LLMAdapter | None = None,
    rubric_version: str = "v1",
) -> dict[str, Any]:
    """Run all dataset cases through a fresh in-memory workflow for one prompt variant."""
    adapter = llm_adapter or MockDeterministicLLMAdapter()
    repo = SQLiteLeadRepository(database_url="sqlite:///:memory:")
    processor = OutboxProcessor(adapter=MockOutboundAdapter(), rate_limit_per_minute=1000)
    runner = LeadWorkflowRunner(
        repo=repo,
        llm_adapter=adapter,
        outbox_processor=processor,
        prompt_variant=prompt_variant,
        rubric_version=rubric_version,
        max_llm_retries=1,
    )

    per_case: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    model_name = "mock-deterministic-v1"

    try:
        for case in dataset["cases"]:
            source = LeadSource(case["source"])
            t0 = time.perf_counter()
            state = runner.run(source, case["payload"])
            latency_ms = (time.perf_counter() - t0) * 1000.0

            outcome = state["final_outcome"]
            ext_outcome = state.get("extraction_outcome")
            extraction = state.get("extraction")
            if ext_outcome is not None and ext_outcome.model_name:
                model_name = ext_outcome.model_name

            actual_extracted: dict[str, Any] = {}
            if extraction is not None:
                actual_extracted = {
                    "need": extraction.need is not None,
                    "budget": extraction.budget is not None,
                    "timeline": extraction.timeline is not None,
                    "decision_maker": extraction.decision_maker,
                    "company": extraction.company,
                    "email": str(extraction.email) if extraction.email else None,
                }

            case_record: dict[str, Any] = {
                "case_id": case["case_id"],
                "category": case["category"],
                "source": case["source"],
                "expected_classification": case["expected_classification"],
                "actual_classification": outcome["classification"],
                "expected_routing": case["expected_routing"],
                "actual_routing": outcome["route_action"],
                "score": outcome["score"],
                "confidence": outcome["confidence"],
                "reason": outcome["reason"],
                "expected_extracted": case.get("expected_extracted"),
                "actual_extracted": actual_extracted,
                "extraction_skipped": ext_outcome is None,
                "actual_matched_existing": outcome["matched_existing"],
                "actual_ambiguous_identity": outcome["ambiguous_identity"],
                "actual_idempotent_replay": outcome["idempotent_replay"],
                "latency_ms": round(latency_ms, 3),
                "prompt_tokens": ext_outcome.prompt_tokens if ext_outcome else 0,
                "completion_tokens": ext_outcome.completion_tokens if ext_outcome else 0,
            }
            if "expected_matched_existing" in case:
                case_record["expected_matched_existing"] = case["expected_matched_existing"]
            if "expected_ambiguous_identity" in case:
                case_record["expected_ambiguous_identity"] = case["expected_ambiguous_identity"]
            if "expected_idempotent_replay" in case:
                case_record["expected_idempotent_replay"] = case["expected_idempotent_replay"]

            per_case.append(case_record)

            cls_mismatch = case_record["expected_classification"] != case_record["actual_classification"]
            route_mismatch = case_record["expected_routing"] != case_record["actual_routing"]
            if cls_mismatch or route_mismatch:
                failures.append(
                    {
                        "case_id": case["case_id"],
                        "category": case["category"],
                        "expected_classification": case["expected_classification"],
                        "actual_classification": outcome["classification"],
                        "expected_routing": case["expected_routing"],
                        "actual_routing": outcome["route_action"],
                        "score": outcome["score"],
                        "confidence": outcome["confidence"],
                        "reason": outcome["reason"],
                    }
                )
    finally:
        repo.close()

    metrics = compute_metrics(per_case)
    return {
        "dataset_version": dataset.get("dataset_version", "v1"),
        "rubric_version": rubric_version,
        "prompt_variant": prompt_variant,
        "model": model_name,
        "mode": "deterministic_mock" if isinstance(adapter, MockDeterministicLLMAdapter) else "live_llm",
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "metrics": metrics,
        "confusion_matrix": {
            "labels": metrics["confusion_matrix_labels"],
            "matrix": metrics["confusion_matrix"],
        },
        "hwc_confusion_matrix": {
            "labels": metrics["hwc_confusion_matrix_labels"],
            "matrix": metrics["hwc_confusion_matrix"],
        },
        "per_case": per_case,
        "failures": failures,
        "latency_ms": metrics["latency_ms"],
        "estimated_cost": metrics["estimated_cost"],
    }


def run_comparison(
    dataset_path: Path,
    variants: tuple[str, str] = ("qualification-v1", "qualification-v2"),
    llm_adapter: LLMAdapter | None = None,
) -> dict[str, Any]:
    """Run two prompt variants on the exact same dataset and return combined results."""
    dataset = load_dataset(dataset_path)
    results = {
        variant: run_variant_evaluation(dataset, prompt_variant=variant, llm_adapter=llm_adapter)
        for variant in variants
    }
    return {
        "dataset_version": dataset.get("dataset_version", "v1"),
        "total_cases": len(dataset["cases"]),
        "run_timestamp_utc": datetime.now(UTC).isoformat(),
        "variants": results,
    }
