"""Unit tests for Module 4.0 EvidenceFusionEngine and RiskScoringModel."""

import pytest
from backend.app.fusion.fusion_engine import EvidenceFusionEngine, RiskScoringModel


def test_deterministic_evidence_fusion_calculation():
    """Verify that a known input vector produces exact, deterministic composite score.
    
    Given weights:
        visual_forensics: 0.35
        arithmetic_audit: 0.35
        cross_document:   0.30
    Input sub-scores:
        visual_forensics: 0.80
        arithmetic_audit: 1.00
        cross_document:   0.40
    Calculation:
        (0.80 * 0.35) + (1.00 * 0.35) + (0.40 * 0.30)
        = 0.28 + 0.35 + 0.12 = 0.75
    """
    engine = EvidenceFusionEngine()
    findings = [
        {"agent_name": "visual_forensics", "sub_score": 0.80},
        {"agent_name": "arithmetic_audit", "sub_score": 1.00},
        {"agent_name": "cross_document", "sub_score": 0.40},
    ]

    composite_score, breakdown = engine.fuse(findings)
    assert composite_score == 0.75
    assert breakdown["visual_forensics"] == 0.80
    assert breakdown["arithmetic_audit"] == 1.00
    assert breakdown["cross_document"] == 0.40


def test_risk_scoring_tiers_and_wording_constraints():
    """Verify deterministic mapping to Low, Medium, and High tiers and strict wording constraints."""
    model = RiskScoringModel(low_threshold=0.30, high_threshold=0.70)

    # Low risk case (< 0.30)
    low_res = model.evaluate_case(0.15)
    assert low_res["risk_tier"] == "LOW"
    assert low_res["requires_review"] is False
    assert "Low Risk / Eligible for Routine Processing" in low_res["risk_label"]
    assert "Auto-Approved" not in low_res["risk_label"]

    # Medium risk case (0.30 - 0.70)
    med_res = model.evaluate_case(0.50)
    assert med_res["risk_tier"] == "MEDIUM"
    assert med_res["requires_review"] is True
    assert "Medium Risk / Requires Review" in med_res["risk_label"]

    # High risk case (> 0.70)
    high_res = model.evaluate_case(0.85)
    assert high_res["risk_tier"] == "HIGH"
    assert high_res["requires_review"] is True
    assert "High Risk / Requires Investigation" in high_res["risk_label"]
    assert "Fraud Detected" not in high_res["risk_label"]


def test_custom_ablation_weights():
    """Verify fusion with custom ablation weights (e.g. forensics agent disabled/weight=0)."""
    engine = EvidenceFusionEngine()
    findings = [
        {"agent_name": "visual_forensics", "sub_score": 1.00},
        {"agent_name": "arithmetic_audit", "sub_score": 0.50},
    ]
    # Weight forensics=0.0, arithmetic=1.0
    custom = {"visual_forensics": 0.0, "arithmetic_audit": 1.0}
    composite_score, _ = engine.fuse(findings, custom_weights=custom)
    assert composite_score == 0.50
