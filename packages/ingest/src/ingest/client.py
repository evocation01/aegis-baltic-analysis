"""Rate-limited async HTTP clients for data ingestion.

Provides an async HTTP client with token-bucket rate limiting and
respectful concurrency controls for fetching remote data sources.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from types import TracebackType
from typing import Self

import httpx

__all__ = ["IngestClient", "IngestClientError", "RateLimiter"]


@dataclass
class RateLimiter:
    """Token-bucket rate limiter for async HTTP requests.

    Parameters
    ----------
    rate:
        Maximum requests per second.
    burst:
        Maximum burst size (tokens accumulated when idle).

    """

    rate: float
    burst: int

    def __post_init__(self) -> None:
        self._tokens: float = float(self.burst)
        self._last: float = time.monotonic()
        self._lock: asyncio.Lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Wait until a token is available, then consume one."""
        while True:
            async with self._lock:
                now = time.monotonic()
                elapsed = now - self._last
                self._last = now
                self._tokens = min(self.burst, self._tokens + elapsed * self.rate)
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return
                wait = (1.0 - self._tokens) / self.rate
            await asyncio.sleep(wait)


@dataclass
class IngestClientError(Exception):
    """Raised when an ingestion request fails after retries."""

    status_code: int | None
    message: str

    def __str__(self) -> str:
        return f"IngestClientError(status={self.status_code}): {self.message}"


class IngestClient:
    """Async HTTP client with rate limiting, retries, and timeout controls."""

    def __init__(
        self,
        *,
        rate_limit: float = 10.0,
        burst: int = 20,
        timeout: float = 30.0,
        max_retries: int = 3,
        backoff_factor: float = 0.5,
    ) -> None:
        self._rate_limiter = RateLimiter(rate=rate_limit, burst=burst)
        self._timeout = httpx.Timeout(timeout)
        self._max_retries = max_retries
        self._backoff_factor = backoff_factor
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> Self:
        self._client = httpx.AsyncClient(timeout=self._timeout)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._client is not None:
            await self._client.aclose()

    @property
    def client(self) -> httpx.AsyncClient:
        """Return the underlying httpx.AsyncClient, opening it if needed."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def get(
        self,
        url: str,
        *,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Perform a rate-limited GET request with retry logic."""
        last_error: httpx.HTTPStatusError | None = None
        for attempt in range(self._max_retries + 1):
            await self._rate_limiter.acquire()
            try:
                response = await self.client.get(url, params=params, headers=headers)
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                last_error = exc
                if exc.response.status_code < 500 or attempt == self._max_retries:
                    break
                await asyncio.sleep(self._backoff_factor * (2**attempt))
            except httpx.RequestError:
                if attempt == self._max_retries:
                    raise
                await asyncio.sleep(self._backoff_factor * (2**attempt))
            else:
                return response

        assert last_error is not None
        raise IngestClientError(
            status_code=last_error.response.status_code if last_error.response else None,
            message=str(last_error),
        )

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
