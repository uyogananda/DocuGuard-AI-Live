"""Pydantic request and response schemas for all API endpoints."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


# Auth Schemas
class LoginRequest(BaseModel):
    name: Optional[str] = None
    username: Optional[str] = None
    password: str = Field(..., json_schema_extra={"example": "reviewer_pass"})


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    name: str
    role: str


# Case Schemas
class CaseCreateRequest(BaseModel):
    applicant_ref: str = Field(..., json_schema_extra={"example": "APP-2026-888"})


class CaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    case_id: str
    applicant_ref: str
    status: str
    created_at: datetime
    document_count: int = 0


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: str
    case_id: str
    doc_type: str
    file_path: str
    filename: Optional[str] = None
    content_type: Optional[str] = None
    file_size: Optional[int] = None
    sha256: Optional[str] = None
    storage_backend: str = "local_disk"
    gridfs_id: Optional[str] = None
    uploaded_at: datetime


class CaseStatusResponse(BaseModel):
    case_id: str
    applicant_ref: str
    status: str
    current_stage: str
    progress_percentage: int
    has_report: bool


# Report Schemas
class RiskReportResponse(BaseModel):
    report_id: Optional[str] = None
    case_id: str
    composite_score: float
    risk_tier: str
    risk_label: str
    requires_review: bool
    reasoning_text: str
    anomalies: List[Dict[str, Any]] = []
    confidence_values: Dict[str, float] = {}
    annotated_image_path: Optional[str] = None
    generated_at: str


class ReviewSubmitRequest(BaseModel):
    decision: str = Field(..., json_schema_extra={"example": "APPROVE"})
    remarks: str = Field(..., json_schema_extra={"example": "Confirmed document matches bank verification criteria."})


class ReviewDecisionResponse(BaseModel):
    decision_id: str
    case_id: str
    reviewer_id: str
    reviewer_name: str
    decision: str
    remarks: str
    decided_at: Optional[str] = None


# Admin & Config Schemas
class SystemConfigResponse(BaseModel):
    weights: Dict[str, float]
    thresholds: Dict[str, float]
    arithmetic_tolerance: float
    cross_doc_threshold: float


class UpdateConfigRequest(BaseModel):
    weights: Optional[Dict[str, float]] = None
    threshold_low: Optional[float] = None
    threshold_high: Optional[float] = None
    arithmetic_tolerance: Optional[float] = None


class AblationRunRequest(BaseModel):
    disabled_agents: List[str] = Field(default_factory=list, json_schema_extra={"example": ["visual_forensics"]})


# Compliance Schemas
class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    log_id: str
    case_id: Optional[str] = None
    event_type: str
    event_detail: Dict[str, Any]
    event_timestamp: datetime
