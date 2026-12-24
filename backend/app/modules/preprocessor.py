"""Module 1.0: Document Ingestion and Preprocessing.

Standardizes, deskews, denoises, and normalizes raw uploaded document images and
PDFs, outputting a cleaned bitmap and image quality confidence score.
"""

from pathlib import Path
from typing import Tuple, Union
import cv2
import numpy as np
from PIL import Image
from backend.app.core.logging import logger

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False


class DocumentPreprocessor:
    """Module 1.0: Ingestion and image preprocessing engine."""

    SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".webp"}
    SUPPORTED_EXTS = SUPPORTED_IMAGE_EXTS.union({".pdf"})

    def __init__(self, target_dpi: int = 300):
        self.target_dpi = target_dpi

    def load(self, file_path: Union[str, Path]) -> np.ndarray:
        """Loads a raw document image or PDF first page into memory as an RGB numpy array."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Document file not found at {path}")

        ext = path.suffix.lower()
        if ext not in self.SUPPORTED_EXTS:
            raise ValueError(f"Unsupported file format '{ext}'. Supported formats: {self.SUPPORTED_EXTS}")

        if ext == ".pdf":
            if not PYMUPDF_AVAILABLE:
                raise RuntimeError("PyMuPDF (fitz) is required to process PDF files.")
            doc = fitz.open(str(path))
            if len(doc) == 0:
                raise ValueError("PDF file contains no pages.")
            page = doc[0]
            # Render page at target DPI (default 72 DPI * 4.166 ~ 300 DPI)
            zoom = self.target_dpi / 72.0
            matrix = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            doc.close()
            return np.array(img)

        # Standard image load
        image = cv2.imread(str(path))
        if image is None:
            # Fallback to PIL
            try:
                pil_img = Image.open(str(path)).convert("RGB")
                return np.array(pil_img)
            except Exception as e:
                raise ValueError(f"Corrupt or unreadable image file: {e}")
        # Convert BGR (OpenCV default) to RGB
        return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

    def deskew(self, image: np.ndarray) -> Tuple[np.ndarray, float]:
        """Detects and corrects rotational skew using text contour angle detection."""
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        # Invert colors so text is foreground
        thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]

        # Find all coordinates of foreground pixels
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) < 50:
            return image, 0.0

        # Compute minimum area bounding box
        rect = cv2.minAreaRect(coords)
        angle = rect[-1]

        # Normalize angle
        if angle < -45:
            angle = -(90 + angle)
        elif angle > 45:
            angle = 90 - angle

        # Guard against extreme false rotations on mostly blank or symmetric images
        if abs(angle) > 30.0:
            return image, 0.0

        (h, w) = image.shape[:2]
        center = (w // 2, h // 2)
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        deskewed = cv2.warpAffine(
            image,
            m,
            (w, h),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )
        return deskewed, float(angle)

    def denoise(self, image: np.ndarray) -> np.ndarray:
        """Applies edge-preserving bilateral filtering to reduce noise without blurring text."""
        # Bilateral filter keeps text edges sharp while flattening background noise
        return cv2.bilateralFilter(image, d=7, sigmaColor=50, sigmaSpace=50)

    def normalize(self, image: np.ndarray) -> np.ndarray:
        """Standardizes contrast using CLAHE (Contrast Limited Adaptive Histogram Equalization)."""
        lab = cv2.cvtColor(image, cv2.COLOR_RGB2LAB)
        l_chan, a_chan, b_chan = cv2.split(lab)

        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        cl = clahe.apply(l_chan)

        merged = cv2.merge((cl, a_chan, b_chan))
        return cv2.cvtColor(merged, cv2.COLOR_LAB2RGB)

    def calculate_quality_score(self, image: np.ndarray) -> float:
        """Calculates image sharpness and quality score via normalized Laplacian variance."""
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        variance = cv2.Laplacian(gray, cv2.CV_64F).var()
        # Scale variance into a 0.0 - 1.0 confidence score (typical document threshold: >100 is sharp)
        confidence = min(1.0, max(0.1, float(variance / 300.0)))
        return round(confidence, 3)

    def process(self, file_path: Union[str, Path]) -> Tuple[np.ndarray, float]:
        """Orchestrates: load -> deskew -> denoise -> normalize, returning image and quality score."""
        logger.info(f"Preprocessing document: {file_path}")
        raw = self.load(file_path)
        deskewed, angle = self.deskew(raw)
        denoised = self.denoise(deskewed)
        normalized = self.normalize(denoised)
        quality = self.calculate_quality_score(normalized)
        logger.info(f"Preprocessing complete. Skew angle: {angle:.2f} deg, Quality Score: {quality}")
        return normalized, quality
