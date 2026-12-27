"""Module 1.0: Document Ingestion and Preprocessing.

Standardizes, deskews, denoises, and normalizes raw uploaded document images and
PDFs with bounded peak memory so low-RAM cloud containers (e.g., 512 MB Free Tier)
never hit OOM kills during high-resolution PDF rasterization or deskewing.
"""

from pathlib import Path
from typing import Tuple, Union
import cv2
import numpy as np
from PIL import Image
from backend.app.core.config import settings
from backend.app.core.logging import logger

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False


class DocumentPreprocessor:
    """Module 1.0: Memory-bounded ingestion and image preprocessing engine."""

    SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".webp"}
    SUPPORTED_EXTS = SUPPORTED_IMAGE_EXTS.union({".pdf"})

    def __init__(
        self,
        target_dpi: int = settings.PDF_RENDER_DPI,
        max_dim: int = settings.MAX_IMAGE_DIM,
    ):
        self.target_dpi = target_dpi
        self.max_dim = max_dim

    def _cap_dimensions(self, image: np.ndarray) -> np.ndarray:
        """Downscales oversized images/PDF renders so peak RAM stays safely bounded."""
        h, w = image.shape[:2]
        longest = max(h, w)
        if self.max_dim and longest > self.max_dim:
            scale = self.max_dim / float(longest)
            new_w = max(1, int(round(w * scale)))
            new_h = max(1, int(round(h * scale)))
            return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)
        return image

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
            try:
                if len(doc) == 0:
                    raise ValueError("PDF file contains no pages.")
                page = doc[0]
                rect = page.rect
                zoom = self.target_dpi / 72.0
                # Enforce max_dim BEFORE rasterizing so PyMuPDF never allocates huge bitmaps
                longest_pt = max(float(rect.width), float(rect.height), 1.0)
                if self.max_dim and (longest_pt * zoom) > self.max_dim:
                    zoom = self.max_dim / longest_pt
                matrix = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n).copy()
                if pix.n == 1:
                    img = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                elif pix.n == 4:
                    img = cv2.cvtColor(img, cv2.COLOR_RGBA2RGB)
                return img
            finally:
                doc.close()

        # Standard image load
        image = cv2.imread(str(path))
        if image is None:
            try:
                with Image.open(str(path)) as pil_img:
                    return self._cap_dimensions(np.array(pil_img.convert("RGB")))
            except Exception as e:
                raise ValueError(f"Corrupt or unreadable image file: {e}")
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        return self._cap_dimensions(rgb)

    def deskew(self, image: np.ndarray) -> Tuple[np.ndarray, float]:
        """Detects and corrects rotational skew using a lightweight downscaled proxy."""
        h, w = image.shape[:2]
        proxy_scale = min(1.0, 800.0 / float(max(h, w, 1)))
        if proxy_scale < 1.0:
            proxy = cv2.resize(
                image,
                (max(1, int(w * proxy_scale)), max(1, int(h * proxy_scale))),
                interpolation=cv2.INTER_AREA,
            )
        else:
            proxy = image

        gray = cv2.cvtColor(proxy, cv2.COLOR_RGB2GRAY)
        thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]

        pts = cv2.findNonZero(thresh)
        if pts is None or len(pts) < 50:
            return image, 0.0

        # Subsample dense foreground masks as a contiguous float32 array for OpenCV 5 compatibility
        if len(pts) > 20000:
            step = max(1, len(pts) // 20000)
            pts = np.ascontiguousarray(pts[::step], dtype=np.float32)
        else:
            pts = np.ascontiguousarray(pts, dtype=np.float32)

        rect = cv2.minAreaRect(pts)
        angle = rect[-1]

        if angle < -45:
            angle = -(90 + angle)
        elif angle > 45:
            angle = 90 - angle

        # Skip rotation for near-aligned scans or extreme false angles
        if abs(angle) > 30.0 or abs(angle) < 0.25:
            return image, float(angle) if abs(angle) <= 30.0 else 0.0

        center = (w // 2, h // 2)
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        deskewed = cv2.warpAffine(
            image,
            m,
            (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
        return deskewed, float(angle)

    def denoise(self, image: np.ndarray) -> np.ndarray:
        """Applies edge-preserving bilateral filtering to reduce noise without blurring text."""
        return cv2.bilateralFilter(image, d=5, sigmaColor=45, sigmaSpace=45)

    def normalize(self, image: np.ndarray) -> np.ndarray:
        """Standardizes contrast using CLAHE (Contrast Limited Adaptive Histogram Equalization)."""
        lab = cv2.cvtColor(image, cv2.COLOR_RGB2LAB)
        l_chan, a_chan, b_chan = cv2.split(lab)

        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        cl = clahe.apply(l_chan)

        merged = cv2.merge((cl, a_chan, b_chan))
        return cv2.cvtColor(merged, cv2.COLOR_LAB2RGB)

    def calculate_quality_score(self, image: np.ndarray) -> float:
        """Calculates image sharpness and quality score via float32 Laplacian variance."""
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        variance = float(cv2.Laplacian(gray, cv2.CV_32F).var())
        confidence = min(1.0, max(0.1, variance / 300.0))
        return round(confidence, 3)

    def process(self, file_path: Union[str, Path]) -> Tuple[np.ndarray, float]:
        """Orchestrates: load -> deskew -> denoise -> normalize, returning image and quality score."""
        logger.info(f"Preprocessing document: {file_path}")
        raw = self.load(file_path)
        deskewed, angle = self.deskew(raw)
        del raw
        denoised = self.denoise(deskewed)
        del deskewed
        normalized = self.normalize(denoised)
        del denoised
        quality = self.calculate_quality_score(normalized)
        logger.info(
            f"Preprocessing complete. Size: {normalized.shape[1]}x{normalized.shape[0]}, "
            f"Skew angle: {angle:.2f} deg, Quality Score: {quality}"
        )
        return normalized, quality
