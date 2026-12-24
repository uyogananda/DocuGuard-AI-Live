"""Unit tests for SQLAlchemy models, foreign keys, relationships, and cascades."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.db.init_db import init_db
from backend.app.db.session import Base
from backend.app.models.entities import (
    AgentFinding,
    AuditLog,
    Case,
    Document,
    ExtractionResult,
    ReviewDecision,
    RiskReport,
    User,
)


@pytest.fixture
def db_session():
    """In-memory SQLite session for isolated database testing."""
    test_engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    session = TestingSessionLocal()
    init_db(session)
    yield session
    session.close()


def test_seed_users_created(db_session):
    """Verify default role-based users are seeded properly."""
    users = db_session.query(User).all()
    roles = {u.role for u in users}
    assert "Applicant" in roles
    assert "Reviewer" in roles
    assert "Administrator" in roles
    assert "Compliance Officer" in roles


def test_case_and_document_lifecycle(db_session):
    """Verify case creation and child document cascade."""
    case = Case(applicant_ref="APP-2026-001", status="SUBMITTED")
    db_session.add(case)
    db_session.commit()

    doc = Document(
        case_id=case.case_id,
        doc_type="salary_slip",
        file_path="/tmp/salary.pdf",
    )
    db_session.add(doc)
    db_session.commit()

    extraction = ExtractionResult(
        document_id=doc.document_id,
        ocr_text="Salary Slip 2026",
        layout_json={"tables": []},
        ocr_confidence=0.98,
    )
    db_session.add(extraction)
    db_session.commit()

    # Query back
    fetched_case = db_session.query(Case).filter(Case.case_id == case.case_id).first()
    assert fetched_case is not None
    assert len(fetched_case.documents) == 1
    assert len(fetched_case.documents[0].extraction_results) == 1
    assert fetched_case.documents[0].extraction_results[0].ocr_confidence == 0.98


def test_agent_finding_and_risk_report(db_session):
    """Verify findings and risk report persistence with foreign key associations."""
    case = Case(applicant_ref="APP-2026-002", status="PROCESSING")
    db_session.add(case)
    db_session.commit()

    finding = AgentFinding(
        case_id=case.case_id,
        agent_name="arithmetic_audit",
        evidence_json={"mismatch": True, "difference": 500.0},
        sub_score=0.95,
        confidence=1.0,
    )
    db_session.add(finding)

    report = RiskReport(
        case_id=case.case_id,
        composite_score=0.88,
        risk_tier="HIGH",
        reasoning_text="Severe arithmetic mismatch detected in line items.",
    )
    db_session.add(report)
    db_session.commit()

    fetched = db_session.query(Case).filter(Case.case_id == case.case_id).first()
    assert len(fetched.findings) == 1
    assert fetched.findings[0].sub_score == 0.95
    assert len(fetched.reports) == 1
    assert fetched.reports[0].risk_tier == "HIGH"


def test_review_decision_and_audit_log(db_session):
    """Verify human reviewer decision recording and audit log creation."""
    reviewer = db_session.query(User).filter(User.role == "Reviewer").first()
    assert reviewer is not None

    case = Case(applicant_ref="APP-2026-003", status="FLAGGED_REVIEW")
    db_session.add(case)
    db_session.commit()

    decision = ReviewDecision(
        case_id=case.case_id,
        reviewer_id=reviewer.user_id,
        decision="REJECT",
        remarks="Confirmed visual splice around salary figure.",
    )
    db_session.add(decision)

    audit = AuditLog(
        case_id=case.case_id,
        event_type="decision_recorded",
        event_detail={"decision": "REJECT", "reviewer": reviewer.name},
    )
    db_session.add(audit)
    db_session.commit()

    logged_decisions = db_session.query(ReviewDecision).filter(ReviewDecision.case_id == case.case_id).all()
    assert len(logged_decisions) == 1
    assert logged_decisions[0].decision == "REJECT"

    logged_audits = db_session.query(AuditLog).filter(AuditLog.case_id == case.case_id).all()
    assert len(logged_audits) == 1
    assert logged_audits[0].event_type == "decision_recorded"
