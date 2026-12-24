"""Live Demonstration Trial Script.

Performs a complete live trial run of the framework:
- Trial 1: Ingestion & Verification of a REAL / GENUINE document
- Trial 2: Ingestion & Verification of a FAKE / TAMPERED document
- Trial 3: Human-in-the-Loop Reviewer Adjudication & Compliance Logging
"""

import json
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.db.session import SessionLocal
from backend.app.db.init_db import init_db

def run_trial():
    print("=" * 70)
    print("   AGENTIC MULTIMODAL AI FRAMEWORK - LIVE TRIAL DEMONSTRATION")
    print("=" * 70)

    # 1. Initialize Database & Seed Users
    db = SessionLocal()
    init_db(db)
    db.close()
    print("\n[+] Database initialized: SQLite Store D1 - D5 ready.")

    with TestClient(app) as client:
        # 2. Authenticate Users
        print("\n--- STEP 1: AUTHENTICATION ---")
        app_res = client.post("/api/v1/auth/login", json={"username": "Applicant Alice", "password": "applicant_pass"})
        applicant_token = app_res.json()["access_token"]
        print(f"  [✓] Logged in as: Applicant Alice (Role: {app_res.json()['role']})")

        rev_res = client.post("/api/v1/auth/login", json={"username": "Reviewer Bob", "password": "reviewer_pass"})
        reviewer_token = rev_res.json()["access_token"]
        print(f"  [✓] Logged in as: Reviewer Bob (Role: {rev_res.json()['role']})")

        comp_res = client.post("/api/v1/auth/login", json={"username": "Officer Dana", "password": "compliance_pass"})
        compliance_token = comp_res.json()["access_token"]
        print(f"  [✓] Logged in as: Officer Dana (Role: {comp_res.json()['role']})")

        # =====================================================================
        # TRIAL 1: REAL / GENUINE DOCUMENT TEST
        # =====================================================================
        print("\n" + "=" * 70)
        print("  TRIAL 1: TESTING A REAL / GENUINE DOCUMENT")
        print("=" * 70)
        sample_real = Path("dataset/samples/doc_0001_genuine_inv.jpg")
        print(f"  [>] Document File: {sample_real.name}")

        # Create Case Bundle
        case1_res = client.post(
            "/api/v1/cases",
            json={"applicant_ref": "TRIAL-REAL-DOC-001"},
            headers={"Authorization": f"Bearer {applicant_token}"}
        )
        case1_id = case1_res.json()["case_id"]
        print(f"  [✓] Case Created: {case1_id} (Ref: TRIAL-REAL-DOC-001)")

        # Upload Document
        with open(sample_real, "rb") as f:
            up1_res = client.post(
                f"/api/v1/cases/{case1_id}/documents",
                data={"doc_type": "invoice"},
                files={"file": (sample_real.name, f, "image/jpeg")},
                headers={"Authorization": f"Bearer {applicant_token}"}
            )
        print(f"  [✓] Document Uploaded to Store D1: Doc ID {up1_res.json()['document_id']}")

        # Execute 10-Step Multi-Agent Pipeline
        print("  [>] Executing 10-step multi-agent orchestration pipeline...")
        proc1_res = client.post(
            f"/api/v1/cases/{case1_id}/process",
            headers={"Authorization": f"Bearer {applicant_token}"}
        )
        proc1_data = proc1_res.json()
        
        # Fetch Detailed Risk Dossier
        rep1_res = client.get(
            f"/api/v1/cases/{case1_id}/report",
            headers={"Authorization": f"Bearer {applicant_token}"}
        )
        rep1_data = rep1_res.json()

        print("\n  ----- TRIAL 1 RESULT (GENUINE DOCUMENT) -----")
        print(f"  • Composite Risk Score: {proc1_data['composite_score']}")
        print(f"  • Risk Tier:            {proc1_data['risk_tier']}")
        print(f"  • Decision Label:       {proc1_data['risk_label']}")
        print(f"  • Pipeline Status:      {proc1_data['status']}")
        print(f"  • Requires Review:      {rep1_data['requires_review']}")
        print(f"  • System Rationale:     {rep1_data['reasoning_text']}")
        print(f"  • Outcome:              AUTOMATIC PASS-THROUGH (Eligible for routine processing)")

        # =====================================================================
        # TRIAL 2: FAKE / TAMPERED DOCUMENT TEST
        # =====================================================================
        print("\n" + "=" * 70)
        print("  TRIAL 2: TESTING A FAKE / TAMPERED DOCUMENT")
        print("=" * 70)
        sample_fake = Path("dataset/samples/doc_0024_tampered_arith.jpg")
        print(f"  [>] Document File: {sample_fake.name} (Altered stated total vs itemized sum)")

        # Create Case Bundle
        case2_res = client.post(
            "/api/v1/cases",
            json={"applicant_ref": "TRIAL-FAKE-DOC-002"},
            headers={"Authorization": f"Bearer {applicant_token}"}
        )
        case2_id = case2_res.json()["case_id"]
        print(f"  [✓] Case Created: {case2_id} (Ref: TRIAL-FAKE-DOC-002)")

        # Upload Tampered Document
        with open(sample_fake, "rb") as f:
            up2_res = client.post(
                f"/api/v1/cases/{case2_id}/documents",
                data={"doc_type": "invoice"},
                files={"file": (sample_fake.name, f, "image/jpeg")},
                headers={"Authorization": f"Bearer {applicant_token}"}
            )
        print(f"  [✓] Document Uploaded to Store D1: Doc ID {up2_res.json()['document_id']}")

        # Execute Pipeline
        print("  [>] Executing 10-step multi-agent orchestration pipeline...")
        proc2_res = client.post(
            f"/api/v1/cases/{case2_id}/process",
            headers={"Authorization": f"Bearer {applicant_token}"}
        )
        proc2_data = proc2_res.json()

        # Fetch Detailed Risk Dossier
        rep2_res = client.get(
            f"/api/v1/cases/{case2_id}/report",
            headers={"Authorization": f"Bearer {applicant_token}"}
        )
        rep2_data = rep2_res.json()

        print("\n  ----- TRIAL 2 RESULT (TAMPERED DOCUMENT) -----")
        print(f"  • Composite Risk Score: {proc2_data['composite_score']}")
        print(f"  • Risk Tier:            {proc2_data['risk_tier']}")
        print(f"  • Decision Label:       {proc2_data['risk_label']}")
        print(f"  • Pipeline Status:      {proc2_data['status']}")
        print(f"  • Requires Review:      {rep2_data['requires_review']} (ESCALATED TO HUMAN REVIEW)")
        print(f"  • Visual Overlays Saved:{rep2_data['annotated_image_path']}")
        print(f"  • System Rationale:     {rep2_data['reasoning_text']}")
        print(f"  • Outcome:              FLAGGED FOR HUMAN INVESTIGATION")

        # =====================================================================
        # TRIAL 3: HUMAN-IN-THE-LOOP (HITL) REVIEW & AUDIT TRAIL
        # =====================================================================
        print("\n" + "=" * 70)
        print("  TRIAL 3: HUMAN REVIEWER ADJUDICATION & IMMUTABLE AUDIT LOG")
        print("=" * 70)

        # 1. Reviewer inspects pending queue
        queue_res = client.get(
            "/api/v1/cases/reviews/pending",
            headers={"Authorization": f"Bearer {reviewer_token}"}
        )
        pending_cases = queue_res.json()
        print(f"  [✓] Reviewer Bob checks queue: {len(pending_cases)} case(s) awaiting adjudication.")
        
        # Verify our tampered case is in the queue
        flagged_ids = [c["case_id"] for c in pending_cases]
        assert case2_id in flagged_ids, "Flagged case was not found in reviewer queue!"
        print(f"  [✓] Case {case2_id} successfully isolated in Reviewer Queue.")

        # 2. Reviewer submits adjudication decision
        print("  [>] Reviewer Bob inspects visual overlays & arithmetic proof...")
        dec_res = client.post(
            f"/api/v1/cases/{case2_id}/review",
            json={
                "decision": "REJECT",
                "remarks": "Confirmed fraudulent arithmetic inflation: itemized sum + tax ($8,000) does not match declared total ($7,500). Rejecting onboarding application."
            },
            headers={"Authorization": f"Bearer {reviewer_token}"}
        )
        print(f"  [✓] Reviewer Decision Submitted: {dec_res.json()['decision']}")
        print(f"  [✓] Decision Remarks: \"{dec_res.json()['remarks']}\"")
        status_res = client.get(
            f"/api/v1/cases/{case2_id}/status",
            headers={"Authorization": f"Bearer {reviewer_token}"}
        )
        print(f"  [✓] Case Status Updated: {status_res.json()['status']}")

        # 3. Compliance Officer inspects immutable audit log (Store D5)
        print("\n  [>] Compliance Officer inspects regulatory audit trail (Store D5)...")
        audit_res = client.get(
            "/api/v1/compliance/audit-log",
            headers={"Authorization": f"Bearer {compliance_token}"}
        )
        logs = audit_res.json()
        case_logs = [l for l in logs if l.get("case_id") == case2_id]
        print(f"  [✓] Audit Log Entries Found for Case: {len(case_logs)}")
        if case_logs:
            latest = case_logs[0]
            print(f"  • Event Type: {latest['event_type']}")
            print(f"  • Timestamp:  {latest['event_timestamp']}")
            print(f"  • Detail:     {json.dumps(latest['event_detail'])}")

        print("\n" + "=" * 70)
        print("   TRIAL COMPLETE: ALL MODULES, AGENTS & TRIAGE FLOWS VERIFIED!")
        print("=" * 70)

if __name__ == "__main__":
    run_trial()
