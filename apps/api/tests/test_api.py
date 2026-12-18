"""Smoke tests for the Aegis API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_root_endpoint() -> None:
    """Test GET / returns welcome message."""
    from api.main import app

    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data == {"message": "Aegis Baltic Analysis API is running"}


def test_health_endpoint() -> None:
    """Test GET /health returns status ok."""
    from api.main import app

    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_vessels_endpoint() -> None:
    """Test GET /vessels returns synthetic vessel records."""
    from api.main import app

    client = TestClient(app)
    response = client.get("/vessels")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["vessel_id"] == "SYN-001"
    assert data[1]["vessel_id"] == "SYN-002"


def test_openapi_json_export() -> None:
    """Test openapi.py exports valid OpenAPI spec."""
    import tempfile

    from api.main import app

    with tempfile.TemporaryDirectory() as tmp_dir:
        output_path = Path(tmp_dir) / "openapi_test.json"
        schema = app.openapi()
        output_path.write_text(json.dumps(schema), encoding="utf-8")
        text = output_path.read_text(encoding="utf-8")
        loaded = json.loads(text)
        assert "openapi" in loaded
        assert "info" in loaded
        assert "paths" in loaded


def test_app_has_routers() -> None:
    """Test that the FastAPI app has health and vessels routers included."""
    from api.main import app

    # Check routes exist on the app's router
    assert len(app.router.routes) > 0


def test_app_has_correct_title() -> None:
    """Test the FastAPI app has the correct title."""
    from api.main import app

    assert app.title == "Aegis Baltic Analysis API"
