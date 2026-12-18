"""Tests for the IngestClient package."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient, MockTransport, Request, Response
from ingest.client import IngestClient, IngestClientError, RateLimiter

# =================== RateLimiter tests ===================


def test_rate_limiter_defaults() -> None:
    """Test RateLimiter default construction."""
    limiter = RateLimiter(rate=10.0, burst=5)
    assert limiter.rate == 10.0
    assert limiter.burst == 5
    assert limiter._tokens == 5.0


@pytest.mark.asyncio
async def test_rate_limiter_acquire_consumes_token() -> None:
    """Test RateLimiter.acquire consumes a token."""
    limiter = RateLimiter(rate=100.0, burst=5)
    await limiter.acquire()
    assert limiter._tokens == 4.0


@pytest.mark.asyncio
async def test_rate_limiter_initial_burst() -> None:
    """Test RateLimiter starts with full burst."""
    limiter = RateLimiter(rate=100.0, burst=2)
    await limiter.acquire()
    await limiter.acquire()
    assert limiter._tokens < 0.01


@pytest.mark.asyncio
async def test_rate_limiter_acquire_wait_path() -> None:
    """Test RateLimiter.acquire enters wait path when tokens < 1."""
    limiter = RateLimiter(rate=1.0, burst=1)
    await limiter.acquire()
    # Second acquire should trigger wait path (tokens = 0.0 < 1.0)
    import time as _time

    start = _time.monotonic()
    await limiter.acquire()
    elapsed = _time.monotonic() - start
    # Should have waited at least some time (rate=1.0, tokens=0 → wait=1.0s)
    assert elapsed >= 0.5  # minimum half-second due to jitter/timing


# =================== IngestClient context manager tests ===================


@pytest.mark.asyncio
async def test_ingest_client_context_manager() -> None:
    """Test IngestClient async context manager."""
    async with IngestClient() as client:
        assert client._max_retries == 3
        assert client._backoff_factor == 0.5
        assert client._client is not None


@pytest.mark.asyncio
async def test_ingest_client_close() -> None:
    """Test close method."""
    client = IngestClient()
    await client.close()
    assert client._client is None


@pytest.mark.asyncio
async def test_ingest_client_close_idempotent() -> None:
    """Test close is idempotent."""
    client = IngestClient()
    await client.close()
    await client.close()


# =================== IngestClient client property tests ===================


@pytest.mark.asyncio
async def test_ingest_client_property_lazy_create() -> None:
    """Test client property lazily creates AsyncClient."""
    client = IngestClient()
    assert client._client is None
    httpx_client = client.client
    assert httpx_client is not None


@pytest.mark.asyncio
async def test_ingest_client_close_with_client() -> None:
    """Test close with an existing client."""
    client = IngestClient()
    # Create a client via the property
    _ = client.client
    assert client._client is not None
    await client.close()
    assert client._client is None


# =================== IngestClient get() with MockTransport ===================


def _make_responses(responses_data: list[Response]) -> Any:
    """Create a handler function that returns sequential responses."""
    data = list(responses_data)
    call_count = [0]

    def handler(_request: Request) -> Response:
        idx = call_count[0]
        call_count[0] += 1
        if idx < len(data):
            return data[idx]
        return Response(500, json={"error": "no more responses"})

    return handler


@pytest.mark.asyncio
async def test_ingest_client_get_success() -> None:
    """Test successful GET request."""
    handler = _make_responses([Response(200, json={"data": "test"})])
    transport = MockTransport(handler)

    async with IngestClient() as client:
        client._client = AsyncClient(transport=transport)
        result = await client.get("http://test/data")
        assert result.status_code == 200
        assert result.json() == {"data": "test"}


@pytest.mark.asyncio
async def test_ingest_client_get_with_params() -> None:
    """Test GET with params."""
    handler = _make_responses([Response(200, json={"data": "test"})])
    transport = MockTransport(handler)

    async with IngestClient() as client:
        client._client = AsyncClient(transport=transport)
        result = await client.get("http://test/data", params={"key": "value"})
        assert result.status_code == 200


@pytest.mark.asyncio
async def test_ingest_client_get_no_retry_on_404() -> None:
    """Test no retry on 4xx error."""
    handler = _make_responses([Response(404, json={"error": "not found"})])
    transport = MockTransport(handler)

    async with IngestClient(max_retries=2) as client:
        client._client = AsyncClient(transport=transport)
        with pytest.raises(IngestClientError) as exc_info:
            await client.get("http://test/data")
        assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_ingest_client_get_retry_on_500_then_success() -> None:
    """Test retry on 5xx then success."""
    handler = _make_responses([
        Response(500, json={"error": "server"}),
        Response(200, json={"data": "ok"}),
    ])
    transport = MockTransport(handler)

    async with IngestClient(max_retries=2, backoff_factor=0.001) as client:
        client._client = AsyncClient(transport=transport)
        result = await client.get("http://test/data")
        assert result.status_code == 200
        assert result.json() == {"data": "ok"}


@pytest.mark.asyncio
async def test_ingest_client_get_exhausts_retries_on_500() -> None:
    """Test exhausting retries on persistent 5xx."""
    handler = _make_responses([Response(500, json={"error": "server"})] * 4)
    transport = MockTransport(handler)

    async with IngestClient(max_retries=3, backoff_factor=0.001) as client:
        client._client = AsyncClient(transport=transport)
        with pytest.raises(IngestClientError) as exc_info:
            await client.get("http://test/data")
        assert exc_info.value.status_code == 500


@pytest.mark.asyncio
async def test_ingest_client_get_retry_on_request_error_then_success() -> None:
    """Test retry on connection error then success."""
    import httpx

    handler_calls = [0]

    def handler(_request: Request) -> Response:
        handler_calls[0] += 1
        if handler_calls[0] == 1:
            error_msg = "Connection refused"
            raise httpx.RequestError(error_msg)
        return Response(200, json={"data": "ok"})

    transport = MockTransport(handler)

    async with IngestClient(max_retries=2, backoff_factor=0.001) as client:
        client._client = AsyncClient(transport=transport)
        result = await client.get("http://test/data")
        assert result.status_code == 200


@pytest.mark.asyncio
async def test_ingest_client_get_exhausts_retries_on_request_error() -> None:
    """Test exhausting retries on persistent connection error."""
    import httpx

    def handler(_request: Request) -> Response:
        error_msg = "Connection refused"
        raise httpx.RequestError(error_msg)

    transport = MockTransport(handler)

    async with IngestClient(max_retries=2, backoff_factor=0.001) as client:
        client._client = AsyncClient(transport=transport)
        with pytest.raises(httpx.RequestError):
            await client.get("http://test/data")


# =================== IngestClientError tests ===================


def test_ingest_client_error_message() -> None:
    """Test IngestClientError message formatting."""
    error = IngestClientError(status_code=404, message="Not Found")
    assert "status=404" in str(error)


def test_ingest_client_error_missing_status() -> None:
    """Test IngestClientError without status code."""
    error = IngestClientError(status_code=None, message="Connection failed")
    assert "status=None" in str(error)
