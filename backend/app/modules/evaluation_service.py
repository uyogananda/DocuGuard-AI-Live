"""Module 7.0: Administration & Evaluation Service.

Calculates benchmark metrics (Precision, Recall, F1, FPR, FNR, Latency) and
executes multi-modal ablation studies by dynamically toggling individual agents.
"""

import time
import uuid
from typing import Any, Dict, List, Optional
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.fusion.fusion_engine import EvidenceFusionEngine, RiskScoringModel


class EvaluationService:
    """Module 7.0: Benchmarking, metrics computation, and ablation runner."""

    def __init__(
        self,
        fusion_engine: Optional[EvidenceFusionEngine] = None,
        risk_model: Optional[RiskScoringModel] = None,
    ):
        self.fusion_engine = fusion_engine or EvidenceFusionEngine()
        self.risk_model = risk_model or RiskScoringModel()

    def compute_metrics(
        self,
        ground_truth: List[int],
        predictions: List[int],
        processing_times: List[float],
    ) -> Dict[str, Any]:
        """Calculates confusion matrix and academic benchmark metrics.
        
        ground_truth: 1 for Tampered/High Risk, 0 for Genuine/Low Risk
        predictions:  1 for Flagged (Medium/High), 0 for Cleared (Low)
        """
        if len(ground_truth) != len(predictions):
            raise ValueError("Ground truth and predictions must have identical length.")

        tp = sum(1 for yt, yp in zip(ground_truth, predictions) if yt == 1 and yp == 1)
        fp = sum(1 for yt, yp in zip(ground_truth, predictions) if yt == 0 and yp == 1)
        fn = sum(1 for yt, yp in zip(ground_truth, predictions) if yt == 1 and yp == 0)
        tn = sum(1 for yt, yp in zip(ground_truth, predictions) if yt == 0 and yp == 0)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
        fnr = fn / (fn + tp) if (fn + tp) > 0 else 0.0
        accuracy = (tp + tn) / len(ground_truth) if len(ground_truth) > 0 else 0.0
        avg_latency = sum(processing_times) / len(processing_times) if processing_times else 0.0

        return {
            "total_samples": len(ground_truth),
            "true_positives": tp,
            "false_positives": fp,
            "true_negatives": tn,
            "false_negatives": fn,
            "accuracy": round(accuracy, 4),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1_score": round(f1, 4),
            "false_positive_rate": round(fpr, 4),
            "false_negative_rate": round(fnr, 4),
            "avg_processing_time_sec": round(avg_latency, 4),
        }

    def evaluate_sample(
        self,
        agent_findings: List[Dict[str, Any]],
        disabled_agents: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Evaluates a single sample's findings with optional agent disablement."""
        disabled = set(disabled_agents or [])
        active_findings = [f for f in agent_findings if f.get("agent_name") not in disabled]

        # Filter weights for active agents
        weights = {}
        for name, w in self.fusion_engine.DEFAULT_WEIGHTS.items():
            weights[name] = 0.0 if name in disabled else w

        composite_score, _ = self.fusion_engine.fuse(active_findings, custom_weights=weights)
        eval_result = self.risk_model.evaluate_case(composite_score)
        return eval_result

    def run_batch_evaluation(
        self,
        dataset: List[Dict[str, Any]],
        disabled_agents: Optional[List[str]] = None,
        run_name: str = "full_system",
    ) -> Dict[str, Any]:
        """Runs batch evaluation over a dataset and outputs metrics."""
        run_id = str(uuid.uuid4())
        logger.info(f"Starting batch evaluation run '{run_name}' (ID: {run_id}) on {len(dataset)} samples.")

        ground_truth: List[int] = []
        predictions: List[int] = []
        latencies: List[float] = []

        for sample in dataset:
            t0 = time.perf_counter()
            findings = sample.get("findings", [])
            label = int(sample.get("is_tampered", 0))  # 1: Tampered, 0: Genuine

            eval_res = self.evaluate_sample(findings, disabled_agents=disabled_agents)
            t1 = time.perf_counter()

            # Prediction: 1 if Medium or High risk (review required), 0 if Low risk
            pred = 1 if eval_res["requires_review"] else 0

            ground_truth.append(label)
            predictions.append(pred)
            latencies.append(t1 - t0)

        metrics = self.compute_metrics(ground_truth, predictions, latencies)
        return {
            "run_id": run_id,
            "run_name": run_name,
            "disabled_agents": disabled_agents or [],
            "metrics": metrics,
        }

    def run_ablation_study(self, dataset: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Executes a comparative ablation study across all agent permutations."""
        configurations = [
            ("Full System (All Agents)", []),
            ("Ablation: No Visual Forensics", ["visual_forensics"]),
            ("Ablation: No Arithmetic Audit", ["arithmetic_audit"]),
            ("Ablation: No Cross-Document", ["cross_document"]),
            ("Baseline: Single Signal (Forensics Only)", ["arithmetic_audit", "cross_document"]),
            ("Baseline: Single Signal (Arithmetic Only)", ["visual_forensics", "cross_document"]),
        ]

        study_results: Dict[str, Any] = {}
        for config_name, disabled in configurations:
            run_res = self.run_batch_evaluation(
                dataset=dataset,
                disabled_agents=disabled,
                run_name=config_name,
            )
            study_results[config_name] = run_res["metrics"]

        return study_results
