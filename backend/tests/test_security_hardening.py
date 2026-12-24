"""Tests verifying security hardening, secret redaction, headers, and traversal guards."""

from fastapi.testclient import TestClient
from backend.app.core.config import Settings, mask_mongodb_uri
from backend.app.main import _safe_artifact_path, app
from fastapi import HTTPException
from pathlib import Path
import pytest


def test_weak_secret_key_auto_replaced():
    for weak in ("", "short", "super-secret-development-key-change-in-production", "CHANGE_ME_NOW"):
        cfg = Settings(_env_file=None, SECRET_KEY=weak)
        assert len(cfg.SECRET_KEY) >= 32
        assert cfg.SECRET_KEY != weak


def test_mask_mongodb_uri_and_placeholder_guard():
    raw_uri = "mongodb+srv://alice:MyP4ssw0rd!@cluster0.abcde.mongodb.net/?retryWrites=true&w=majority"
    masked = mask_mongodb_uri(raw_uri)
    assert "MyP4ssw0rd!" not in masked
    assert "alice:***@cluster0.abcde.mongodb.net" in masked

    placeholder_cfg = Settings(
        _env_file=None,
        MONGODB_URI="mongodb+srv://<username>:<password>@<cluster>.mongodb.net/?retryWrites=true",
    )
    assert placeholder_cfg.is_mongodb_configured is False

    valid_cfg = Settings(_env_file=None, MONGODB_URI=raw_uri)
    assert valid_cfg.is_mongodb_configured is True


def test_security_headers_and_api_no_store():
    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.headers.get("x-content-type-options") == "nosniff"
        assert h.headers.get("x-frame-options") == "DENY"
        assert h.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
        assert "permissions-policy" in h.headers

        cases_res = client.get("/api/v1/cases")
        assert cases_res.status_code == 200
        assert cases_res.headers.get("cache-control") == "no-store"


def test_safe_artifact_path_blocks_traversal(tmp_path: Path):
    with pytest.raises(HTTPException) as exc:
        _safe_artifact_path(tmp_path, "../.env")
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException):
        _safe_artifact_path(tmp_path, "..")

    ok = _safe_artifact_path(tmp_path, "sample_ela.png")
    assert ok.parent == tmp_path.resolve()
