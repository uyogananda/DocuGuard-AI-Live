"""Unit tests for Module 6.0 ReviewManager."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.db.init_db import init_db
from backend.app.db.session import Base
from backend.app.models.entities import AuditLog, Case, ReviewDecision, RiskReport, User
from backend.app.modules.review_manager import ReviewManager


@pytest.fixture
def db_session():
    """In-memory SQLite session with seeded default users."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine)
    session = TestingSession()
    init_db(session)
    yield session
    session.close()


def test_low_risk_case_never_appears_in_review_queue(db_session):
    """Verify that Low-risk cases auto-clear for routine processing and do not enter queue."""
    manager = ReviewManager()
    case = Case(applicant_ref="APP-LOW-001", status="SUBMITTED")
    db_session.add(case)
    db_session.commit()

    # Queue check for LOW risk
    queued = manager.queue_for_review(case.case_id, risk_tier="LOW", db=db_session)
    assert queued is False

    # Pending reviews check
    pending = manager.get_pending_reviews(db_session)
    case_ids = [p["case_id"] for p in pending]
    assert case.case_id not in case_ids


def test_high_risk_queued_and_decision_logged(db_session):
    """Verify High-risk case is queued, reviewer submits decision, and audit log is recorded."""
    manager = ReviewManager()

    # 1. Create and queue HIGH risk case
    case = Case(applicant_ref="APP-HIGH-001", status="SUBMITTED")
    db_session.add(case)
    db_session.commit()

    report = RiskReport(
        case_id=case.case_id,
        composite_score=0.88,
        risk_tier="HIGH",
        reasoning_text="Severe line item mismatch detected.",
    )
    db_session.add(report)
    db_session.commit()

    queued = manager.queue_for_review(case.case_id, risk_tier="HIGH", db=db_session)
    assert queued is True

    # 2. Verify appears in pending review queue
    pending = manager.get_pending_reviews(db_session)
    assert len(pending) >= 1
    found = next((p for p in pending if p["case_id"] == case.case_id), None)
    assert found is not None
    assert found["risk_tier"] == "HIGH"

    # 3. Retrieve a reviewer user
    reviewer = db_session.query(User).filter(User.role == "Reviewer").first()
    assert reviewer is not None

    # 4. Submit human decision
    res = manager.submit_decision(
        case_id=case.case_id,
        reviewer_id=reviewer.user_id,
        decision="REJECT",
        remarks="Confirmed fraudulent alteration of invoice total.",
        db=db_session,
    )
    assert res["decision"] == "REJECT"

    # 5. Verify case is no longer in pending queue
    pending_after = manager.get_pending_reviews(db_session)
    after_ids = [p["case_id"] for p in pending_after]
    assert case.case_id not in after_ids

    # 6. Verify Store D5 AUDIT_LOG persistence
    audit = db_session.query(AuditLog).filter(AuditLog.case_id == case.case_id).first()
    assert audit is not None
    assert audit.event_type == "HUMAN_REVIEW_DECISION"
    assert audit.event_detail["decision"] == "REJECT"
    assert audit.event_detail["reviewer_name"] == reviewer.name


def test_invalid_decision_rejected(db_session):
    """Verify invalid decision strings raise ValueError cleanly."""
    manager = ReviewManager()
    reviewer = db_session.query(User).first()
    with pytest.raises(ValueError, match="Invalid decision"):
        manager.submit_decision("any_id", reviewer.user_id, "MAYBE", "some remarks", db_session)
