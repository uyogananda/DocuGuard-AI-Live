"""Core configuration module for the application.

Loads environment variables, validates configuration settings, enforces safe
cryptographic SECRET_KEY defaults, and provides secret-redaction helpers.
"""

import json
import re
import secrets
from pathlib import Path
from typing import Annotated, List, Union
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_WEAK_SECRET_PREFIXES = (
    "super-secret",
    "change-me",
    "change_me",
    "your-secret",
    "production-secure-random-key",
)


def mask_mongodb_uri(uri: str) -> str:
    """Masks embedded username/password credentials inside MongoDB connection URIs."""
    if not uri:
        return ""
    return re.sub(r"(mongodb(?:\+srv)?://[^:/@\s]+):([^@\s]+)@", r"\1:***@", uri, flags=re.IGNORECASE)


def redact_secrets(message: str) -> str:
    """Sanitizes exception or log text so MongoDB credentials are never leaked."""
    return mask_mongodb_uri(str(message))


def _generate_runtime_secret() -> str:
    return secrets.token_urlsafe(48)


class Settings(BaseSettings):
    """Application settings schema backed by environment variables."""

    PROJECT_NAME: str = "Agentic Multimodal AI Framework for Explainable Document Fraud Detection and Risk Assessment"
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = Field(default_factory=_generate_runtime_secret)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    # Database (SQLite local fallback + MongoDB Atlas / GridFS primary storage)
    DATABASE_URL: str = "sqlite:///./fraud_detection.db"
    MONGODB_URI: str = ""
    MONGODB_DB_NAME: str = "docuguard_ai"
    MONGODB_GRIDFS_BUCKET: str = "fs"

    # Security & Upload Limits
    MAX_UPLOAD_SIZE_BYTES: int = 15 * 1024 * 1024  # 15 MB
    ALLOWED_EXTENSIONS: List[str] = [".png", ".jpg", ".jpeg", ".tiff", ".pdf"]

    # Cloud-Safe Imaging Limits (prevents OOM kills on 512 MB containers like Render Free Tier)
    PDF_RENDER_DPI: int = 180
    MAX_IMAGE_DIM: int = 1600
    OCR_TIMEOUT_SECONDS: int = 15

    # Base Paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent.parent
    DATA_DIR: Path = Field(default_factory=lambda: Path("./data").resolve())
    UPLOAD_DIR: Path = Field(default_factory=lambda: Path("./data/uploads").resolve())
    PREPROCESSED_DIR: Path = Field(default_factory=lambda: Path("./data/preprocessed").resolve())
    HEATMAP_DIR: Path = Field(default_factory=lambda: Path("./data/heatmaps").resolve())
    ANNOTATED_DIR: Path = Field(default_factory=lambda: Path("./data/annotated").resolve())

    # Multi-Agent Weights (Sum = 1.0)
    WEIGHT_FORENSIC: float = 0.35
    WEIGHT_ARITHMETIC: float = 0.35
    WEIGHT_CROSS_DOC: float = 0.30

    # Calibrated Risk Tiers
    THRESHOLD_LOW: float = 0.30
    THRESHOLD_HIGH: float = 0.70

    # Arithmetic Consistency Tolerance (1% relative tolerance)
    ARITHMETIC_TOLERANCE: float = 0.01

    # Cross-Document Identity Fuzzy Match Threshold (0.0 to 1.0)
    CROSS_DOC_SIMILARITY_THRESHOLD: float = 0.80

    # ELA (Error Level Analysis) Parameters
    ELA_JPEG_QUALITY: int = 90
    ELA_SCALE_FACTOR: int = 15

    # Non-negotiable Wording Enforcements
    TIER_LOW_LABEL: str = "Low Risk / Eligible for Routine Processing"
    TIER_MEDIUM_LABEL: str = "Medium Risk / Requires Review"
    TIER_HIGH_LABEL: str = "High Risk / Requires Investigation"

    # CORS (only needed if hosting a separate frontend on a different origin)
    BACKEND_CORS_ORIGINS: Annotated[List[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    @field_validator("SECRET_KEY", mode="before")
    @classmethod
    def ensure_strong_secret_key(cls, value: Union[str, None]) -> str:
        raw = (value or "").strip()
        low = raw.lower()
        if len(raw) < 16 or any(low.startswith(prefix) for prefix in _WEAK_SECRET_PREFIXES):
            return _generate_runtime_secret()
        return raw

    @field_validator("MONGODB_URI", mode="before")
    @classmethod
    def clean_mongodb_uri(cls, value: Union[str, None]) -> str:
        return (value or "").strip()

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Union[str, List[str], None]) -> List[str]:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in raw.split(",") if origin.strip()]
        return value or []

    @property
    def is_mongodb_configured(self) -> bool:
        """Returns True when a real (non-placeholder) MongoDB connection URI is configured."""
        uri = (self.MONGODB_URI or "").strip()
        if not uri:
            return False
        if "<username>" in uri or "<password>" in uri or "<cluster>" in uri:
            return False
        return True

    @property
    def masked_mongodb_uri(self) -> str:
        """Returns the configured MongoDB URI with password credentials masked."""
        return mask_mongodb_uri(self.MONGODB_URI)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

# Ensure directories exist
for path in [
    settings.DATA_DIR,
    settings.UPLOAD_DIR,
    settings.PREPROCESSED_DIR,
    settings.HEATMAP_DIR,
    settings.ANNOTATED_DIR,
]:
    path.mkdir(parents=True, exist_ok=True)
