"""SQLAlchemy relational models defining the exact 8-table framework schema.

Implements CASE, DOCUMENT, EXTRACTION_RESULT, AGENT_FINDING, RISK_REPORT,
REVIEW_DECISION, USER, and AUDIT_LOG per system specifications.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from backend.app.db.session import Base


def generate_uuid() -> str:
    """Generates a UUID4 string as primary key default."""
    return str(uuid.uuid4())


def utc_now() -> datetime:
    """Returns current UTC timestamp."""
    return datetime.now(timezone.utc)


class Case(Base):
    """Represents an applicant's document verification case."""

    __tablename__ = "cases"

    case_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    applicant_ref: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(50), default="SUBMITTED", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    # Relationships
    documents: Mapped[List["Document"]] = relationship("Document", back_populates="case", cascade="all, delete-orphan")
    findings: Mapped[List["AgentFinding"]] = relationship("AgentFinding", back_populates="case", cascade="all, delete-orphan")
    reports: Mapped[List["RiskReport"]] = relationship("RiskReport", back_populates="case", cascade="all, delete-orphan")
    decisions: Mapped[List["ReviewDecision"]] = relationship("ReviewDecision", back_populates="case", cascade="all, delete-orphan")
    audit_logs: Mapped[List["AuditLog"]] = relationship("AuditLog", back_populates="case", cascade="all, delete-orphan")


class Document(Base):
    """Stores metadata and local/MongoDB GridFS storage references for an uploaded document."""

    __tablename__ = "documents"

    document_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.case_id", ondelete="CASCADE"), nullable=False, index=True)
    doc_type: Mapped[str] = mapped_column(String(50), nullable=False)  # invoice, salary_slip, bank_statement, id_card
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    content_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    file_size: Mapped[Optional[int]] = mapped_column(nullable=True)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    storage_backend: Mapped[str] = mapped_column(String(50), default="local_disk", nullable=False)
    gridfs_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="documents")
    extraction_results: Mapped[List["ExtractionResult"]] = relationship("ExtractionResult", back_populates="document", cascade="all, delete-orphan")


class ExtractionResult(Base):
    """Stores OCR recognized text, bounding boxes, and table layouts."""

    __tablename__ = "extraction_results"

    extraction_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    document_id: Mapped[str] = mapped_column(String(36), ForeignKey("documents.document_id", ondelete="CASCADE"), nullable=False, index=True)
    ocr_text: Mapped[str] = mapped_column(Text, nullable=False)
    layout_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    ocr_confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="extraction_results")


class AgentFinding(Base):
    """Stores structured observations, evidence, and sub-score from an agent."""

    __tablename__ = "agent_findings"

    finding_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.case_id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    evidence_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    sub_score: Mapped[float] = mapped_column(Float, nullable=False)  # 0.0 (clean) to 1.0 (fraud signal)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="findings")


class RiskReport(Base):
    """Stores final fused composite risk score, risk tier, and explainable audit reasoning."""

    __tablename__ = "risk_reports"

    report_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.case_id", ondelete="CASCADE"), nullable=False, index=True)
    composite_score: Mapped[float] = mapped_column(Float, nullable=False)
    risk_tier: Mapped[str] = mapped_column(String(20), nullable=False)  # LOW, MEDIUM, HIGH
    reasoning_text: Mapped[str] = mapped_column(Text, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="reports")


class User(Base):
    """User account entity with role-based access control."""

    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    role: Mapped[str] = mapped_column(String(50), nullable=False)  # Applicant, Reviewer, Administrator, Compliance Officer
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    # Relationships
    decisions: Mapped[List["ReviewDecision"]] = relationship("ReviewDecision", back_populates="reviewer")


class ReviewDecision(Base):
    """Records human reviewer triage decisions for flagged Medium/High risk cases."""

    __tablename__ = "review_decisions"

    decision_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.case_id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.user_id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(50), nullable=False)  # APPROVE, REJECT, ESCALATE
    remarks: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="decisions")
    reviewer: Mapped["User"] = relationship("User", back_populates="decisions")


class AuditLog(Base):
    """Immutable record of pipeline actions and reviewer events for governance."""

    __tablename__ = "audit_logs"

    log_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    case_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("cases.case_id", ondelete="SET NULL"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    event_detail: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    event_timestamp: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    # Relationships
    case: Mapped[Optional["Case"]] = relationship("Case", back_populates="audit_logs")
