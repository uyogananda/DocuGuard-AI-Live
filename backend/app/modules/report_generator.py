"""Module 5.0: Explainability & Audit Report Generation.

Compiles multi-agent evidence, anomaly coordinates, and risk tiers into an auditable,
human-readable report with visual bounding-box overlays and natural-language rationale.
Enforces non-negotiable risk assessment wording constraints.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import cv2
import numpy as np
from PIL import Image
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.db.store import as_store


class ReportGenerator:
    """Module 5.0: Generates structured, explainable audit dossiers."""

    def __init__(self, annotated_dir: Path = settings.ANNOTATED_DIR):
        self.annotated_dir = Path(annotated_dir)
        self.annotated_dir.mkdir(parents=True, exist_ok=True)

    def collect_evidence(self, agent_findings: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Gathers all anomalies, discrepancies, and signals from each agent finding."""
        anomalies: List[Dict[str, Any]] = []
        confidence_values: Dict[str, float] = {}

        for finding in agent_findings:
            name = finding.get("agent_name", "unknown")
            confidence_values[name] = float(finding.get("confidence", 1.0))
            ev = finding.get("evidence_json", {})

            # 1. Visual Forensics Evidence
            if name == "visual_forensics":
                if ev.get("ela_score", 0.0) > 0.40:
                    anomalies.append({
                        "agent": name,
                        "category": "compression_tampering",
                        "severity": "HIGH",
                        "description": f"Elevated Error Level Analysis score ({ev['ela_score']:.2f}) indicates potential JPEG resave or digital splicing.",
                        "heatmap_path": ev.get("heatmap_path"),
                    })
                for font_err in ev.get("font_inconsistencies", []):
                    anomalies.append({
                        "agent": name,
                        "category": "font_anomaly",
                        "severity": "MEDIUM",
                        "description": font_err.get("reason", "Inconsistent font rendering."),
                        "bbox": font_err.get("bbox"),
                    })
                for noise_err in ev.get("image_anomalies", []):
                    anomalies.append({
                        "agent": name,
                        "category": "pixel_noise_spike",
                        "severity": "HIGH",
                        "description": noise_err.get("reason", "Discontinuous noise variance patch."),
                        "bbox": noise_err.get("block_bbox"),
                    })

            # 2. Arithmetic Audit Evidence
            elif name == "arithmetic_audit":
                for disc in ev.get("discrepancies", []):
                    anomalies.append({
                        "agent": name,
                        "category": "arithmetic_discrepancy",
                        "severity": "HIGH",
                        "description": disc.get("reason", "Arithmetic calculation mismatch."),
                        "expected": disc.get("expected"),
                        "stated": disc.get("stated"),
                        "difference": disc.get("difference"),
                    })

            # 3. Cross-Document Verification Evidence
            elif name == "cross_document":
                for mismatch in ev.get("mismatched_fields", []):
                    anomalies.append({
                        "agent": name,
                        "category": "identity_mismatch",
                        "severity": "HIGH",
                        "description": mismatch.get("reason", "Identity credential mismatch."),
                        "field": mismatch.get("field"),
                        "similarity": mismatch.get("similarity"),
                    })

        return {
            "anomalies": anomalies,
            "confidence_values": confidence_values,
            "anomaly_count": len(anomalies),
        }

    def generate_reasoning(
        self,
        anomalies: List[Dict[str, Any]],
        risk_tier: str,
        composite_score: float,
    ) -> str:
        """Produces transparent natural-language explanation adhering to regulatory wording."""
        if risk_tier == "LOW":
            return (
                f"Risk Assessment: {settings.TIER_LOW_LABEL} (Composite Score: {composite_score:.2f}). "
                "Document inspection across visual forensics, arithmetic balance, and identity consistency "
                "identified no material irregularities. The document set satisfies standard verification "
                "criteria for automated processing."
            )
        elif risk_tier == "MEDIUM":
            reasons = [f"• {a['description']}" for a in anomalies]
            bullet_text = "\n".join(reasons) if reasons else "Borderline confidence metrics detected."
            return (
                f"Risk Assessment: {settings.TIER_MEDIUM_LABEL} (Composite Score: {composite_score:.2f}). "
                "Verification encountered anomalies requiring manual confirmation before clearance:\n"
                f"{bullet_text}"
            )
        else:  # HIGH
            reasons = [f"• [{a['category'].upper()}] {a['description']}" for a in anomalies]
            bullet_text = "\n".join(reasons) if reasons else "Multiple forensic indicators flagged severe manipulation."
            return (
                f"Risk Assessment: {settings.TIER_HIGH_LABEL} (Composite Score: {composite_score:.2f}). "
                "Elevated risk signals detected across multimodal inspection vectors. Human investigation is required:\n"
                f"{bullet_text}"
            )

    def draw_visual_overlays(
        self,
        image: np.ndarray,
        anomalies: List[Dict[str, Any]],
        case_id: str,
    ) -> str:
        """Paints colored bounding boxes onto the document image highlighting anomalies.
        
        Colors:
            Red (0, 0, 255): Pixel splicing / severe tampering
            Yellow (255, 255, 0): Arithmetic error
            Orange (255, 140, 0): Font / alignment irregularity
        """
        canvas = image.copy()
        for anomaly in anomalies:
            bbox = anomaly.get("bbox")
            if not bbox or len(bbox) != 4:
                continue

            x, y, w, h = [int(v) for v in bbox]
            cat = anomaly.get("category", "")

            if "arithmetic" in cat:
                color = (255, 230, 0)  # Yellow
                label = "MATH ERR"
            elif "font" in cat or "alignment" in cat:
                color = (255, 140, 0)  # Orange
                label = "FONT"
            else:
                color = (255, 0, 0)    # Red (RGB)
                label = "TAMPER"

            # Draw bounding box
            cv2.rectangle(canvas, (x, y), (x + w, y + h), color, 2)
            # Draw label banner
            cv2.putText(
                canvas,
                label,
                (x, max(15, y - 5)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                color,
                1,
                cv2.LINE_AA,
            )

        out_path = self.annotated_dir / f"{case_id}_annotated.png"
        Image.fromarray(canvas).save(out_path)
        return str(out_path)

    def build_report(
        self,
        case_id: str,
        composite_score: float,
        risk_tier: str,
        agent_findings: List[Dict[str, Any]],
        document_image: Optional[np.ndarray] = None,
        db: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Assembles the final structured audit report and persists to Store D4."""
        evidence_data = self.collect_evidence(agent_findings)
        anomalies = evidence_data["anomalies"]
        confidence_values = evidence_data["confidence_values"]

        reasoning = self.generate_reasoning(anomalies, risk_tier, composite_score)

        store = as_store(db)
        annotated_image_path = None
        if document_image is not None and len(anomalies) > 0:
            annotated_image_path = self.draw_visual_overlays(document_image, anomalies, case_id)
            if store is not None and annotated_image_path and Path(annotated_image_path).exists():
                store.save_artifact(
                    artifact_name=Path(annotated_image_path).name,
                    content_bytes=Path(annotated_image_path).read_bytes(),
                    content_type="image/png",
                    metadata={"case_id": case_id, "artifact_type": "annotated_overlay"},
                )

        timestamp_str = datetime.now(timezone.utc).isoformat()

        report_payload = {
            "case_id": case_id,
            "composite_score": composite_score,
            "risk_tier": risk_tier,
            "requires_review": risk_tier in ["MEDIUM", "HIGH"],
            "anomalies": anomalies,
            "confidence_values": confidence_values,
            "reasoning_text": reasoning,
            "annotated_image_path": annotated_image_path,
            "generated_at": timestamp_str,
        }

        # Persist to Store D4
        if store is not None:
            report_record = store.save_risk_report(
                case_id=case_id,
                composite_score=composite_score,
                risk_tier=risk_tier,
                reasoning_text=reasoning,
            )
            report_payload["report_id"] = report_record.report_id

        logger.info(f"Generated explainable audit report for case {case_id}: Tier={risk_tier}")
        return report_payload
