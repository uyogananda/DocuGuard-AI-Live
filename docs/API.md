# REST API Reference & Specification

**Base URL:** `http://localhost:8000/api/v1`  
**Interactive Docs:** `http://localhost:8000/docs` (Swagger UI) / `http://localhost:8000/redoc` (ReDoc)  

All requests and responses use standard `application/json` formatting unless otherwise specified (e.g., multipart document upload).

---

## 1. Authentication & Security

All protected endpoints require a JWT Bearer token in the `Authorization` HTTP header:
```http
Authorization: Bearer <access_token>
```

### Seed Accounts (Pre-configured for local evaluation)
| Role | Username | Password |
| :--- | :--- | :--- |
| **Reviewer** | `Reviewer Bob` | `reviewer_pass` |
| **Administrator** | `Admin Charlie` | `admin_pass` |
| **Compliance Officer** | `Officer Dana` | `compliance_pass` |
| **Applicant** | `Applicant Alice` | `applicant_pass` |

---

## 2. API Endpoints Catalog

### 2.1 Authentication (`/auth`)

#### `POST /api/v1/auth/login`
Authenticates a user and returns an access token with their assigned role.

- **Request Body:**
```json
{
  "username": "Reviewer Bob",
  "password": "reviewer_pass"
}
```
- **Response `200 OK`:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "role": "Reviewer",
  "user_id": "usr-reviewer-001"
}
```

---

### 2.2 Case Management & Processing (`/cases`)

#### `POST /api/v1/cases`
Creates a new verification case bundle.
- **Request Body:**
```json
{
  "applicant_ref": "APP-2026-0042"
}
```
- **Response `201 Created`:**
```json
{
  "case_id": "case-9411d31e-450a-48d6-a4c3-fc148cb0bbbe",
  "applicant_ref": "APP-2026-0042",
  "status": "SUBMITTED",
  "created_at": "2026-09-29T16:45:00.000Z"
}
```

#### `POST /api/v1/cases/{case_id}/documents`
Uploads a document (PDF, PNG, JPG) to Store D1 and attaches it to the case.
- **Content-Type:** `multipart/form-data`
- **Form Parameters:**
  - `doc_type` (string): `invoice`, `salary_slip`, `bank_statement`, `id_card`.
  - `file` (binary file): Document payload.
- **Response `201 Created`:**
```json
{
  "doc_id": "doc-a1b2c3d4",
  "case_id": "case-9411d31e-450a-48d6-a4c3-fc148cb0bbbe",
  "doc_type": "invoice",
  "file_path": "data/uploads/case-9411.../invoice.jpg",
  "file_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
}
```

#### `POST /api/v1/cases/{case_id}/process`
Triggers the end-to-end 10-step multi-agent orchestration pipeline.
- **Response `200 OK`:**
```json
{
  "case_id": "case-9411d31e-450a-48d6-a4c3-fc148cb0bbbe",
  "status": "PROCESSED",
  "composite_score": 0.84,
  "risk_tier": "HIGH",
  "risk_label": "High Risk / Requires Investigation",
  "report_id": "rep-c8d9e0f1"
}
```

#### `GET /api/v1/cases/{case_id}/report`
Fetches the explainable risk dossier, localized bounding boxes, and natural language rationale.
- **Response `200 OK`:**
```json
{
  "report_id": "rep-c8d9e0f1",
  "case_id": "case-9411d31e-450a-48d6-a4c3-fc148cb0bbbe",
  "composite_score": 0.84,
  "risk_tier": "HIGH",
  "risk_label": "High Risk / Requires Investigation",
  "annotated_image_url": "/static/annotated/rep-c8d9e0f1.png",
  "heatmap_url": "/static/heatmaps/rep-c8d9e0f1.png",
  "explanation": "High Risk / Requires Investigation: Significant visual forgery artifacts detected via Error Level Analysis (score: 0.85). Arithmetic discrepancy detected: calculated total ($850.00) differs from declared total ($1,250.00) by $400.00.",
  "findings_breakdown": {
    "visual_forensics": {
      "score": 0.85,
      "ela_anomaly": true,
      "splicing_detected": true
    },
    "arithmetic_audit": {
      "score": 0.80,
      "discrepancy_amount": 400.0,
      "relative_error": 0.32
    },
    "cross_document": {
      "score": 0.0,
      "name_similarity": 1.0
    }
  },
  "created_at": "2026-09-29T16:45:10.000Z"
}
```

---

### 2.3 Human-in-the-Loop Review Desk (`/cases`)

#### `GET /api/v1/cases/reviews/pending`
Returns all cases queued for human review (Medium and High risk tiers).
- **Required Role:** `Reviewer` or `Administrator`
- **Response `200 OK`:**
```json
[
  {
    "case_id": "case-9411d31e-450a-48d6-a4c3-fc148cb0bbbe",
    "applicant_ref": "APP-2026-0042",
    "risk_tier": "HIGH",
    "composite_score": 0.84,
    "created_at": "2026-09-29T16:45:00.000Z"
  }
]
```

#### `POST /api/v1/cases/{case_id}/review`
Submits an authoritative human adjudication verdict to Store D5.
- **Required Role:** `Reviewer` or `Administrator`
- **Request Body:**
```json
{
  "decision": "REJECT",
  "remarks": "Confirmed digital copy-paste manipulation on total field using ELA gradient overlay."
}
```
- **Response `200 OK`:**
```json
{
  "review_id": "rev-12345678",
  "case_id": "case-9411d31e-450a-48d6-a4c3-fc148cb0bbbe",
  "reviewer_id": "usr-reviewer-001",
  "decision": "REJECT",
  "remarks": "Confirmed digital copy-paste manipulation on total field using ELA gradient overlay.",
  "recorded_at": "2026-09-29T16:46:00.000Z"
}
```

---

### 2.4 Administration & Ablation Benchmarking (`/admin`)

#### `GET /api/v1/admin/config`
Retrieves current risk weights and operational thresholds.
- **Required Role:** `Administrator`
- **Response `200 OK`:**
```json
{
  "weights": {
    "weight_forensic": 0.35,
    "weight_arithmetic": 0.35,
    "weight_cross_doc": 0.30
  },
  "thresholds": {
    "threshold_low": 0.30,
    "threshold_high": 0.70
  }
}
```

#### `PUT /api/v1/admin/config`
Updates operational parameters in real time.
- **Required Role:** `Administrator`
- **Request Body:**
```json
{
  "weight_forensic": 0.40,
  "weight_arithmetic": 0.30,
  "weight_cross_doc": 0.30,
  "threshold_low": 0.28,
  "threshold_high": 0.68
}
```

#### `POST /api/v1/admin/evaluate`
Triggers an automated evaluation benchmark across the ground-truth dataset.
- **Required Role:** `Administrator`
- **Response `200 OK`:**
```json
{
  "run_id": "run-batch-20260929-1658",
  "total_samples": 40,
  "metrics": {
    "precision": 0.947,
    "recall": 0.900,
    "f1_score": 0.923,
    "fpr": 0.050,
    "fnr": 0.100,
    "avg_latency_ms": 142.5
  }
}
```

#### `POST /api/v1/admin/ablation`
Executes an ablation experiment disabling specific agents.
- **Required Role:** `Administrator`
- **Request Body:**
```json
{
  "disabled_agents": ["visual_forensics"]
}
```
- **Response `200 OK`:**
```json
{
  "disabled_agents": ["visual_forensics"],
  "active_agents": ["arithmetic_audit", "cross_document"],
  "metrics": {
    "f1_score": 0.762,
    "f1_drop": -0.161
  }
}
```

---

### 2.5 Regulatory Compliance & Audit Log (`/compliance`)

#### `GET /api/v1/compliance/audit-log`
Returns an immutable, chronologically ordered log of system actions and human reviewer decisions.
- **Required Role:** `Compliance Officer` or `Administrator`
- **Query Parameters:**
  - `limit` (integer, default 50)
- **Response `200 OK`:**
```json
[
  {
    "log_id": "log-001",
    "event_type": "HUMAN_REVIEW_DECISION",
    "user_id": "usr-reviewer-001",
    "case_id": "case-9411d31e-450a-48d6-a4c3-fc148cb0bbbe",
    "timestamp": "2026-09-29T16:46:00.000Z",
    "details": {
      "decision": "REJECT",
      "remarks": "Confirmed digital copy-paste manipulation on total field using ELA gradient overlay."
    }
  }
]
```

---

## 3. End-to-End `curl` Workflow Example

```bash
# 1. Login
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"Reviewer Bob","password":"reviewer_pass"}' | jq -r .access_token)

# 2. Create Case
CASE_ID=$(curl -s -X POST http://localhost:8000/api/v1/cases \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"applicant_ref":"APP-DEMO-001"}' | jq -r .case_id)

# 3. Upload Document
curl -s -X POST http://localhost:8000/api/v1/cases/$CASE_ID/documents \
  -H "Authorization: Bearer $TOKEN" \
  -F "doc_type=invoice" \
  -F "file=@dataset/samples/doc_0021_tampered_splice.jpg"

# 4. Trigger Processing Pipeline
curl -s -X POST http://localhost:8000/api/v1/cases/$CASE_ID/process \
  -H "Authorization: Bearer $TOKEN"

# 5. Fetch Risk Report Dossier
curl -s -X GET http://localhost:8000/api/v1/cases/$CASE_ID/report \
  -H "Authorization: Bearer $TOKEN" | jq .
```
