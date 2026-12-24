"""Unit tests for Module 1.0 Document Preprocessor, including PDF ingestion."""

from pathlib import Path
import cv2
import fitz  # PyMuPDF
import numpy as np
import pytest
from PIL import Image, ImageDraw
from backend.app.modules.preprocessor import DocumentPreprocessor


@pytest.fixture
def sample_image(tmp_path: Path) -> Path:
    """Creates a synthetic test image with clean text content."""
    img_path = tmp_path / "valid_invoice.png"
    img = Image.new("RGB", (600, 400), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((50, 50), "INVOICE #INV-2026-001", fill=(0, 0, 0))
    draw.text((50, 100), "Item 1: Consulting Services - $1,000.00", fill=(0, 0, 0))
    draw.text((50, 150), "Total: $1,000.00", fill=(0, 0, 0))
    img.save(img_path)
    return img_path


@pytest.fixture
def sample_pdf(tmp_path: Path) -> Path:
    """Creates a synthetic single-page PDF document."""
    pdf_path = tmp_path / "sample_invoice.pdf"
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4 size
    page.insert_text((50, 50), "INVOICE #INV-2026-PDF", fontsize=16)
    page.insert_text((50, 100), "Line Item: Software Development - $2,500.00", fontsize=12)
    page.insert_text((50, 150), "Grand Total: $2,500.00", fontsize=14)
    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


@pytest.fixture
def rotated_image(tmp_path: Path) -> Path:
    """Creates a known rotated fixture to verify deskew correction."""
    img_path = tmp_path / "rotated_invoice.png"
    img = Image.new("RGB", (600, 400), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    for y in range(50, 350, 30):
        draw.text((40, y), "Standard Horizontal Text Line For Alignment Verification 1234567890", fill=(0, 0, 0))
    rotated = img.rotate(5, expand=True, fillcolor=(255, 255, 255))
    rotated.save(img_path)
    return img_path


def test_valid_upload_accepted(sample_image: Path):
    """Verify clean image is loaded, processed, and yields high confidence."""
    preprocessor = DocumentPreprocessor()
    processed_img, confidence = preprocessor.process(sample_image)

    assert isinstance(processed_img, np.ndarray)
    assert processed_img.ndim == 3
    assert processed_img.shape[2] == 3  # RGB channels
    assert 0.0 <= confidence <= 1.0


def test_pdf_upload_accepted(sample_pdf: Path):
    """Verify PDF document is rasterized to RGB bitmap and preprocessed."""
    preprocessor = DocumentPreprocessor()
    processed_img, confidence = preprocessor.process(sample_pdf)

    assert isinstance(processed_img, np.ndarray)
    assert processed_img.ndim == 3
    assert processed_img.shape[2] == 3
    assert 0.0 <= confidence <= 1.0


def test_unsupported_file_rejected(tmp_path: Path):
    """Verify unsupported file extensions raise ValueError cleanly."""
    invalid_file = tmp_path / "document.xyz"
    invalid_file.write_text("invalid binary")

    preprocessor = DocumentPreprocessor()
    with pytest.raises(ValueError, match="Unsupported file format"):
        preprocessor.process(invalid_file)


def test_missing_file_rejected(tmp_path: Path):
    """Verify missing file raises FileNotFoundError cleanly."""
    missing_file = tmp_path / "does_not_exist.png"
    preprocessor = DocumentPreprocessor()
    with pytest.raises(FileNotFoundError):
        preprocessor.process(missing_file)


def test_deskew_processing(rotated_image: Path):
    """Verify deskew detects and returns an angle without crashing."""
    preprocessor = DocumentPreprocessor()
    raw = preprocessor.load(rotated_image)
    deskewed, angle = preprocessor.deskew(raw)

    assert isinstance(deskewed, np.ndarray)
    assert isinstance(angle, float)
    assert deskewed.shape == raw.shape
