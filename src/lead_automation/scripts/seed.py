"""Database initialization and synthetic seed script."""

import argparse
from pathlib import Path

from lead_automation.config import get_settings
from lead_automation.delivery.outbox import MockOutboundAdapter, OutboxProcessor
from lead_automation.domain.enums import LeadSource
from lead_automation.evaluation.runner import load_dataset
from lead_automation.persistence.sqlite_repo import SQLiteLeadRepository
from lead_automation.qualification.llm_adapter import MockDeterministicLLMAdapter
from lead_automation.workflow.graph import LeadWorkflowRunner


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize SQLite DB and seed synthetic leads.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("data/eval_dataset_v1.json"),
        help="Path to synthetic dataset JSON.",
    )
    parser.add_argument("--limit", type=int, default=6, help="Number of cases to seed.")
    args = parser.parse_args()

    settings = get_settings()
    repo = SQLiteLeadRepository(database_url=settings.database_url)
    runner = LeadWorkflowRunner(
        repo=repo,
        llm_adapter=MockDeterministicLLMAdapter(),
        outbox_processor=OutboxProcessor(adapter=MockOutboundAdapter()),
        prompt_variant=settings.prompt_variant,
        rubric_version=settings.rubric_version,
    )
    dataset = load_dataset(args.dataset)
    seeded = 0
    try:
        for case in dataset["cases"][: args.limit]:
            state = runner.run(LeadSource(case["source"]), case["payload"])
            out = state["final_outcome"]
            print(f"Seeded {case['case_id']} -> lead_id={out['lead_id']} class={out['classification']} route={out['route_action']}")
            seeded += 1
    finally:
        repo.close()
    print(f"Done. Seeded {seeded} synthetic leads into {settings.database_url}.")


if __name__ == "__main__":
    main()
