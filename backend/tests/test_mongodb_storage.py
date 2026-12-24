"""Integration & unit tests verifying MongoDB Collections + GridFS document persistence."""

import io
from pathlib import Path
import fitz
import mongomock
import mongomock.gridfs
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend.app.core.security import create_access_token
from backend.app.db.store import MongoDataStore, set_mongo_store
from backend.app.main import app


@pytest.fixture
def mongo_client_env(tmp_path: Path, monkeypatch):
    """Configures an isolated in-memory MongoDB + GridFS store for full API verification."""
    mongomock.gridfs.enable_gridfs_integration()
    mock_client = mongomock.MongoClient()
    store = MongoDataStore(client=mock_client, db_name="docuguard_test_db", bucket_name="fs")
    store.init_and_seed()

    # Point upload/annotated/heatmap dirs to isolated temp folders so local disk tests stay clean
    from backend.app.core.config import settings
    from backend.app.api.v1.cases import orchestrator

    up_dir = tmp_path / "uploads"
    hm_dir = tmp_path / "heatmaps"
    ann_dir = tmp_path / "annotated"
    up_dir.mkdir(parents=True, exist_ok=True)
    hm_dir.mkdir(parents=True, exist_ok=True)
    ann_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "UPLOAD_DIR", up_dir)
    monkeypatch.setattr(settings, "HEATMAP_DIR", hm_dir)
    monkeypatch.setattr(settings, "ANNOTATED_DIR", ann_dir)
    monkeypatch.setattr(orchestrator.forensics_agent, "heatmap_dir", hm_dir)
    monkeypatch.setattr(orchestrator.report_generator, "annotated_dir", ann_dir)

    set_mongo_store(store)
    try:
        yield store, tmp_path
    finally:
        set_mongo_store(None)


def _sample_pdf_bytes() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 80), "INVOICE #INV-MONGO-001", fontsize=14)
    page.insert_text((50, 120), "Customer: Priya Nair", fontsize=11)
    page.insert_text((50, 160), "Subtotal: $1,000.00", fontsize=11)
    page.insert_text((50, 185), "Tax: $100.00", fontsize=11)
    page.insert_text((50, 215), "Grand Total: $5,500.00", fontsize=11)
    raw = doc.tobytes()
    doc.close()
    return raw


def _sample_png_bytes() -> bytes:
    img = Image.new("RGB", (600, 360), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((30, 30), "INVOICE #INV-MONGO-PNG", fill=(0, 0, 0))
    draw.text((30, 70), "Subtotal: $400.00  Tax: $40.00  Total: $440.00", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_upload_process_and_gridfs_persistence_roundtrip(mongo_client_env):
    """Verifies uploaded documents, GridFS binaries, pipeline outputs, overlays, and compliance logs persist in MongoDB."""
    store, tmp_path = mongo_client_env

    with TestClient(app) as client:
        # 1. Health reports MongoDB + GridFS active
        h_res = client.get("/health")
        assert h_res.status_code == 200
        h_data = h_res.json()
        assert h_data["database_backend"] == "mongodb"
        assert h_data["gridfs_enabled"] is True

        # 2. Authenticate as Reviewer via MongoDB users collection
        login_res = client.post(
            "/api/v1/auth/login",
            json={"name": "Reviewer Bob", "password": "reviewer_pass"},
        )
        assert login_res.status_code == 200
        reviewer_token = login_res.json()["access_token"]

        officer = store.get_user_by_role("Compliance Officer")
        officer_token = create_access_token(subject=officer.user_id, role=officer.role)

        # 3. Create case in MongoDB
        c_res = client.post("/api/v1/cases", json={"applicant_ref": "APP-MONGO-2026"})
        assert c_res.status_code == 201
        case_id = c_res.json()["case_id"]
        assert store.cases.find_one({"case_id": case_id}) is not None

        # 4. Upload PDF document -> stored directly in MongoDB GridFS
        pdf_bytes = _sample_pdf_bytes()
        u_res = client.post(
            f"/api/v1/cases/{case_id}/documents",
            data={"doc_type": "invoice"},
            files={"file": ("mongo_invoice.pdf", pdf_bytes, "application/pdf")},
        )
        assert u_res.status_code == 201
        u_data = u_res.json()
        assert u_data["storage_backend"] == "mongodb_gridfs"
        assert u_data["filename"] == "mongo_invoice.pdf"
        assert u_data["file_size"] == len(pdf_bytes)
        gridfs_id = u_data["gridfs_id"]
        assert gridfs_id and ObjectId.is_valid(gridfs_id)

        # Verify raw bytes exist verbatim in GridFS fs.files / fs.chunks
        grid_file = store.fs.get(ObjectId(gridfs_id))
        assert grid_file.read() == pdf_bytes
        assert store.documents.find_one({"document_id": u_data["document_id"]})["gridfs_id"] == gridfs_id

        # 5. Simulate ephemeral disk loss (delete cached file) before processing!
        cached_path = Path(u_data["file_path"])
        if cached_path.exists():
            cached_path.unlink()
        assert not cached_path.exists()

        # Process case: must hydrate automatically from MongoDB GridFS!
        p_res = client.post(f"/api/v1/cases/{case_id}/process")
        assert p_res.status_code == 200
        assert p_res.json()["risk_tier"] in ["LOW", "MEDIUM", "HIGH"]

        # Verify ExtractionResult, AgentFinding, and RiskReport saved in MongoDB
        assert store.extraction_results.count_documents({"case_id": case_id}) == 1
        assert store.agent_findings.count_documents({"case_id": case_id}) == 3
        assert store.risk_reports.count_documents({"case_id": case_id}) == 1

        # 6. Simulate local disk wipe of ALL uploads, heatmaps, annotated overlays -> stream cleanly from MongoDB GridFS!
        for folder in ["uploads", "heatmaps", "annotated"]:
            for p in (tmp_path / folder).rglob("*"):
                if p.is_file():
                    p.unlink()

        dl_res = client.get(f"/api/v1/cases/{case_id}/documents/{u_data['document_id']}/file")
        assert dl_res.status_code == 200
        assert dl_res.content == pdf_bytes

        # Render PDF page 1 PNG directly from GridFS stream
        png_res = client.get(f"/api/v1/cases/{case_id}/documents/{u_data['document_id']}/file?render_png=true")
        assert png_res.status_code == 200
        assert png_res.headers["content-type"].startswith("image/png")
        assert png_res.content[:4] == b"\x89PNG"

        # Heatmap streamed from GridFS after local wipe
        hm_res = client.get(f"/api/v1/cases/{case_id}/artifacts/heatmap?doc_index=0")
        assert hm_res.status_code == 200
        assert hm_res.content[:4] == b"\x89PNG"

        # 7. Submit human review if flagged, then inspect Compliance Audit Logs in MongoDB
        status_res = client.get(f"/api/v1/cases/{case_id}/status")
        assert status_res.status_code == 200

        rev_res = client.post(
            f"/api/v1/cases/{case_id}/review",
            json={"decision": "REJECT", "remarks": "Verified via MongoDB GridFS inspection."},
            headers={"Authorization": f"Bearer {reviewer_token}"},
        )
        assert rev_res.status_code == 200
        assert store.review_decisions.count_documents({"case_id": case_id}) == 1

        audit_res = client.get(
            "/api/v1/compliance/audit-log",
            headers={"Authorization": f"Bearer {officer_token}"},
        )
        assert audit_res.status_code == 200
        event_types = {row["event_type"] for row in audit_res.json()}
        assert "DOCUMENT_UPLOADED" in event_types
        assert "HUMAN_REVIEW_DECISION" in event_types


def test_upload_png_validation_and_demo_in_mongodb(mongo_client_env):
    """Verifies file extension guard and canonical demo uploads saving into MongoDB GridFS."""
    store, _ = mongo_client_env
    with TestClient(app) as client:
        c_res = client.post("/api/v1/cases", json={"applicant_ref": "APP-MONGO-VAL"})
        case_id = c_res.json()["case_id"]

        # Reject invalid extension
        bad_res = client.post(
            f"/api/v1/cases/{case_id}/documents",
            data={"doc_type": "invoice"},
            files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        )
        assert bad_res.status_code == 400

        # Accept valid PNG and persist into MongoDB GridFS
        ok_res = client.post(
            f"/api/v1/cases/{case_id}/documents",
            data={"doc_type": "invoice"},
            files={"file": ("clean.png", _sample_png_bytes(), "image/png")},
        )
        assert ok_res.status_code == 201
        assert ok_res.json()["storage_backend"] == "mongodb_gridfs"

        # Demo case endpoint stores demo sample bytes in GridFS too
        demo_res = client.post("/api/v1/cases/demo/clean")
        assert demo_res.status_code == 201
        demo_docs = store.get_case_documents(demo_res.json()["case_id"])
        assert len(demo_docs) == 1
        assert demo_docs[0].storage_backend == "mongodb_gridfs"
        assert store.fs.exists(ObjectId(demo_docs[0].gridfs_id))
