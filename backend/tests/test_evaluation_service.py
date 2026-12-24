"""Unit tests for Module 7.0 EvaluationService and Ablation Engine."""

import pytest
from backend.app.modules.evaluation_service import EvaluationService


@pytest.fixture
def benchmark_dataset():
    """Generates a controlled benchmark dataset containing genuine and multi-vector tampered samples."""
    samples = []

    # 1. Genuine samples (All agents report clean 0.0) -> ground truth 0
    for i in range(10):
        samples.append({
            "sample_id": f"gen_{i}",
            "is_tampered": 0,
            "findings": [
                {"agent_name": "visual_forensics", "sub_score": 0.05},
                {"agent_name": "arithmetic_audit", "sub_score": 0.0},
                {"agent_name": "cross_document", "sub_score": 0.0},
            ],
        })

    # 2. Arithmetic-only tampered samples -> ground truth 1
    for i in range(5):
        samples.append({
            "sample_id": f"tamp_arith_{i}",
            "is_tampered": 1,
            "findings": [
                {"agent_name": "visual_forensics", "sub_score": 0.1},
                {"agent_name": "arithmetic_audit", "sub_score": 0.95},
                {"agent_name": "cross_document", "sub_score": 0.0},
            ],
        })

    # 3. Visual forensic tampered samples -> ground truth 1
    for i in range(5):
        samples.append({
            "sample_id": f"tamp_vis_{i}",
            "is_tampered": 1,
            "findings": [
                {"agent_name": "visual_forensics", "sub_score": 0.90},
                {"agent_name": "arithmetic_audit", "sub_score": 0.0},
                {"agent_name": "cross_document", "sub_score": 0.0},
            ],
        })

    return samples


def test_metrics_calculation():
    """Verify precision, recall, F1, FPR, and FNR formulas."""
    service = EvaluationService()
    gt = [1, 1, 1, 0, 0]
    preds = [1, 1, 0, 1, 0]  # TP=2, FN=1, FP=1, TN=1
    times = [0.01, 0.02, 0.01, 0.03, 0.02]

    metrics = service.compute_metrics(gt, preds, times)
    assert metrics["true_positives"] == 2
    assert metrics["false_negatives"] == 1
    assert metrics["false_positives"] == 1
    assert metrics["true_negatives"] == 1
    assert metrics["precision"] == 0.6667
    assert metrics["recall"] == 0.6667
    assert metrics["false_positive_rate"] == 0.5
    assert metrics["false_negative_rate"] == 0.3333


def test_ablation_run_produces_measurably_different_result(benchmark_dataset):
    """Verify ablation with an agent disabled produces measurably different result from full system."""
    service = EvaluationService()

    # 1. Full System
    full_run = service.run_batch_evaluation(benchmark_dataset, disabled_agents=[])
    full_metrics = full_run["metrics"]

    # 2. Ablation: Disable Arithmetic Audit
    no_arith_run = service.run_batch_evaluation(benchmark_dataset, disabled_agents=["arithmetic_audit"])
    no_arith_metrics = no_arith_run["metrics"]

    # Full system detects the arithmetic tampering, whereas disabled agent misses them (higher FN, lower recall)
    assert full_metrics["recall"] > no_arith_metrics["recall"]
    assert full_metrics["f1_score"] > no_arith_metrics["f1_score"]
    assert no_arith_metrics["false_negatives"] > full_metrics["false_negatives"]


def test_full_ablation_study_matrix(benchmark_dataset):
    """Verify ablation study generates full comparative metrics table."""
    service = EvaluationService()
    study = service.run_ablation_study(benchmark_dataset)

    assert "Full System (All Agents)" in study
    assert "Ablation: No Visual Forensics" in study
    assert "Ablation: No Arithmetic Audit" in study
    assert "Ablation: No Cross-Document" in study

    # Full system should have highest F1 score
    assert study["Full System (All Agents)"]["f1_score"] >= study["Ablation: No Arithmetic Audit"]["f1_score"]
