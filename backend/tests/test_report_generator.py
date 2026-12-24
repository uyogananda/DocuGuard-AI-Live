"""Unit tests for Module 5.0 ReportGenerator."""

from pathlib import Path
import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.db.session import Base
from backend.app.models.entities import Case, RiskReport
from backend.app.modules.report_generator import ReportGenerator


@pytest.fixture
def db_session():
    """In-memory SQLite session for database persistence verification."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine)
    session = TestingSession()
    yield session
    session.close()


def test_report_contains_all_anomalies_and_enforces_wording(tmp_path: Path, db_session):
    """Verify all anomalies across all agents are captured and non-negotiable wording is enforced."""
    case = Case(applicant_ref="APP-REP-001")
    db_session.add(case)
    db_session.commit()

    agent_findings = [
        {
            "agent_name": "visual_forensics",
            "sub_score": 0.85,
            "confidence": 0.90,
            "evidence_json": {
                "ela_score": 0.65,
                "font_inconsistencies": [{"reason": "Altered font size on Total line", "bbox": [100, 200, 50, 20]}],
                "image_anomalies": [{"reason": "Noise variance spike in header", "block_bbox": [0, 0, 50, 50]}],
            },
        },
        {
            "agent_name": "arithmetic_audit",
            "sub_score": 0.90,
            "confidence": 1.00,
            "evidence_json": {
                "discrepancies": [{"reason": "Line items sum ($1000) does not match total ($1500)", "expected": 1000.0, "stated": 1500.0, "difference": 500.0}],
            },
        },
        {
            "agent_name": "cross_document",
            "sub_score": 0.80,
            "confidence": 0.95,
            "evidence_json": {
                "mismatched_fields": [{"reason": "Name mismatch between ID and Invoice", "field": "applicant_name", "similarity": 0.35}],
            },
        },
    ]

    dummy_image = np.ones((400, 500, 3), dtype=np.uint8) * 255
    generator = ReportGenerator(annotated_dir=tmp_path)

    report = generator.build_report(
        case_id=case.case_id,
        composite_score=0.85,
        risk_tier="HIGH",
        agent_findings=agent_findings,
        document_image=dummy_image,
        db=db_session,
    )

    # 1. Verify all 4 anomalies are present
    categories = [a["category"] for a in report["anomalies"]]
    assert "compression_tampering" in categories
    assert "font_anomaly" in categories
    assert "pixel_noise_spike" in categories
    assert "arithmetic_discrepancy" in categories
    assert "identity_mismatch" in categories
    assert len(report["anomalies"]) == 5

    # 2. Verify non-negotiable wording constraints
    reasoning = report["reasoning_text"]
    assert "High Risk / Requires Investigation" in reasoning
    assert "Fraud Detected" not in reasoning
    assert "Auto-Approved" not in reasoning

    # 3. Verify annotated overlay image was rendered
    assert report["annotated_image_path"] is not None
    assert Path(report["annotated_image_path"]).exists()

    # 4. Verify Store D4 persistence
    stored_report = db_session.query(RiskReport).filter(RiskReport.case_id == case.case_id).first()
    assert stored_report is not None
    assert stored_report.composite_score == 0.85
    assert stored_report.risk_tier == "HIGH"


def test_low_risk_report_wording(tmp_path: Path):
    """Verify clean document yields routine processing label without auto-approved claims."""
    generator = ReportGenerator(annotated_dir=tmp_path)
    report = generator.build_report(
        case_id="clean_case_1",
        composite_score=0.08,
        risk_tier="LOW",
        agent_findings=[],
    )

    assert report["risk_tier"] == "LOW"
    assert report["requires_review"] is False
    assert "Low Risk / Eligible for Routine Processing" in report["reasoning_text"]
    assert "Auto-Approved" not in report["reasoning_text"]
