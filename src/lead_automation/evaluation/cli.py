"""CLI entry point for running the repeatable evaluation suite."""

import argparse
import json
from pathlib import Path

from lead_automation.config import get_settings
from lead_automation.evaluation.report import generate_markdown_report
from lead_automation.evaluation.runner import run_comparison
from lead_automation.qualification.llm_adapter import (
    MockDeterministicLLMAdapter,
    OpenAICompatibleLLMAdapter,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Lead Automation Agent evaluation harness.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("data/eval_dataset_v1.json"),
        help="Path to synthetic labelled dataset JSON.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=Path("reports/evaluation_results.json"),
        help="Output path for machine-readable JSON results.",
    )
    parser.add_argument(
        "--md-out",
        type=Path,
        default=Path("docs/EVALUATION_REPORT.md"),
        help="Output path for Markdown evaluation report.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if settings.effective_llm_provider == "openai":
        adapter = OpenAICompatibleLLMAdapter(
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            base_url=settings.llm_base_url,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    else:
        adapter = MockDeterministicLLMAdapter()

    comparison = run_comparison(
        dataset_path=args.dataset,
        variants=("qualification-v1", "qualification-v2"),
        llm_adapter=adapter,
    )
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(comparison, indent=2), encoding="utf-8")

    md = generate_markdown_report(comparison)
    args.md_out.parent.mkdir(parents=True, exist_ok=True)
    args.md_out.write_text(md, encoding="utf-8")

    for vname, vdata in comparison["variants"].items():
        m = vdata["metrics"]
        print(
            f"[{vname}] accuracy={m['overall_accuracy']:.2%} "
            f"hot_recall={m['hot_recall']:.2%} "
            f"routing={m['routing_correctness']:.2%} "
            f"failures={len(vdata['failures'])}"
        )


if __name__ == "__main__":
    main()
