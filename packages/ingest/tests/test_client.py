"""Smoke tests for the IngestClient package."""

from __future__ import annotations

import pytest
from ingest.client import IngestClient, IngestClientError, RateLimiter


def test_rate_limiter_deterministic() -> None:
    """Test RateLimiter is deterministic given same rate/burst."""
    limiter = RateLimiter(rate=10.0, burst=5)
    assert limiter.rate == 10.0
    assert limiter.burst == 5


def test_rate_limiter_initial_tokens() -> None:
    """Test RateLimiter starts with burst tokens."""
    limiter = RateLimiter(rate=10.0, burst=5)
    assert limiter._tokens == 5.0


def test_ingest_client_error_message() -> None:
    """Test IngestClientError formats correctly."""
    error = IngestClientError(status_code=404, message="Not Found")
    assert "status=404" in str(error)


def test_ingest_client_error_missing_status() -> None:
    """Test IngestClientError without status_code."""
    error = IngestClientError(status_code=None, message="Connection failed")
    assert "status=None" in str(error)


def test_ingest_client_init_defaults() -> None:
    """Test IngestClient defaults are set correctly."""
    client = IngestClient()
    assert client._max_retries == 3
    assert client._backoff_factor == 0.5
    assert client._timeout is not None
