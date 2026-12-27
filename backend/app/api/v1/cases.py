"""Case management, MongoDB GridFS document upload/streaming, processing trigger, report retrieval, and human review."""

import io
import re
import uuid
from pathlib import Path
from typing import Any, List
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from backend.app.agents.pipeline_orchestrator import PipelineOrchestrator
from backend.app.api.deps import require_roles
from backend.app.core.config import redact_secrets, settings
from backend.app.core.logging import logger
from backend.app.db.session import get_db
from backend.app.db.store import as_store
from backend.app.modules.review_manager import ReviewManager
from backend.app.schemas.schemas import (
    CaseCreateRequest,
    CaseResponse,
    CaseStatusResponse,
    DocumentResponse,
    ReviewDecisionResponse,
    ReviewSubmitRequest,
    RiskReportResponse,
)

router = APIRouter(prefix="/cases", tags=["Case Verification"])
orchestrator = PipelineOrchestrator()
review_manager = ReviewManager()


def _to_doc_response(d: Any) -> DocumentResponse:
    return DocumentResponse(
        document_id=d.document_id,
        case_id=d.case_id,
        doc_type=d.doc_type,
        file_path=d.file_path,
        filename=getattr(d, "filename", None) or Path(d.file_path).name,
        content_type=getattr(d, "content_type", None),
        file_size=getattr(d, "file_size", None),
        sha256=getattr(d, "sha256", None),
        storage_backend=getattr(d, "storage_backend", "local_disk") or "local_disk",
        gridfs_id=getattr(d, "gridfs_id", None),
        uploaded_at=d.uploaded_at,
    )


@router.post("", response_model=CaseResponse, status_code=status.HTTP_201_CREATED)
def create_case(case_in: CaseCreateRequest, db: Any = Depends(get_db)):
    """Creates a new verification case bundle in MongoDB/SQLite."""
    store = as_store(db)
    new_case = store.create_case(applicant_ref=case_in.applicant_ref, status="SUBMITTED")
    return CaseResponse(
        case_id=new_case.case_id,
        applicant_ref=new_case.applicant_ref,
        status=new_case.status,
        created_at=new_case.created_at,
        document_count=0,
    )


@router.get("", response_model=List[CaseResponse])
def list_cases(db: Any = Depends(get_db)):
    """Lists all cases and their document counts."""
    store = as_store(db)
    return [CaseResponse(**item) for item in store.list_cases()]


@router.get("/reviews/pending")
def get_pending_reviews(
    current_user: Any = Depends(require_roles(["Reviewer", "Administrator"])),
    db: Any = Depends(get_db),
):
    """Retrieves all cases currently flagged and awaiting human triage review."""
    return review_manager.get_pending_reviews(db=db)


@router.post("/demo/{demo_type}", status_code=status.HTTP_201_CREATED)
def create_demo_case(demo_type: str, db: Any = Depends(get_db)):
    """Instantly creates, populates (saving docs in MongoDB GridFS if active), and processes a canonical demo case."""
    samples_dir = settings.BASE_DIR / "dataset" / "samples"

    demo_configs = {
        "clean": {
            "ref": "DEMO-GENUINE-ROUTINE",
            "docs": [("invoice", "doc_0001_genuine_inv.jpg")],
        },
        "arithmetic_alteration": {
            "ref": "DEMO-ARITH-ALTERATION",
            "docs": [("salary_slip", "doc_0024_tampered_arith.jpg")],
        },
        "identity_mismatch": {
            "ref": "DEMO-ID-MISMATCH",
            "docs": [
                ("id_card", "doc_0001_genuine_inv.jpg"),
                ("invoice", "doc_0023_tampered_identity.jpg"),
            ],
        },
        "visual_splicing": {
            "ref": "DEMO-VISUAL-SPLICING",
            "docs": [("invoice", "doc_0021_tampered_splice.jpg")],
        },
        "noisy_scan": {
            "ref": "DEMO-NOISY-SCAN",
            "docs": [("invoice", "doc_0005_genuine_inv.jpg")],
        },
    }

    config = demo_configs.get(demo_type.lower())
    if not config:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid demo_type '{demo_type}'. Allowed types: {list(demo_configs.keys())}",
        )

    store = as_store(db)
    new_case = store.create_case(applicant_ref=f"{config['ref']}-{uuid.uuid4().hex[:6].upper()}", status="SUBMITTED")

    case_upload_dir = settings.UPLOAD_DIR / new_case.case_id
    case_upload_dir.mkdir(parents=True, exist_ok=True)

    for doc_type, file_name in config["docs"]:
        src_path = samples_dir / file_name
        if src_path.exists():
            raw_bytes = src_path.read_bytes()
            store.save_document(
                case_id=new_case.case_id,
                doc_type=doc_type,
                filename=file_name,
                content_bytes=raw_bytes,
                content_type="image/jpeg",
                local_path=case_upload_dir / file_name,
            )

    proc_result = orchestrator.process_case(new_case.case_id, db=store)

    report = store.get_latest_risk_report(new_case.case_id)
    findings = store.get_case_findings(new_case.case_id)
    evidence_data = orchestrator.report_generator.collect_evidence([
        {
            "agent_name": f.agent_name,
            "evidence_json": f.evidence_json,
            "confidence": f.confidence,
            "sub_score": f.sub_score,
        }
        for f in findings
    ])

    return {
        "message": f"Demo case '{demo_type}' created and processed successfully.",
        "case_id": new_case.case_id,
        "applicant_ref": new_case.applicant_ref,
        "status": proc_result["status"],
        "composite_score": proc_result["composite_score"],
        "risk_tier": proc_result["risk_tier"],
        "risk_label": orchestrator.risk_model.get_tier_label(proc_result["risk_tier"]),
        "requires_review": proc_result["risk_tier"] in ["MEDIUM", "HIGH"],
        "anomalies": evidence_data["anomalies"],
        "confidence_values": evidence_data["confidence_values"],
        "reasoning_text": report.reasoning_text if report else "",
    }


@router.post("/{case_id}/documents", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    case_id: str,
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    db: Any = Depends(get_db),
):
    """Uploads and validates a document (PDF/image), saving binary content to MongoDB GridFS + metadata collection."""
    store = as_store(db)
    case = store.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing upload filename.")

    raw_name = Path(file.filename).name
    safe_name = re.sub(r"[^a-zA-Z0-9_.-]", "_", raw_name)
    ext = Path(safe_name).suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{ext}'. Allowed extensions: {settings.ALLOWED_EXTENSIONS}",
        )

    content = await file.read()
    if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
        max_mb = settings.MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(status_code=400, detail=f"File exceeds maximum allowed size of {max_mb}MB.")

    case_upload_dir = settings.UPLOAD_DIR / case_id
    case_upload_dir.mkdir(parents=True, exist_ok=True)
    unique_filename = f"{uuid.uuid4().hex[:8]}_{safe_name}"

    doc_record = store.save_document(
        case_id=case_id,
        doc_type=doc_type,
        filename=safe_name,
        content_bytes=content,
        content_type=file.content_type,
        local_path=case_upload_dir / unique_filename,
    )

    store.create_audit_log(
        case_id=case_id,
        event_type="DOCUMENT_UPLOADED",
        event_detail={
            "document_id": doc_record.document_id,
            "filename": safe_name,
            "doc_type": doc_record.doc_type,
            "file_size": len(content),
            "sha256": doc_record.sha256,
            "storage_backend": doc_record.storage_backend,
            "gridfs_id": doc_record.gridfs_id,
        },
    )

    return _to_doc_response(doc_record)


@router.get("/{case_id}/documents", response_model=List[DocumentResponse])
def get_case_documents(case_id: str, db: Any = Depends(get_db)):
    """Retrieves all uploaded documents belonging to a case."""
    store = as_store(db)
    return [_to_doc_response(d) for d in store.get_case_documents(case_id)]


@router.get("/{case_id}/documents/{document_id}/file")
def download_case_document(
    case_id: str,
    document_id: str,
    render_png: bool = Query(False, description="Render page 1 of PDF as PNG for browser <img> inspection"),
    db: Any = Depends(get_db),
):
    """Streams the uploaded document directly from MongoDB GridFS (or local fallback)."""
    store = as_store(db)
    doc = store.get_document(case_id, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    loaded = store.read_document_bytes(doc)
    if not loaded:
        raise HTTPException(status_code=404, detail="Document binary not found in MongoDB GridFS or local disk.")

    raw_bytes, filename, content_type = loaded

    if render_png and (filename.lower().endswith(".pdf") or content_type == "application/pdf"):
        try:
            import fitz  # PyMuPDF
            from PIL import Image

            pdf = fitz.open(stream=raw_bytes, filetype="pdf")
            try:
                if len(pdf) > 0:
                    page = pdf[0]
                    rect = page.rect
                    zoom = min(2.0, settings.MAX_IMAGE_DIM / max(float(rect.width), float(rect.height), 1.0))
                    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    buf = io.BytesIO()
                    img.save(buf, format="PNG")
                    return Response(content=buf.getvalue(), media_type="image/png")
            finally:
                pdf.close()
        except Exception as e:
            logger.error(f"Failed to render PDF preview for case {case_id}: {redact_secrets(e)}")
            raise HTTPException(status_code=500, detail="Failed to render PDF preview.")

    safe_dl_name = re.sub(r"[^a-zA-Z0-9_.-]", "_", Path(filename).name) or "document"
    headers = {"Content-Disposition": f'inline; filename="{safe_dl_name}"'}
    return Response(content=raw_bytes, media_type=content_type, headers=headers)


@router.get("/{case_id}/artifacts/{artifact_type}")
def get_case_artifact(case_id: str, artifact_type: str, doc_index: int = Query(0, ge=0), db: Any = Depends(get_db)):
    """Serves annotated overlay or ELA heatmap PNG from local disk or MongoDB GridFS."""
    store = as_store(db)
    if artifact_type == "overlay":
        fname = f"{case_id}_annotated.png"
        local_path = settings.ANNOTATED_DIR / fname
    elif artifact_type == "heatmap":
        fname = f"{case_id}_{doc_index}_ela.png"
        local_path = settings.HEATMAP_DIR / fname
    else:
        raise HTTPException(status_code=400, detail="artifact_type must be 'overlay' or 'heatmap'.")

    if local_path.exists():
        return Response(content=local_path.read_bytes(), media_type="image/png")

    grid_data = store.read_artifact(fname) if store else None
    if grid_data:
        raw_bytes, ctype = grid_data
        return Response(content=raw_bytes, media_type=ctype)

    raise HTTPException(status_code=404, detail=f"Artifact '{fname}' not found.")


@router.post("/{case_id}/process", status_code=status.HTTP_200_OK)
def trigger_case_processing(case_id: str, db: Any = Depends(get_db)):
    """Triggers the full multi-agent verification pipeline for a case."""
    try:
        result = orchestrator.process_case(case_id, db=db)
        return {
            "message": "Processing pipeline completed successfully.",
            "case_id": case_id,
            "status": result["status"],
            "risk_tier": result["risk_tier"],
            "composite_score": result["composite_score"],
            "risk_label": orchestrator.risk_model.get_tier_label(result["risk_tier"]),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Pipeline error for case {case_id}: {redact_secrets(e)}")
        raise HTTPException(status_code=500, detail="Internal pipeline processing error.")


@router.get("/{case_id}/status", response_model=CaseStatusResponse)
def get_case_status(case_id: str, db: Any = Depends(get_db)):
    """Retrieves live execution status and pipeline progress."""
    store = as_store(db)
    case = store.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")

    has_report = store.count_case_reports(case_id) > 0

    progress_map = {
        "SUBMITTED": 20,
        "PROCESSING": 60,
        "FLAGGED_REVIEW": 90,
        "RESOLVED_APPROVE": 100,
        "RESOLVED_REJECT": 100,
        "RESOLVED_ESCALATE": 100,
        "AUTO_CLEARED_ROUTINE": 100,
        "FAILED": 100,
    }

    return CaseStatusResponse(
        case_id=case.case_id,
        applicant_ref=case.applicant_ref,
        status=case.status,
        current_stage=case.status,
        progress_percentage=progress_map.get(case.status, 50),
        has_report=has_report,
    )


@router.get("/{case_id}/report", response_model=RiskReportResponse)
def get_case_report(case_id: str, db: Any = Depends(get_db)):
    """Retrieves the explainable risk report and visual evidence for a case."""
    store = as_store(db)
    report = store.get_latest_risk_report(case_id)
    if not report:
        raise HTTPException(status_code=404, detail="Risk report has not been generated for this case.")

    findings = store.get_case_findings(case_id)
    evidence_data = orchestrator.report_generator.collect_evidence([
        {
            "agent_name": f.agent_name,
            "evidence_json": f.evidence_json,
            "confidence": f.confidence,
            "sub_score": f.sub_score,
        }
        for f in findings
    ])

    annotated_path = settings.ANNOTATED_DIR / f"{case_id}_annotated.png"
    has_annotated = annotated_path.exists() or (store.read_artifact(f"{case_id}_annotated.png") is not None)
    return RiskReportResponse(
        report_id=report.report_id,
        case_id=report.case_id,
        composite_score=report.composite_score,
        risk_tier=report.risk_tier,
        risk_label=orchestrator.risk_model.get_tier_label(report.risk_tier),
        requires_review=report.risk_tier in ["MEDIUM", "HIGH"],
        reasoning_text=report.reasoning_text,
        anomalies=evidence_data["anomalies"],
        confidence_values=evidence_data["confidence_values"],
        annotated_image_path=f"/api/v1/cases/{case_id}/artifacts/overlay" if has_annotated else None,
        generated_at=report.generated_at.isoformat(),
    )


@router.post("/{case_id}/review", response_model=ReviewDecisionResponse)
def submit_human_review(
    case_id: str,
    review_data: ReviewSubmitRequest,
    current_user: Any = Depends(require_roles(["Reviewer", "Administrator"])),
    db: Any = Depends(get_db),
):
    """Submits a human triage decision (APPROVE/REJECT/ESCALATE) with mandatory audit justification."""
    try:
        decision_res = review_manager.submit_decision(
            case_id=case_id,
            reviewer_id=current_user.user_id,
            decision=review_data.decision,
            remarks=review_data.remarks,
            db=db,
        )
        return ReviewDecisionResponse(**decision_res)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
