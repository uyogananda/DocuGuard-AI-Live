# System Architecture & Technical Specification

**Project Title:** Agentic Multimodal AI Framework for Explainable Document Fraud Detection and Risk Assessment  
**Author:** Final Year Engineering Team (CSM 2, Batch 02)  
**Academic Institution:** Siddhartha Institute of Science and Technology (Autonomous)  

---

## 1. Executive Summary & Architectural Philosophy

Document fraud verification in high-throughput enterprise environments (banking, micro-finance, insurance, regulatory onboarding) is bottlenecked by fragmented, single-vector inspection tools. Traditional systems rely either on brittle, rule-based heuristics or opaque deep learning classifiers that output binary labels without visual or arithmetic justification.

This framework introduces an **Agentic Multimodal AI Framework** that fuses three complementary, orthogonal vectors of document integrity:
1. **Visual Forensics:** Error Level Analysis (ELA) compression gradients, local noise variance, and font height irregularities.
2. **Arithmetic & Logical Consistency:** Deterministic reconstruction and cross-checking of line-item summations, subtotal/tax relations, and balance logic.
3. **Cross-Document Identity Verification:** Entity resolution, normalization, and fuzzy string similarity across disparate identity and financial proofs within a case bundle.

### Core Non-Negotiable Axiom
> **The system produces an evidence-backed risk assessment, never a legal determination of fraud.**
> - Risk tier `< 0.30`: **"Low Risk / Eligible for Routine Processing"**
> - Risk tier `0.30 - 0.70`: **"Medium Risk / Requires Review"**
> - Risk tier `> 0.70`: **"High Risk / Requires Investigation"**
> - Terms such as *"Fraud Detected"* or *"Auto-Approved"* are strictly prohibited at all architectural layers.

---

## 2. High-Level Design (HLD) & Component Topology

```mermaid
flowchart TD
    subgraph ClientLayer ["Client & Ingestion Layer"]
        UI["Web Single Page Application (SPA)\n7-Screen Role-Based Interface"]
        API_GW["FastAPI Gateway / Router (/api/v1)"]
    end

    subgraph StorageLayer ["Persistence Layer (Store D1 - D5)"]
        D1[("Store D1: Raw Document Repository\n(File System / GCS)")]
        D2[("Store D2: Extracted Text & Layout Data\n(SQLite / PostgreSQL)")]
        D3[("Store D3: Multi-Agent Findings Store\n(Normalized Schema)")]
        D4[("Store D4: Risk Reports & Localized Overlays\n(Dossier Store)")]
        D5[("Store D5: Immutable Compliance Audit Trail\n(Write-Only Log)")]
    end

    subgraph Pipeline ["10-Step Processing Pipeline"]
        M1["1.0 Preprocessing Engine\n(Deskew, Bilateral Denoise, CLAHE)"]
        M2["2.0 OCR & Layout Intelligence\n(Word Bounding Boxes & Table Extraction)"]
        
        subgraph MultiAgentCore ["3.0 Multi-Agent Verification Suite"]
            A1["Agent 3.1: Cross-Document Agent\n(Fuzzy String Matching & Identity Alignment)"]
            A2["Agent 3.2: Arithmetic Audit Agent\n(Line Items & Tax Summation)"]
            A3["Agent 3.3: Visual Forensic Module\n(ELA, Noise Variance, Font Anomalies)"]
        end

        M4["3.4 Findings Consolidation\n(Structured Aggregation into Store D3)"]
        M5["4.0 Evidence Fusion & Scoring Engine\n(Calibrated Weighted Linear Combination)"]
        M6["5.0 Report & Explanation Generator\n(Bounding Box Overlays & XAI Rationale)"]
        M7["6.0 Human Review Manager (HITL)\n(Triage Queue: APPROVE, REJECT, ESCALATE)"]
        M8["7.0 Admin & Evaluation Service\n(Ablation Testing & Benchmark Metrics)"]
    end

    UI -->|Case Submission & Review| API_GW
    API_GW --> M1
    M1 -->|Normalized Bitmap| D1
    M1 --> M2
    M2 -->|Structured Tokens & Tables| D2
    D2 --> MultiAgentCore
    D1 --> A3
    A1 & A2 & A3 --> M4
    M4 -->|Persist Findings| D3
    M4 --> M5
    M5 -->|Composite Score & Tier| M6
    M6 -->|Persist Dossier| D4
    M6 --> M7
    M7 -->|Log Decision| D5
    M8 -->|Benchmark Evaluation| M5
```

---

## 3. Data Flow Diagrams (DFD)

### 3.1 DFD Level 0 (Context Level)
The environment consists of four distinct user actors interacting with the central system boundary:
- **Applicant:** Submits document bundles (invoices, payslips, bank statements, IDs) under a case reference.
- **Reviewer:** Inspects Medium and High-risk cases in the HITL triage queue and submits authoritative review decisions (`APPROVE`, `REJECT`, `ESCALATE`).
- **Administrator:** Configures risk weights, decision thresholds, and initiates ablation/benchmarking jobs.
- **Compliance Officer:** Audits immutable decision logs, risk distributions, and forensic trails for regulatory verification.

### 3.2 DFD Level 1 (Pipeline Decomposition)
1. **Document Ingestion:** Input file is validated, assigned a UUID, and stored in `data/uploads/{case_id}/` (Store D1).
2. **Image Preprocessing:** PDFs are rasterized at 300 DPI (`pymupdf`). Images undergo contour-based deskewing, bilateral filtering (retaining edge crispness while removing noise), and CLAHE contrast normalization.
3. **Layout & Text Extraction:** Tokens with pixel-coordinate bounding boxes `[x, y, w, h]` and table rows/columns are extracted via morphological kernel filtering.
4. **Autonomous Agent Analysis:** The preprocessed image and OCR tokens are dispatched to Agents 3.1, 3.2, and 3.3 in parallel or sequential pipeline mode.
5. **Consolidation & Evidence Fusion:** Findings are normalized, validated against operational bounds, and fused into a single continuous score $S \in [0.0, 1.0]$.
6. **Risk Report Generation:** Natural language rationales are synthesized and localized color-coded bounding boxes are drawn on the original image (Store D4).
7. **Triage Routing:** If $S \ge 0.30$, the case enters the pending Human-in-the-Loop review queue. If $S < 0.30$, it is routed to routine processing.

### 3.3 DFD Level 2 (Multi-Agent Forensics & Evidence Fusion)

```mermaid
sequenceDiagram
    autonumber
    participant Orch as Pipeline Orchestrator
    participant Prep as Module 1.0 Preprocessor
    participant OCR as Module 2.0 OCR Engine
    participant Agt31 as Agent 3.1 Cross-Doc
    participant Agt32 as Agent 3.2 Arithmetic
    participant Agt33 as Agent 3.3 Visual Forensic
    participant Consol as Module 3.4 Consolidation
    participant Fusion as Module 4.0 Fusion Engine
    participant Report as Module 5.0 Report Gen
    participant DB as Relational Database (D2-D5)

    Orch->>Prep: process_document(raw_file)
    Prep-->>Orch: preprocessed_image_path, sharpness_score
    Orch->>OCR: extract_layout_and_text(preprocessed_image_path)
    OCR-->>Orch: tokens, tables, key_values
    
    par Multi-Agent Parallel Execution
        Orch->>Agt31: verify_bundle(case_docs, key_values)
        Agt31-->>Orch: CrossDocFinding (name_similarity, id_match)
    and
        Orch->>Agt32: audit_calculations(tables, key_values)
        Agt32-->>Orch: ArithmeticFinding (sum_discrepancy, rel_error)
    and
        Orch->>Agt33: analyze_image(preprocessed_image_path)
        Agt33-->>Orch: VisualFinding (ela_score, noise_variance, font_variance)
    end

    Orch->>Consol: consolidate_findings(case_id, findings)
    Consol->>DB: Persist to AGENT_FINDING (Store D3)
    Consol-->>Orch: structured_findings

    Orch->>Fusion: fuse_evidence(structured_findings, weights, thresholds)
    Fusion-->>Orch: composite_score, risk_tier

    Orch->>Report: generate_dossier(case_id, composite_score, risk_tier, findings)
    Report->>DB: Persist to RISK_REPORT (Store D4)
    Report-->>Orch: report_id, annotated_image_path, heatmap_path
```

---

## 4. Mathematical Formulations & Algorithmic Modules

### 4.1 Module 3.1: Cross-Document Entity Resolution
For any two documents $D_a, D_b$ in a case bundle containing candidate name strings $N_a, N_b$:
1. **Normalization:** Remove honorifics and titles (`Mr`, `Mrs`, `Dr`, `Shri`), eliminate non-alphanumeric characters, and convert to lowercase.
2. **Fuzzy String Matching:** Compute normalized Levenshtein token similarity:
   $$\text{Sim}(N_a, N_b) = \frac{|N_a| + |N_b| - \text{Levenshtein}(N_a, N_b)}{|N_a| + |N_b|}$$
3. **Risk Contribution:** If $\text{Sim} < \tau_{cross}$ (default $0.80$):
   $$s_{cross} = 1.0 - \text{Sim}(N_a, N_b)$$
   Otherwise, $s_{cross} = 0.0$.

### 4.2 Module 3.2: Arithmetic Audit Consistency
For an invoice or payslip with line items $\{L_1, L_2, \dots, L_k\}$, reported subtotal $T_{sub}$, reported tax $T_{tax}$, and reported total $T_{total}$:
1. **Expected Total Computation:**
   $$T_{calc} = \sum_{i=1}^k L_i + T_{tax}$$
2. **Relative Discrepancy Error:**
   $$\delta_{rel} = \frac{|T_{calc} - T_{total}|}{\max(T_{total}, 1.0)}$$
3. **Risk Mapping:**
   $$s_{arithmetic} = \begin{cases} 0.0 & \text{if } \delta_{rel} \le 0.01 \\ \min\left(1.0, \frac{\delta_{rel}}{0.20}\right) & \text{if } \delta_{rel} > 0.01 \end{cases}$$

### 4.3 Module 3.3: Visual Forensics & Error Level Analysis (ELA)
1. **JPEG Error Level Analysis (ELA):**
   - Resave input bitmap $I$ as temporary JPEG $I_{resaved}$ at compression quality $Q=90$.
   - Compute absolute pixel difference across all color channels:
     $$\Delta(x, y) = |I(x, y) - I_{resaved}(x, y)|$$
   - Amplify difference by scale factor $\alpha = 15$:
     $$E(x, y) = \min(255, \Delta(x, y) \cdot 15)$$
   - High local variation in $E(x, y)$ indicates that regions were saved under differing compression histories (digital splicing or copy-paste forgery).
2. **High-Frequency Noise Residual Variance:**
   - Compute discrete Laplacian of grayscale image:
     $$L(x, y) = \nabla^2 I_{gray}(x, y)$$
   - Divide document into an $8 \times 8$ uniform grid; calculate local variance $\sigma_j^2 = \text{Var}(L_j)$ for each cell $j$.
   - Compute coefficient of variation of noise across cells:
     $$CV_{noise} = \frac{\text{std}(\sigma^2)}{\text{mean}(\sigma^2)}$$
3. **Composite Forensic Score:**
   $$s_{forensic} = \max(s_{ela}, s_{noise}, s_{font})$$

### 4.4 Module 4.0: Calibrated Evidence Fusion
Given agent risk scores $\mathbf{s} = (s_{forensic}, s_{arithmetic}, s_{cross})$ and administrator-configured weights $\mathbf{w} = (w_{forensic}, w_{arithmetic}, w_{cross})$:
1. **Weighted Linear Combination:**
   $$S_{composite} = \frac{\sum_{i \in \text{Active}} w_i \cdot s_i}{\sum_{i \in \text{Active}} w_i}, \quad S_{composite} \in [0.0, 1.0]$$
2. **Risk Tier Assignment:**
   $$\text{Tier} = \begin{cases} \text{LOW} & \text{if } S_{composite} < 0.30 \\ \text{MEDIUM} & \text{if } 0.30 \le S_{composite} \le 0.70 \\ \text{HIGH} & \text{if } S_{composite} > 0.70 \end{cases}$$

---

## 5. Storage Architecture (Stores D1 through D5)

| Store | Purpose | Underlying Tech | Key Schema / Path | Retention / Mutability |
| :--- | :--- | :--- | :--- | :--- |
| **D1** | Raw & Preprocessed Documents | Local FS / GCS | `data/uploads/{case_id}/`, `data/preprocessed/` | Read-only after ingestion |
| **D2** | OCR Tokens & Layout Data | SQLite / PostgreSQL | `EXTRACTION_RESULT` table | Append-only per processing run |
| **D3** | Multi-Agent Findings Store | SQLite / PostgreSQL | `AGENT_FINDING` table | Append-only per agent run |
| **D4** | Risk Reports & Overlays | DB + Image FS | `RISK_REPORT` table + `data/annotated/` | Immutable once generated |
| **D5** | Regulatory Audit Log | SQLite / PostgreSQL | `AUDIT_LOG` & `REVIEW_DECISION` | **Strictly Immutable / Append-Only** |

---

## 6. Human-in-the-Loop (HITL) Review State Machine

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED: Case Ingestion
    SUBMITTED --> PROCESSING: Trigger Pipeline
    PROCESSING --> SCORED: Evidence Fusion

    SCORED --> LOW_ROUTINE: Score < 0.30
    SCORED --> PENDING_REVIEW: Score >= 0.30

    state PENDING_REVIEW {
        [*] --> IN_QUEUE: Triage Assigned
        IN_QUEUE --> INSPECTING: Reviewer Inspects Dossier
        INSPECTING --> DECIDED: Submit Determination
    }

    DECIDED --> APPROVED: Reviewer APPROVE
    DECIDED --> REJECTED: Reviewer REJECT
    DECIDED --> ESCALATED: Reviewer ESCALATE

    LOW_ROUTINE --> [*]
    APPROVED --> [*]
    REJECTED --> [*]
    ESCALATED --> [*]
```
- Every state transition and decision in `PENDING_REVIEW` triggers a cryptographically timestamped row entry into Store `D5` (`AUDIT_LOG`).
