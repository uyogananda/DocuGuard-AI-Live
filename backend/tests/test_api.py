"""Comprehensive integration tests for all FastAPI REST endpoints.

Tests auth, case creation, document upload, pipeline processing, report retrieval,
human reviewer decisions, admin configuration, ablation runs, and compliance audit logs.
"""

import io
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from backend.app.core.security import create_access_token
from backend.app.db.init_db import init_db
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.models.entities import User


@pytest.fixture(scope="module")
def client():
    """Test client for FastAPI integration testing."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def auth_tokens():
    """Generates valid JWT bearer tokens for each user role."""
    db = SessionLocal()
    init_db(db)
    tokens = {}
    for role in ["Applicant", "Reviewer", "Administrator", "Compliance Officer", "Researcher"]:
        user = db.query(User).filter(User.role == role).first()
        token = create_access_token(subject=user.user_id, role=user.role)
        tokens[role] = f"Bearer {token}"
    db.close()
    return tokens


@pytest.fixture
def dummy_invoice_image() -> bytes:
    """Generates PNG bytes of a simple invoice for upload testing."""
    img = Image.new("RGB", (500, 300), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((30, 30), "INVOICE #INV-API-001", fill=(0, 0, 0))
    draw.text((30, 60), "Subtotal: $500.00", fill=(0, 0, 0))
    draw.text((30, 90), "Tax: $50.00", fill=(0, 0, 0))
    draw.text((30, 120), "Total: $550.00", fill=(0, 0, 0))
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def test_health_endpoint(client):
    """Verify system health check endpoint."""
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "HEALTHY"


def test_root_serves_spa(client):
    """Verify root GET / serves frontend SPA HTML."""
    res = client.get("/")
    assert res.status_code == 200
    assert "Agentic Multimodal AI Framework" in res.text
    assert "<!DOCTYPE html>" in res.text


def test_auth_login_flow(client):
    """Verify login with correct and incorrect credentials."""
    # 1. Correct credentials
    res = client.post(
        "/api/v1/auth/login",
        json={"name": "Reviewer Bob", "password": "reviewer_pass"},
    )
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert data["role"] == "Reviewer"

    # 2. Incorrect credentials
    bad_res = client.post(
        "/api/v1/auth/login",
        json={"name": "Reviewer Bob", "password": "wrong_password"},
    )
    assert bad_res.status_code == 401


def test_end_to_end_case_lifecycle(client, auth_tokens, dummy_invoice_image):
    """Verify complete case workflow: create case -> upload document -> process -> report -> review."""
    # 1. Create Case
    create_res = client.post(
        "/api/v1/cases",
        json={"applicant_ref": "APP-INT-001"},
    )
    assert create_res.status_code == 201
    case_data = create_res.json()
    case_id = case_data["case_id"]

    # 2. Upload Document
    files = {"file": ("test_invoice.png", dummy_invoice_image, "image/png")}
    data = {"doc_type": "invoice"}
    upload_res = client.post(
        f"/api/v1/cases/{case_id}/documents",
        data=data,
        files=files,
    )
    assert upload_res.status_code == 201
    assert upload_res.json()["case_id"] == case_id

    # 3. Check Case Status
    status_res = client.get(f"/api/v1/cases/{case_id}/status")
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "SUBMITTED"

    # 4. Process Case
    proc_res = client.post(f"/api/v1/cases/{case_id}/process")
    assert proc_res.status_code == 200
    proc_data = proc_res.json()
    assert "risk_tier" in proc_data
    assert "composite_score" in proc_data

    # 5. Retrieve Risk Report
    report_res = client.get(f"/api/v1/cases/{case_id}/report")
    assert report_res.status_code == 200
    report_data = report_res.json()
    assert report_data["case_id"] == case_id
    assert "reasoning_text" in report_data
    assert "risk_label" in report_data

    # 6. Submit Human Review Decision (as Reviewer)
    review_res = client.post(
        f"/api/v1/cases/{case_id}/review",
        json={"decision": "APPROVE", "remarks": "Everything verified correctly."},
        headers={"Authorization": auth_tokens["Reviewer"]},
    )
    assert review_res.status_code == 200
    rev_data = review_res.json()
    assert rev_data["decision"] == "APPROVE"
    assert rev_data["reviewer_name"] == "Reviewer Bob"


def test_admin_config_and_ablation(client, auth_tokens):
    """Verify administrator configuration update and ablation run execution."""
    admin_auth = {"Authorization": auth_tokens["Administrator"]}

    # 1. Get Config
    cfg_res = client.get("/api/v1/admin/config", headers=admin_auth)
    assert cfg_res.status_code == 200
    assert "weights" in cfg_res.json()

    # 2. Update Config
    update_res = client.put(
        "/api/v1/admin/config",
        json={"threshold_low": 0.28, "threshold_high": 0.72},
        headers=admin_auth,
    )
    assert update_res.status_code == 200
    assert update_res.json()["thresholds"]["threshold_low"] == 0.28

    # 3. Trigger Batch Evaluation
    eval_res = client.post("/api/v1/admin/evaluate", headers=admin_auth)
    assert eval_res.status_code == 200
    assert "metrics" in eval_res.json()
    run_id = eval_res.json()["run_id"]

    # 4. Fetch Run Metrics
    metrics_res = client.get(f"/api/v1/admin/metrics/{run_id}", headers=admin_auth)
    assert metrics_res.status_code == 200
    assert "precision" in metrics_res.json()["metrics"]

    # 5. Trigger Ablation Study Run
    ablation_res = client.post(
        "/api/v1/admin/ablation",
        json={"disabled_agents": ["visual_forensics"]},
        headers=admin_auth,
    )
    assert ablation_res.status_code == 200
    assert ablation_res.json()["disabled_agents"] == ["visual_forensics"]


def test_compliance_audit_logs(client, auth_tokens):
    """Verify compliance officer report browsing and immutable audit log retrieval."""
    comp_auth = {"Authorization": auth_tokens["Compliance Officer"]}

    # 1. Browse Reports
    rep_res = client.get("/api/v1/compliance/reports", headers=comp_auth)
    assert rep_res.status_code == 200
    assert isinstance(rep_res.json(), list)

    # 2. Browse Audit Logs
    audit_res = client.get("/api/v1/compliance/audit-log", headers=comp_auth)
    assert audit_res.status_code == 200
    logs = audit_res.json()
    assert isinstance(logs, list)
    assert len(logs) > 0  # Should contain review decisions logged from previous tests


def test_demo_case_creation_and_documents(client):
    """Verify 1-click canonical demo case creation and document retrieval."""
    demo_res = client.post("/api/v1/cases/demo/clean")
    assert demo_res.status_code == 201
    data = demo_res.json()
    assert "case_id" in data
    assert data["risk_tier"] == "LOW"
    assert "composite_score" in data
    assert "anomalies" in data

    # Retrieve documents for this demo case
    docs_res = client.get(f"/api/v1/cases/{data['case_id']}/documents")
    assert docs_res.status_code == 200
    docs = docs_res.json()
    assert len(docs) == 1


def test_research_endpoints(client, auth_tokens):
    """Verify research metrics, ablation matrix, samples, and exports."""
    research_auth = {"Authorization": auth_tokens["Researcher"]}

    # 1. Benchmark Metrics
    metrics_res = client.get("/api/v1/research/metrics", headers=research_auth)
    assert metrics_res.status_code == 200
    metrics = metrics_res.json()
    assert "precision" in metrics
    assert "recall" in metrics
    assert "f1_score" in metrics
    assert "auroc" in metrics

    # 2. Ablation Matrix
    ablation_res = client.get("/api/v1/research/ablation", headers=research_auth)
    assert ablation_res.status_code == 200
    ablation_data = ablation_res.json()
    assert len(ablation_data) >= 4

    # 3. Dataset Samples
    samples_res = client.get("/api/v1/research/samples", headers=research_auth)
    assert samples_res.status_code == 200
    samples = samples_res.json()
    assert isinstance(samples, list)
    assert len(samples) > 0

    # 4. JSON Export
    export_json = client.get("/api/v1/research/export?format=json", headers=research_auth)
    assert export_json.status_code == 200
    assert export_json.json()["project"] == "DocuGuard AI"

    # 5. CSV Export
    export_csv = client.get("/api/v1/research/export?format=csv", headers=research_auth)
    assert export_csv.status_code == 200
    assert "Configuration,Accuracy,Precision" in export_csv.text

