"""Unit tests for Agent 3.3 VisualForensicModule."""

from pathlib import Path
import numpy as np
import pytest
from PIL import Image, ImageDraw
from backend.app.agents.forensics_agent import VisualForensicModule


@pytest.fixture
def genuine_document_image() -> np.ndarray:
    """Creates a clean, genuine image with uniform background and consistent text."""
    img = Image.new("RGB", (600, 400), color=(250, 250, 250))
    draw = ImageDraw.Draw(img)
    draw.text((50, 50), "Original Uniform Financial Statement", fill=(20, 20, 20))
    draw.text((50, 100), "All text rendered in a single uniform graphics pass.", fill=(20, 20, 20))
    return np.array(img)


@pytest.fixture
def spliced_document_image() -> np.ndarray:
    """Creates a spliced/manipulated fixture with an alien noisy patch pasted into the center."""
    img = Image.new("RGB", (600, 400), color=(250, 250, 250))
    draw = ImageDraw.Draw(img)
    draw.text((50, 50), "Original Text Content", fill=(20, 20, 20))

    # Create an alien patch with severe noise and contrasting compression profile
    noise_patch = np.random.randint(0, 255, (80, 200, 3), dtype=np.uint8)
    img_np = np.array(img)
    # Paste alien patch
    img_np[150:230, 200:400] = noise_patch
    return img_np


def test_genuine_fixture_low_ela(genuine_document_image: np.ndarray, tmp_path: Path):
    """Verify genuine fixture yields a low ELA score and no anomaly flags."""
    agent = VisualForensicModule(heatmap_dir=tmp_path)
    structured_doc = {
        "text_tokens": [
            {"text": "Original", "bbox": [50, 50, 100, 20]},
            {"text": "Uniform", "bbox": [160, 50, 80, 20]},
            {"text": "Statement", "bbox": [250, 50, 100, 20]},
        ],
        "bounding_boxes": [[50, 50, 100, 20], [160, 50, 80, 20], [250, 50, 100, 20]],
    }

    finding = agent.generate_finding(genuine_document_image, structured_doc, doc_name="genuine_test")
    assert finding["flag"] is False
    assert finding["sub_score"] <= 0.30
    assert finding["evidence_json"]["ela_score"] <= 0.30


def test_spliced_fixture_triggers_flag(spliced_document_image: np.ndarray, tmp_path: Path):
    """Verify spliced image fixture produces elevated score and triggers tamper flag."""
    agent = VisualForensicModule(heatmap_dir=tmp_path)
    structured_doc = {
        "text_tokens": [
            {"text": "Original", "bbox": [50, 50, 100, 20]},
            {"text": "SPLICED_TOTAL", "bbox": [200, 150, 200, 80]},  # Height 80 is an extreme outlier
        ],
        "bounding_boxes": [[50, 50, 100, 20], [200, 150, 200, 80]],
    }

    finding = agent.generate_finding(spliced_document_image, structured_doc, doc_name="spliced_test")
    assert finding["flag"] is True
    assert finding["sub_score"] > 0.0
    evidence = finding["evidence_json"]
    # Verify either ELA or noise anomaly caught the alien patch
    assert evidence["ela_score"] > 0.0 or len(evidence["image_anomalies"]) > 0
    assert Path(evidence["heatmap_path"]).exists()
