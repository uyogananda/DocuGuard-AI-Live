"""Unit tests for Module 2.0 LayoutOCREngine."""

import numpy as np
import pytest
from PIL import Image, ImageDraw
from backend.app.modules.ocr_engine import LayoutOCREngine


@pytest.fixture
def document_image_with_table() -> np.ndarray:
    """Creates a synthetic invoice with grid lines and key financial fields."""
    img = Image.new("RGB", (700, 500), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Draw headers and text
    draw.text((50, 40), "INVOICE #INV-2026-999", fill=(0, 0, 0))
    draw.text((50, 70), "Customer: Ungarala Yogananda", fill=(0, 0, 0))
    draw.text((50, 100), "Date: 15/08/2026", fill=(0, 0, 0))

    # Draw table outline and lines
    draw.rectangle([50, 150, 650, 300], outline=(0, 0, 0), width=2)
    draw.line([50, 190, 650, 190], fill=(0, 0, 0), width=2)
    draw.line([250, 150, 250, 300], fill=(0, 0, 0), width=2)
    draw.line([450, 150, 450, 300], fill=(0, 0, 0), width=2)

    # Draw totals below table
    draw.text((450, 320), "Subtotal: $1,200.00", fill=(0, 0, 0))
    draw.text((450, 350), "Tax: $120.00", fill=(0, 0, 0))
    draw.text((450, 380), "Grand Total: $1,320.00", fill=(0, 0, 0))

    return np.array(img)


def test_map_fields_regex():
    """Verify regular expression field extraction on financial and identity corpus."""
    engine = LayoutOCREngine()
    sample_corpus = (
        "INVOICE #INV-2026-888 Date: 2026-09-29 "
        "Customer: Jane Doe Employee Name: John Smith "
        "Subtotal: $2,000.00 Tax: $200.00 Total: $2,200.00 ID No: AADHAAR-1234-5678"
    )

    fields = engine.map_fields(sample_corpus)
    assert fields["invoice_number"] == "INV-2026-888"
    assert fields["date"] == "2026-09-29"
    assert fields["subtotal"] == 2000.00
    assert fields["tax"] == 200.00
    assert fields["stated_total"] == 2200.00
    assert "Jane Doe" in fields["applicant_name"]
    assert "AADHAAR-1234-5678" in fields["id_number"]


def test_extract_tables(document_image_with_table: np.ndarray):
    """Verify structural table detection detects cells on grid lines."""
    engine = LayoutOCREngine()
    tables = engine.extract_tables(document_image_with_table)
    assert len(tables) >= 1
    assert tables[0]["detected_cells_count"] > 0
    assert len(tables[0]["cell_bounding_boxes"]) > 0


def test_build_document_object(document_image_with_table: np.ndarray):
    """Verify end-to-end structured document generation with bounding boxes and fields."""
    engine = LayoutOCREngine()
    injected_text = "INVOICE #INV-2026-999 Name: Ungarala Yogananda Subtotal: $1,200.00 Total: $1,320.00"
    doc_obj = engine.build_document_object(document_image_with_table, injected_text=injected_text)

    assert "text_tokens" in doc_obj
    assert "bounding_boxes" in doc_obj
    assert len(doc_obj["bounding_boxes"]) > 0
    assert "key_value_fields" in doc_obj
    assert doc_obj["key_value_fields"]["stated_total"] == 1320.00
    assert doc_obj["key_value_fields"]["invoice_number"] == "INV-2026-999"
    assert doc_obj["ocr_confidence"] > 0.0
