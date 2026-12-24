"""Module 4.0: Evidence Fusion Engine and Calibrated Risk Scoring Model.

Combines heterogeneous multi-agent evidence into a normalized composite risk score
and categorizes cases into Low, Medium, and High risk tiers with deterministic
governance review triggers.
"""

from typing import Any, Dict, List, Optional, Tuple
from backend.app.core.config import settings
from backend.app.core.logging import logger


class EvidenceFusionEngine:
    """Module 4.0: Multi-modal weighted linear evidence fusion."""

    DEFAULT_WEIGHTS = {
        "visual_forensics": settings.WEIGHT_FORENSIC,
        "arithmetic_audit": settings.WEIGHT_ARITHMETIC,
        "cross_document": settings.WEIGHT_CROSS_DOC,
    }

    def normalize_score(self, finding: Dict[str, Any]) -> float:
        """Ensures the agent sub-score is strictly bounded between 0.0 and 1.0."""
        raw_score = float(finding.get("sub_score", 0.0))
        return max(0.0, min(1.0, raw_score))

    def fuse(
        self,
        agent_findings: List[Dict[str, Any]],
        custom_weights: Optional[Dict[str, float]] = None,
    ) -> Tuple[float, Dict[str, float]]:
        """Calculates the weighted composite risk score across all active agent findings.
        
        Formula:
            composite_score = sum(sub_score_i * weight_i) / sum(weight_i)
        """
        weights = custom_weights or self.DEFAULT_WEIGHTS
        composite_num = 0.0
        weight_sum = 0.0
        applied_breakdown: Dict[str, float] = {}

        for finding in agent_findings:
            name = finding.get("agent_name", "")
            if name in weights:
                sub_score = self.normalize_score(finding)
                w = weights[name]
                composite_num += sub_score * w
                weight_sum += w
                applied_breakdown[name] = round(sub_score, 3)

        if weight_sum == 0.0:
            return 0.0, applied_breakdown

        composite_score = round(composite_num / weight_sum, 3)
        logger.info(f"Fused {len(agent_findings)} agent findings into composite risk score: {composite_score}")
        return composite_score, applied_breakdown


class RiskScoringModel:
    """Module 4.0: Calibrated 3-tier risk classification engine."""

    def __init__(
        self,
        low_threshold: float = settings.THRESHOLD_LOW,
        high_threshold: float = settings.THRESHOLD_HIGH,
    ):
        self.low_threshold = low_threshold
        self.high_threshold = high_threshold

    def classify(self, composite_score: float) -> str:
        """Maps composite risk score to LOW, MEDIUM, or HIGH risk tier."""
        if composite_score < self.low_threshold:
            return "LOW"
        elif composite_score <= self.high_threshold:
            return "MEDIUM"
        else:
            return "HIGH"

    def requires_review(self, risk_tier: str) -> bool:
        """Determines whether human-in-the-loop triage is mandatory."""
        return risk_tier in ["MEDIUM", "HIGH"]

    def get_tier_label(self, risk_tier: str) -> str:
        """Returns the non-negotiable professional regulatory label for the tier."""
        if risk_tier == "LOW":
            return settings.TIER_LOW_LABEL  # "Low Risk / Eligible for Routine Processing"
        elif risk_tier == "MEDIUM":
            return settings.TIER_MEDIUM_LABEL  # "Medium Risk / Requires Review"
        elif risk_tier == "HIGH":
            return settings.TIER_HIGH_LABEL  # "High Risk / Requires Investigation"
        return "Unknown Risk Assessment"

    def evaluate_case(
        self,
        composite_score: float,
    ) -> Dict[str, Any]:
        """Produces the complete risk categorization object."""
        tier = self.classify(composite_score)
        review_req = self.requires_review(tier)
        label = self.get_tier_label(tier)

        return {
            "composite_score": composite_score,
            "risk_tier": tier,
            "risk_label": label,
            "requires_review": review_req,
        }
