"""End-to-End Live Verification Script.

Tests the full lifecycle of the framework:
1. System Health & UI Serving
2. Auth & Role-Based Access Control
3. Ingestion of Genuine Sample -> Verification -> Low Risk Routine Processing
4. Ingestion of Tampered Sample -> Verification -> High Risk Investigation
5. Human Reviewer Adjudication (REJECT) -> Immutable Audit Log Record
6. Compliance Audit Trail Verification
7. Admin Configuration & Ablation Runner
"""

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.db.session import SessionLocal
from backend.app.db.init_db import init_db

def run_e2e_audit():
    print("=== STARTING FULL END-TO-END VERIFICATION AUDIT ===")
    
    # Initialize DB tables & seed accounts
    db = SessionLocal()
    init_db(db)
    db.close()

    with TestClient(app) as client:
        # 1. Health & SPA Root
        res = client.get("/health")
        assert res.status_code == 200 and res.json()["status"] == "HEALTHY", "Health check failed"
        print("  [✓] Health probe: OK")

        res = client.get("/")
        assert res.status_code == 200 and "Agentic Multimodal AI Framework" in res.text, "SPA root failed"
        print("  [✓] SPA Dashboard serving: OK")

        # 2. Authentication
        roles = {
            "Reviewer": ("Reviewer Bob", "reviewer_pass"),
            "Administrator": ("Admin Charlie", "admin_pass"),
            "Compliance Officer": ("Officer Dana", "compliance_pass"),
            "Applicant": ("Applicant Alice", "applicant_pass"),
        }
        tokens = {}
        for role, (user, pwd) in roles.items():
            auth_res = client.post("/api/v1/auth/login", json={"username": user, "password": pwd})
            assert auth_res.status_code == 200, f"Auth failed for {role}: {auth_res.text}"
            tokens[role] = auth_res.json()["access_token"]
        print("  [✓] Role-based authentication (4 roles): OK")

        # 3. Test Genuine Document Ingestion & Verification
        case_res = client.post(
            "/api/v1/cases",
            json={"applicant_ref": "AUDIT-GENUINE-001"},
            headers={"Authorization": f"Bearer {tokens['Applicant']}"}
        )
        assert case_res.status_code == 201
        genuine_case_id = case_res.json()["case_id"]

        sample_genuine = Path("dataset/samples/doc_0001_genuine_inv.jpg")
        with open(sample_genuine, "rb") as f:
            up_res = client.post(
                f"/api/v1/cases/{genuine_case_id}/documents",
                data={"doc_type": "invoice"},
                files={"file": ("doc_0001_genuine_inv.jpg", f, "image/jpeg")},
                headers={"Authorization": f"Bearer {tokens['Applicant']}"}
            )
        assert up_res.status_code == 201

        proc_res = client.post(
            f"/api/v1/cases/{genuine_case_id}/process",
            headers={"Authorization": f"Bearer {tokens['Applicant']}"}
        )
        assert proc_res.status_code == 200
        gen_data = proc_res.json()
        assert gen_data["risk_tier"] == "LOW"
        assert gen_data["risk_label"] == "Low Risk / Eligible for Routine Processing"
        print(f"  [✓] Genuine document verification: Score={gen_data['composite_score']} -> {gen_data['risk_label']}")

        # 4. Test Tampered Document Ingestion & Verification
        case_res2 = client.post(
            "/api/v1/cases",
            json={"applicant_ref": "AUDIT-TAMPERED-002"},
            headers={"Authorization": f"Bearer {tokens['Applicant']}"}
        )
        tampered_case_id = case_res2.json()["case_id"]

        sample_tampered = Path("dataset/samples/doc_0024_tampered_arith.jpg")
        with open(sample_tampered, "rb") as f:
            up_res2 = client.post(
                f"/api/v1/cases/{tampered_case_id}/documents",
                data={"doc_type": "invoice"},
                files={"file": ("doc_0024_tampered_arith.jpg", f, "image/jpeg")},
                headers={"Authorization": f"Bearer {tokens['Applicant']}"}
            )
        assert up_res2.status_code == 201

        proc_res2 = client.post(
            f"/api/v1/cases/{tampered_case_id}/process",
            headers={"Authorization": f"Bearer {tokens['Applicant']}"}
        )
        assert proc_res2.status_code == 200
        tamp_data = proc_res2.json()
        assert tamp_data["risk_tier"] in ["MEDIUM", "HIGH"]
        assert tamp_data["status"] == "FLAGGED_REVIEW"
        print(f"  [✓] Tampered document verification: Score={tamp_data['composite_score']} -> {tamp_data['risk_label']} (Status: {tamp_data['status']})")

        # Check Report Dossier & Artifact Files
        rep_res = client.get(
            f"/api/v1/cases/{tampered_case_id}/report",
            headers={"Authorization": f"Bearer {tokens['Reviewer']}"}
        )
        assert rep_res.status_code == 200
        rep_data = rep_res.json()
        assert rep_data["requires_review"] is True
        assert len(rep_data["reasoning_text"]) > 10
        print(f"  [✓] Explainable Dossier & XAI Rationale: '{rep_data['reasoning_text'][:60]}...'")

        # 5. Human-in-the-Loop Review Desk
        pending_res = client.get(
            "/api/v1/cases/reviews/pending",
            headers={"Authorization": f"Bearer {tokens['Reviewer']}"}
        )
        assert pending_res.status_code == 200
        pending_case_ids = [c["case_id"] for c in pending_res.json()]
        assert tampered_case_id in pending_case_ids
        print("  [✓] HITL Triage Queue: Tampered case present in pending reviews")

        dec_res = client.post(
            f"/api/v1/cases/{tampered_case_id}/review",
            json={"decision": "REJECT", "remarks": "Audit verification: confirmed ELA compression anomaly on spliced total."},
            headers={"Authorization": f"Bearer {tokens['Reviewer']}"}
        )
        assert dec_res.status_code == 200
        assert dec_res.json()["decision"] == "REJECT"
        print("  [✓] Reviewer Decision Adjudication (REJECT): OK")

        # 6. Compliance Audit Log
        audit_res = client.get(
            "/api/v1/compliance/audit-log",
            headers={"Authorization": f"Bearer {tokens['Compliance Officer']}"}
        )
        assert audit_res.status_code == 200
        logs = audit_res.json()
        matched = [l for l in logs if l.get("case_id") == tampered_case_id]
        assert len(matched) > 0
        print(f"  [✓] Immutable Compliance Audit Log (Store D5): Event verified ({matched[0]['event_type']})")

        # 7. Admin Configuration & Ablation
        cfg_res = client.get(
            "/api/v1/admin/config",
            headers={"Authorization": f"Bearer {tokens['Administrator']}"}
        )
        assert cfg_res.status_code == 200
        weights = cfg_res.json()["weights"]
        assert abs(sum(weights.values()) - 1.0) < 1e-4
        print("  [✓] Admin Operational Parameters: Weights sum to 1.0")

        abl_res = client.post(
            "/api/v1/admin/ablation",
            json={"disabled_agents": ["visual_forensics"]},
            headers={"Authorization": f"Bearer {tokens['Administrator']}"}
        )
        assert abl_res.status_code == 200
        assert "metrics" in abl_res.json()
        print("  [✓] Multi-Agent Ablation Matrix execution: OK")

        print("\n=== ALL END-TO-END VERIFICATION CHECKS PASSED PERFECTLY! ===")

if __name__ == "__main__":
    run_e2e_audit()
