"""Pipeline Orchestrator: End-to-End Multi-Agent Processing Pipeline.

Sequences: Ingestion -> Preprocessing -> Layout OCR -> Parallel Multi-Agent
Evidence Generation -> Findings Consolidation -> Evidence Fusion -> Risk Tiering
-> Explainable Report Generation -> Human Review Queueing (backed by MongoDB/SQLite).
"""

import gc
from pathlib import Path
from typing import Any, Dict, List, Optional
from backend.app.agents.arithmetic_agent import ArithmeticAuditAgent
from backend.app.agents.consolidation import AgentFindingsConsolidator
from backend.app.agents.cross_document_agent import CrossDocumentVerificationAgent
from backend.app.agents.forensics_agent import VisualForensicModule
from backend.app.core.logging import logger
from backend.app.db.store import as_store
from backend.app.fusion.fusion_engine import EvidenceFusionEngine, RiskScoringModel
from backend.app.modules.ocr_engine import LayoutOCREngine
from backend.app.modules.preprocessor import DocumentPreprocessor
from backend.app.modules.report_generator import ReportGenerator
from backend.app.modules.review_manager import ReviewManager


class PipelineOrchestrator:
    """Master orchestrator executing the full 10-step multi-agent verification pipeline."""

    def __init__(self):
        self.preprocessor = DocumentPreprocessor()
        self.ocr_engine = LayoutOCREngine()
        self.forensics_agent = VisualForensicModule()
        self.arithmetic_agent = ArithmeticAuditAgent()
        self.cross_doc_agent = CrossDocumentVerificationAgent()
        self.consolidator = AgentFindingsConsolidator()
        self.fusion_engine = EvidenceFusionEngine()
        self.risk_model = RiskScoringModel()
        self.report_generator = ReportGenerator()
        self.review_manager = ReviewManager()

    def process_case(
        self,
        case_id: str,
        db: Any,
        disabled_agents: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Executes the complete multi-agent pipeline for all documents belonging to case_id."""
        disabled = set(disabled_agents or [])
        logger.info(f"Pipeline started for case {case_id}. Disabled agents: {disabled}")

        store = as_store(db)
        case = store.get_case(case_id) if store else None
        if not case:
            raise ValueError(f"Case {case_id} not found.")

        documents = store.get_case_documents(case_id)
        if not documents:
            raise ValueError(f"No documents uploaded for case {case_id}.")

        store.update_case_status(case_id, "PROCESSING")
        store.clear_case_processing_artifacts(case_id)

        try:
            structured_docs: List[Dict[str, Any]] = []
            preprocessed_images: List[Any] = []

            # Step 1 & 2: Ensure local file cached from GridFS (if needed), Preprocess & OCR
            for doc in documents:
                local_file_path = store.ensure_local_file(doc)
                clean_img, quality = self.preprocessor.process(local_file_path)
                preprocessed_images.append(clean_img)

                doc_obj = self.ocr_engine.build_document_object(clean_img, file_path=local_file_path)
                doc_obj["document_id"] = doc.document_id
                structured_docs.append(doc_obj)

                # Store in D2 (EXTRACTION_RESULT)
                store.save_extraction_result(
                    document_id=doc.document_id,
                    case_id=case_id,
                    ocr_text=doc_obj["full_text"],
                    layout_json={
                        "bounding_boxes": doc_obj["bounding_boxes"],
                        "tables": doc_obj["tables"],
                        "key_value_fields": doc_obj["key_value_fields"],
                    },
                    ocr_confidence=doc_obj["ocr_confidence"],
                )

            # Step 3: Run Multi-Agent Evidence Generation
            raw_findings: List[Dict[str, Any]] = []

            # 3.1 Cross-Document Agent
            if "cross_document" not in disabled:
                cross_finding = self.cross_doc_agent.generate_finding(structured_docs)
                raw_findings.append(cross_finding)

            # 3.2 Arithmetic Audit Agent (Evaluates each doc, retains highest severity)
            if "arithmetic_audit" not in disabled:
                arith_findings = [self.arithmetic_agent.generate_finding(d) for d in structured_docs]
                top_arith = max(arith_findings, key=lambda f: f["sub_score"])
                raw_findings.append(top_arith)

            # 3.3 Visual Forensic Agent (Evaluates each image, retains highest severity + persists heatmaps)
            if "visual_forensics" not in disabled:
                vis_findings = []
                for i, (img, doc_obj) in enumerate(zip(preprocessed_images, structured_docs)):
                    finding = self.forensics_agent.generate_finding(img, doc_obj, doc_name=f"{case_id}_{i}")
                    hm_path = finding.get("evidence_json", {}).get("heatmap_path")
                    if hm_path and Path(hm_path).exists():
                        store.save_artifact(
                            artifact_name=Path(hm_path).name,
                            content_bytes=Path(hm_path).read_bytes(),
                            content_type="image/png",
                            metadata={"case_id": case_id, "artifact_type": "ela_heatmap", "doc_index": i},
                        )
                    vis_findings.append(finding)
                top_vis = max(vis_findings, key=lambda f: f["sub_score"])
                raw_findings.append(top_vis)

            # Step 3.4: Consolidate Findings & Persist to Store D3
            consolidated = self.consolidator.consolidate(raw_findings, case_id=case_id, db=store)

            # Step 4: Evidence Fusion & Risk Scoring
            weights = {}
            for name, w in self.fusion_engine.DEFAULT_WEIGHTS.items():
                weights[name] = 0.0 if name in disabled else w

            composite_score, _ = self.fusion_engine.fuse(raw_findings, custom_weights=weights)
            eval_meta = self.risk_model.evaluate_case(composite_score)
            risk_tier = eval_meta["risk_tier"]

            # Step 5: Explainable Report Generation & Store D4 Persistence
            primary_image = preprocessed_images[0] if preprocessed_images else None
            report = self.report_generator.build_report(
                case_id=case_id,
                composite_score=composite_score,
                risk_tier=risk_tier,
                agent_findings=raw_findings,
                document_image=primary_image,
                db=store,
            )

            # Step 6: Human Review Queueing & Final Case Status
            if eval_meta["requires_review"]:
                self.review_manager.queue_for_review(case_id, risk_tier=risk_tier, db=store)
                final_status = "FLAGGED_REVIEW"
            else:
                store.update_case_status(case_id, "AUTO_CLEARED_ROUTINE")
                final_status = "AUTO_CLEARED_ROUTINE"

            logger.info(f"Pipeline finished for case {case_id}: Final Tier={risk_tier}, Score={composite_score}")
            return {
                "case_id": case_id,
                "status": final_status,
                "risk_tier": risk_tier,
                "composite_score": composite_score,
                "report": report,
                "consolidated_findings": consolidated,
            }
        except Exception:
            try:
                store.update_case_status(case_id, "FAILED")
            except Exception:
                pass
            raise
        finally:
            gc.collect()
