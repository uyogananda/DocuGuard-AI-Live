"""Unit tests for core configuration, logging, and security utilities."""

from backend.app.core.config import settings
from backend.app.core.security import (
    create_access_token,
    decode_access_token,
    get_password_hash,
    verify_password,
)


def test_settings_loaded():
    """Verify settings defaults and non-negotiable label enforcements."""
    assert settings.API_V1_STR == "/api/v1"
    assert settings.WEIGHT_FORENSIC + settings.WEIGHT_ARITHMETIC + settings.WEIGHT_CROSS_DOC == 1.0
    assert "Low Risk / Eligible for Routine Processing" in settings.TIER_LOW_LABEL
    assert "High Risk / Requires Investigation" in settings.TIER_HIGH_LABEL


def test_password_hashing():
    """Verify bcrypt password hashing and verification."""
    password = "SecurePassword123!"
    hashed = get_password_hash(password)
    assert hashed != password
    assert verify_password(password, hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_jwt_lifecycle():
    """Verify token generation, signature validation, and payload recovery."""
    user_id = "test-user-uuid"
    role = "Reviewer"
    token = create_access_token(subject=user_id, role=role)

    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == user_id
    assert payload["role"] == role
    assert "exp" in payload
