"""Compliance & Regulatory Audit endpoints: Historical reports and audit logs."""

from typing import Any, List, Optional
from fastapi import APIRouter, Depends, Query
from backend.app.api.deps import require_roles
from backend.app.db.session import get_db
from backend.app.db.store import as_store
from backend.app.schemas.schemas import AuditLogResponse

router = APIRouter(prefix="/compliance", tags=["Compliance & Regulatory Auditing"])


@router.get("/reports")
def get_compliance_reports(
    risk_tier: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    current_user: Any = Depends(require_roles(["Compliance Officer", "Administrator"])),
    db: Any = Depends(get_db),
):
    """Retrieves historical risk reports with filtering by risk tier for regulatory oversight."""
    store = as_store(db)
    reports = store.list_compliance_reports(risk_tier=risk_tier, limit=limit)
    return [
        {
            "report_id": r.report_id,
            "case_id": r.case_id,
            "composite_score": r.composite_score,
            "risk_tier": r.risk_tier,
            "reasoning_text": r.reasoning_text,
            "generated_at": r.generated_at.isoformat() if r.generated_at else None,
        }
        for r in reports
    ]


@router.get("/audit-log", response_model=List[AuditLogResponse])
def get_compliance_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    current_user: Any = Depends(require_roles(["Compliance Officer", "Administrator"])),
    db: Any = Depends(get_db),
):
    """Retrieves immutable audit trails of pipeline runs and human reviewer decisions."""
    store = as_store(db)
    return store.list_audit_logs(limit=limit)
