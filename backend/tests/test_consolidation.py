"""Unit tests for Module 3.4 AgentFindingsConsolidator."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.agents.consolidation import AgentFindingsConsolidator
from backend.app.db.session import Base
from backend.app.models.entities import AgentFinding, Case


@pytest.fixture
def db_session():
    """In-memory SQLite session."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine)
    session = TestingSession()
    yield session
    session.close()


def test_consolidation_full_pipeline(db_session):
    """Verify consolidation of all three active agent findings with DB persistence."""
    case = Case(applicant_ref="APP-TEST-FULL")
    db_session.add(case)
    db_session.commit()

    findings = [
        {"agent_name": "visual_forensics", "sub_score": 0.2, "confidence": 0.9, "flag": False, "evidence_json": {}},
        {"agent_name": "arithmetic_audit", "sub_score": 0.0, "confidence": 1.0, "flag": False, "evidence_json": {}},
        {"agent_name": "cross_document", "sub_score": 0.0, "confidence": 1.0, "flag": False, "evidence_json": {}},
    ]

    consolidator = AgentFindingsConsolidator()
    result = consolidator.consolidate(findings, case_id=case.case_id, db=db_session)

    assert result["case_id"] == case.case_id
    assert len(result["findings"]) == 3
    assert result["is_ablation_mode"] is False
    assert len(result["flags_raised"]) == 0

    # Verify persisted in Store D3
    records = db_session.query(AgentFinding).filter(AgentFinding.case_id == case.case_id).all()
    assert len(records) == 3


def test_consolidation_ablation_mode():
    """Verify consolidation handles missing agent findings gracefully in ablation study mode."""
    # Forensic agent is deliberately disabled/missing
    findings = [
        {"agent_name": "arithmetic_audit", "sub_score": 0.85, "confidence": 1.0, "flag": True, "evidence_json": {"error": "total mismatch"}},
        {"agent_name": "cross_document", "sub_score": 0.0, "confidence": 1.0, "flag": False, "evidence_json": {}},
    ]

    consolidator = AgentFindingsConsolidator()
    result = consolidator.consolidate(findings, case_id="ablation_case_123", db=None)

    assert result["case_id"] == "ablation_case_123"
    assert len(result["findings"]) == 2
    assert result["is_ablation_mode"] is True
    assert "visual_forensics" in result["disabled_or_skipped_agents"]
    assert "arithmetic_audit" in result["flags_raised"]
