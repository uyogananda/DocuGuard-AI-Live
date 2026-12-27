"""Regression tests for production deployment OOM, OpenCV 5, PDF vector extraction, and FAILED state fixes."""

from pathlib import Path
from unittest.mock import patch
import fitz
import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.agents.pipeline_orchestrator import PipelineOrchestrator
from backend.app.db.session import Base
from backend.app.db.store import SqlAlchemyDataStore
from backend.app.modules.ocr_engine import LayoutOCREngine
from backend.app.modules.preprocessor import DocumentPreprocessor


def _build_digital_invoice_pdf(pdf_path: Path) -> Path:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4
    # Draw dense dark header block so foreground pixel count > 20,000 in 800px proxy
    page.draw_rect(fitz.Rect(0, 0, 595, 160), color=(0.05, 0.08, 0.15), fill=(0.05, 0.08, 0.15))
    lines = [
        "Professional Invoice",
        "Invoice No: INV-TEST-2026-1001",
        "Date: 2026-11-12",
        "BILL TO Avery Testerson",
        "Subtotal: 2350.00",
        "Tax (18%): 423.00",
        "Grand Total: 9273.00",
    ]
    y = 220
    for line in lines:
        page.insert_text((50, y), line, fontsize=14, color=(0, 0, 0))
        y += 32
    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


def test_preprocessor_caps_pdf_dim_and_dense_deskew_succeeds(tmp_path: Path):
    pdf_path = _build_digital_invoice_pdf(tmp_path / "dense_invoice.pdf")
    prep = DocumentPreprocessor(target_dpi=300, max_dim=1600)
    img, quality = prep.process(pdf_path)

    assert max(img.shape[:2]) <= 1600
    assert img.ndim == 3 and img.shape[2] == 3
    assert 0.1 <= quality <= 1.0


def test_ocr_vector_pdf_fast_path_extracts_invoice_fields(tmp_path: Path):
    pdf_path = _build_digital_invoice_pdf(tmp_path / "vector_invoice.pdf")
    prep = DocumentPreprocessor(target_dpi=180, max_dim=1600)
    img, _ = prep.process(pdf_path)

    engine = LayoutOCREngine()
    with patch.object(engine, "extract_text", side_effect=AssertionError("Tesseract must not run on digital PDFs")):
        doc_obj = engine.build_document_object(img, file_path=str(pdf_path))

    fields = doc_obj["key_value_fields"]
    assert fields["invoice_number"] == "INV-TEST-2026-1001"
    assert "Avery Testerson" in fields["applicant_name"]
    assert fields["subtotal"] == 2350.0
    assert fields["tax"] == 423.0
    assert fields["stated_total"] == 9273.0
    assert doc_obj["ocr_confidence"] >= 0.95


def test_pipeline_transitions_case_to_failed_on_exception(tmp_path: Path):
    db_file = tmp_path / "test_fail.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        store = SqlAlchemyDataStore(session)
        case = store.create_case(applicant_ref="FAIL-TEST", status="SUBMITTED")
        pdf_path = _build_digital_invoice_pdf(tmp_path / "broken.pdf")
        store.save_document(
            case_id=case.case_id,
            doc_type="invoice",
            filename="broken.pdf",
            content_bytes=pdf_path.read_bytes(),
            content_type="application/pdf",
            local_path=pdf_path,
        )

        orchestrator = PipelineOrchestrator()
        with patch.object(orchestrator.preprocessor, "process", side_effect=RuntimeError("simulated boom")):
            with pytest.raises(RuntimeError, match="simulated boom"):
                orchestrator.process_case(case.case_id, db=store)

        updated = store.get_case(case.case_id)
        assert updated.status == "FAILED"
    finally:
        session.close()
        engine.dispose()


def test_preprocessor_caps_oversized_raster_image(tmp_path: Path):
    img = np.full((2400, 3200, 3), 255, dtype=np.uint8)
    img[200:2200, 200:3000] = 30  # dense dark box
    img_path = tmp_path / "huge.png"
    import cv2
    cv2.imwrite(str(img_path), img)

    prep = DocumentPreprocessor(target_dpi=180, max_dim=1600)
    out, _ = prep.process(img_path)
    assert max(out.shape[:2]) == 1600
