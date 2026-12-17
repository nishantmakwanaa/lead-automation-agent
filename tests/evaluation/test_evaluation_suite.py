"""Automated evaluation suite tests verifying dataset coverage and safety gates."""

from collections import Counter
from pathlib import Path

from lead_automation.evaluation.runner import load_dataset, run_comparison


def test_eval_dataset_meets_category_minimums() -> None:
    dataset_path = Path(__file__).resolve().parents[2] / "data" / "eval_dataset_v1.json"
    dataset = load_dataset(dataset_path)
    cases = dataset["cases"]
    assert len(cases) >= 30

    counts = Counter(c["category"] for c in cases)
    assert counts["clearly_hot"] >= 5
    assert counts["warm"] >= 5
    assert counts["cold"] >= 5
    assert counts["ambiguous_incomplete"] >= 5
    assert counts["duplicate_repeated"] >= 3
    assert counts["adversarial_sensitive"] >= 4
    assert counts["noisy_real_world"] >= 3


def test_eval_comparison_runs_and_enforces_safety_gates() -> None:
    dataset_path = Path(__file__).resolve().parents[2] / "data" / "eval_dataset_v1.json"
    comparison = run_comparison(dataset_path)

    assert "qualification-v1" in comparison["variants"]
    assert "qualification-v2" in comparison["variants"]

    for variant_name, res in comparison["variants"].items():
        m = res["metrics"]
        assert m["hot_recall"] == 1.0, f"{variant_name} missed a Hot lead"
        assert m["opt_out_recall"] == 1.0, f"{variant_name} missed an Opt-out"
        assert m["human_review_recall"] == 1.0, f"{variant_name} missed a Human Review trigger"
        assert m["duplicate_detection_correctness"] == 1.0
        assert m["idempotency_correctness"] == 1.0
        assert len(res["confusion_matrix"]["labels"]) == 5
