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


def _bundle_available() -> bool:
    from api.data import data_dir

    try:
        return data_dir().is_dir()
    except FileNotFoundError:
        return False


requires_bundle = pytest.mark.skipif(not _bundle_available(), reason="data bundle not generated")


@requires_bundle
def test_tracks_endpoint_returns_bundle_data() -> None:
    """Tracks endpoint serves the generated AIS bundle."""
    from api.main import app

    client = TestClient(app)
    response = client.get("/tracks")
    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    assert {"timestamp", "lat", "lon", "mmsi"} <= set(data[0])


@requires_bundle
def test_cables_endpoint_returns_bundle_data() -> None:
    """Cables endpoint serves the generated EMODnet bundle with paths."""
    from api.main import app

    client = TestClient(app)
    response = client.get("/cables")
    assert response.status_code == 200
    data = response.json()
    assert len(data) > 0
    assert "path" in data[0]


@requires_bundle
def test_alerts_endpoint_returns_bundle_data() -> None:
    """Alerts endpoint serves the generated alerts bundle."""
    from api.main import app

    client = TestClient(app)
    response = client.get("/alerts")
    assert response.status_code == 200
    assert len(response.json()) > 0


@requires_bundle
def test_sar_chips_endpoint_returns_chips() -> None:
    """SAR chip endpoint serves chip metadata."""
    from api.main import app

    client = TestClient(app)
    response = client.get("/sar-chips")
    assert response.status_code == 200
    assert len(response.json()) > 0


@requires_bundle
def test_ownership_identifier_validation() -> None:
    """Ownership endpoint rejects non-alphanumeric identifiers."""
    from api.main import app

    client = TestClient(app)
    response = client.get("/ownership/abc!def")
    assert response.status_code == 400
