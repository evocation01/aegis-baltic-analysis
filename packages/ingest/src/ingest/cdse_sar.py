"""CDSE (Copernicus Data Space Ecosystem) Sentinel-1 GRD product fetcher.

Implements OAuth2 client-credentials flow, product search via OData API,
download with resume capability, and DuckDB-backed quota ledger for
daily/monthly API call limits.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
import types
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Self

import duckdb
import httpx

CDSE_MONTHLY_PU_LIMIT: int = 8_000

__all__ = [
    "CDSEConfig",
    "CDSEError",
    "ProductMetadata",
    "QuotaConfig",
    "QuotaExceededError",
    "QuotaLedger",
    "Sentinel1GRDFetcher",
]


class CDSEError(Exception):
    """Base exception for CDSE client errors."""


class QuotaExceededError(CDSEError):
    """Raised when daily or monthly quota is exhausted."""


@dataclass(frozen=True)
class QuotaConfig:
    """Quota limits for CDSE API usage."""

    daily_limit: int = 10_000
    monthly_limit: int = CDSE_MONTHLY_PU_LIMIT


@dataclass(frozen=True)
class CDSEConfig:
    """Configuration for CDSE Sentinel-1 fetcher."""

    client_id: str
    client_secret: str
    token_url: str = (
        "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    )
    catalog_url: str = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
    download_url_template: str = (
        "https://download.dataspace.copernicus.eu/odata/v1/Products({id})/$value"
    )
    quota_db_path: Path = Path("cdse_quota.duckdb")
    quota: QuotaConfig = field(default_factory=QuotaConfig)
    request_timeout: float = 30.0
    download_chunk_size: int = 1_048_576
    max_retries: int = 3


@dataclass(frozen=True)
class ProductMetadata:
    """Sentinel-1 GRD product metadata from OData catalog."""

    id: str
    name: str
    sensing_start: datetime
    sensing_stop: datetime
    geometry: dict[str, Any]
    size_bytes: int
    polarisation: str
    orbit_direction: str
    product_type: str
    checksum: str | None = None


def _parse_odata_datetime(value: str) -> datetime:
    """Parse OData ISO-8601 datetime (trailing Z into UTC offset)."""
    return datetime.fromisoformat(value)


def _odata_dt(dt: datetime) -> str:
    """Format a datetime for OData as ISO-8601 with a trailing Z."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _odata_string_filter(name: str, value: str) -> str:
    """Build OData string attribute filter fragment."""
    return (
        f"Attributes/OData.CSC.StringAttribute/any(att: att/Name eq '{name}' "
        f"and att/OData.CSC.StringAttribute/Value eq '{value}')"
    )


def product_from_odata(item: dict[str, Any]) -> ProductMetadata:
    """Build ProductMetadata from a raw OData catalog item."""
    attrs = {a["Name"]: a["Value"] for a in item.get("Attributes", [])}
    return ProductMetadata(
        id=item["Id"],
        name=item["Name"],
        sensing_start=_parse_odata_datetime(item["ContentDate"]["Start"]),
        sensing_stop=_parse_odata_datetime(item["ContentDate"]["End"]),
        geometry=item.get("GeoFootprint", {}) or {},
        size_bytes=int(item.get("Size", 0) or 0),
        polarisation=str(attrs.get("polarisationMode", "")),
        orbit_direction=str(attrs.get("orbitDirection", "")),
        product_type=str(attrs.get("productType", "")),
        checksum=attrs.get("checksum"),
    )


class TokenCache:
    """In-memory OAuth2 token cache with safety margin on expiry."""

    def __init__(self) -> None:
        self._token: str | None = None
        self._expires_at: float = 0.0

    def get(self) -> str | None:
        if self._token is not None and time.time() < self._expires_at - 60.0:
            return self._token
        return None

    def set(self, token: str, expires_in: int) -> None:
        self._token = token
        self._expires_at = time.time() + expires_in


class QuotaLedger:
    """DuckDB-backed quota ledger for daily/monthly API call tracking."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = Path(db_path)
        self._conn: duckdb.DuckDBPyConnection | None = None
        self._init_db()

    def _init_db(self) -> None:
        self._conn = duckdb.connect(str(self._db_path))
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS sar_quota_ledger (
                date_key DATE NOT NULL,
                month_key DATE NOT NULL,
                calls INTEGER NOT NULL DEFAULT 0,
                bytes_downloaded BIGINT NOT NULL DEFAULT 0,
                PRIMARY KEY (date_key, month_key)
            )
        """)

    def _ensure_open(self) -> duckdb.DuckDBPyConnection:
        if self._conn is None:
            msg = "QuotaLedger is closed"
            raise CDSEError(msg)
        return self._conn

    @staticmethod
    def _keys(now: datetime | None = None) -> tuple[date, date]:
        """Return (date_key, month_key) for the current UTC time."""
        now = now or datetime.now(UTC)
        return now.date(), now.date().replace(day=1)

    def check_quota(self, daily_limit: int, monthly_limit: int) -> bool:
        """Return True if both daily and monthly quotas allow another call."""
        conn = self._ensure_open()
        date_key, month_key = self._keys()
        row = conn.execute(
            "SELECT calls FROM sar_quota_ledger WHERE date_key = ? AND month_key = ?",
            (date_key, month_key),
        ).fetchone()
        if row is not None and row[0] >= daily_limit:
            return False
        month_row = conn.execute(
            "SELECT SUM(calls) FROM sar_quota_ledger WHERE month_key = ?",
            (month_key,),
        ).fetchone()
        monthly_calls = month_row[0] if month_row and month_row[0] is not None else 0
        return monthly_calls < monthly_limit

    def increment(self, bytes_downloaded: int = 0) -> None:
        """Increment the call counter for the current day/month."""
        conn = self._ensure_open()
        date_key, month_key = self._keys()
        conn.execute(
            """
            INSERT INTO sar_quota_ledger (date_key, month_key, calls, bytes_downloaded)
            VALUES (?, ?, 1, ?)
            ON CONFLICT (date_key, month_key) DO UPDATE SET
                calls = sar_quota_ledger.calls + 1,
                bytes_downloaded = sar_quota_ledger.bytes_downloaded + EXCLUDED.bytes_downloaded
        """,
            (date_key, month_key, bytes_downloaded),
        )

    def get_usage(self) -> dict[str, int]:
        """Return current daily and monthly usage counts and bytes."""
        conn = self._ensure_open()
        date_key, month_key = self._keys()
        daily_sql = (
            "SELECT calls, bytes_downloaded FROM sar_quota_ledger "
            "WHERE date_key = ? AND month_key = ?"
        )
        daily_row = conn.execute(daily_sql, (date_key, month_key)).fetchone()
        monthly_sql = (
            "SELECT SUM(calls), SUM(bytes_downloaded) FROM sar_quota_ledger WHERE month_key = ?"
        )
        monthly_row = conn.execute(monthly_sql, (month_key,)).fetchone()
        return {
            "daily_calls": int(daily_row[0]) if daily_row else 0,
            "daily_bytes": int(daily_row[1]) if daily_row else 0,
            "monthly_calls": int(monthly_row[0])
            if monthly_row and monthly_row[0] is not None
            else 0,
            "monthly_bytes": int(monthly_row[1])
            if monthly_row and monthly_row[1] is not None
            else 0,
        }

    def close(self) -> None:
        """Close the DuckDB connection if open."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None


class Sentinel1GRDFetcher:
    """Fetches Sentinel-1 GRD products from CDSE with quota enforcement."""

    def __init__(self, config: CDSEConfig) -> None:
        self._config = config
        self._token_cache = TokenCache()
        self._quota = QuotaLedger(config.quota_db_path)
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self._config.request_timeout)
        return self._client

    async def _get_token(self) -> str:
        cached = self._token_cache.get()
        if cached is not None:
            return cached
        client = await self._get_client()
        data = {
            "grant_type": "client_credentials",
            "client_id": self._config.client_id,
            "client_secret": self._config.client_secret,
        }
        resp = await client.post(self._config.token_url, data=data)
        if resp.status_code != 200:
            msg = f"Token request failed with status {resp.status_code}"
            raise CDSEError(msg)
        payload = resp.json()
        token = payload["access_token"]
        expires_in = int(payload.get("expires_in", 3600))
        self._token_cache.set(token, expires_in)
        return token

    async def _request_with_retry(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> httpx.Response:
        client = await self._get_client()
        last_exc: Exception | None = None
        for attempt in range(self._config.max_retries):
            try:
                resp = await client.request(method, url, **kwargs)
                if resp.status_code == 429:
                    await asyncio.sleep(2**attempt)
                    continue
                resp.raise_for_status()
                return resp
            except (httpx.RequestError, httpx.HTTPStatusError) as e:
                last_exc = e
                if attempt < self._config.max_retries - 1:
                    await asyncio.sleep(2**attempt)
        msg = f"Request failed after {self._config.max_retries} attempts"
        raise CDSEError(msg) from last_exc

    def _ensure_quota(self) -> None:
        if not self._quota.check_quota(
            self._config.quota.daily_limit, self._config.quota.monthly_limit
        ):
            usage = self._quota.get_usage()
            msg = (
                f"Quota exceeded: "
                f"{usage['daily_calls']}/{self._config.quota.daily_limit} daily; monthly: "
                f"{usage['monthly_calls']}/{self._config.quota.monthly_limit}"
            )
            raise QuotaExceededError(msg)

    async def search_products(
        self,
        bbox: tuple[float, float, float, float],
        start_date: datetime,
        end_date: datetime,
        polarisation: str | None = None,
        product_type: str | None = None,
        max_results: int = 100,
        alerts: dict[str, Any] | None = None,
    ) -> list[ProductMetadata]:
        """Search Sentinel-1 GRD products via the OData catalog API.

        Optionally restrict the query to a set of alerts (e.g. cable-proximity
        AIS blackouts, top-decile NFA anomalies, scheduled sweeps). When
        alerts are provided, the OData filter is extended to intersect with
        each alert's bounding box and temporal window.
        """
        self._ensure_quota()
        token = await self._get_token()
        headers = {"Authorization": f"Bearer {token}"}

        min_lon, min_lat, max_lon, max_lat = bbox
        poly = (
            f"POLYGON(({min_lon} {min_lat},{max_lon} {min_lat},"
            f"{max_lon} {max_lat},{min_lon} {max_lat},{min_lon} {min_lat}))"
        )
        filter_parts = [
            "Collection/Name eq 'SENTINEL-1'",
            f"OData.CSC.Intersects(area=geography'SRID=4326;{poly}')",
            f"ContentDate/Start ge {_odata_dt(start_date)}",
            f"ContentDate/Start le {_odata_dt(end_date)}",
        ]
        if product_type:
            filter_parts.append(_odata_string_filter("productType", product_type))
        if polarisation:
            # Use polarisationChannels (actual attribute name) instead of polarisationMode
            filter_parts.append(_odata_string_filter("polarisationChannels", polarisation))

        if alerts:
            for alert in alerts.get("items", []):
                alert_type = alert.get("type", "")
                if alert_type == "cable_proximity":
                    # Extend filter with alert bbox intersection
                    ab = alert.get("bbox", None)
                    if ab:
                        a_min_lon, a_min_lat, a_max_lon, a_max_lat = ab
                        apoly = (
                            f"POLYGON(({a_min_lon} {a_min_lat},"
                            f"{a_max_lon} {a_min_lat},{a_max_lon} {a_max_lat},"
                            f"{a_min_lon} {a_max_lat}))"
                        )
                        filter_parts.append(
                            f"OData.CSC.Intersects(area=geography'SRID=4326;{apoly}')"
                        )
                elif alert_type in {"nfa_anomaly", "scheduled_sweep"}:
                    ast = alert.get("start_date", None)
                    aet = alert.get("end_date", None)
                    if ast and aet:
                        filter_parts.append(f"ContentDate/Start ge {_odata_dt(ast)}")
                        filter_parts.append(f"ContentDate/Start le {_odata_dt(aet)}")

        params = {
            "$filter": " and ".join(filter_parts),
            "$top": max_results,
            "$orderby": "ContentDate/Start desc",
        }

        resp = await self._request_with_retry(
            "GET", self._config.catalog_url, headers=headers, params=params
        )
        self._quota.increment()
        data = resp.json()
        return [product_from_odata(item) for item in data.get("value", [])]

    async def download_product(
        self,
        product: ProductMetadata,
        output_dir: Path,
        resume: bool = True,
    ) -> Path:
        """Download a Sentinel-1 GRD product with resume support."""
        self._ensure_quota()
        token = await self._get_token()
        headers = {"Authorization": f"Bearer {token}"}
        url = self._config.download_url_template.format(id=product.id)

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        safe_name = product.name.replace("/", "_").replace("\\", "_")
        output_path = output_dir / f"{safe_name}.zip"
        temp_path = output_dir / f".{safe_name}.zip.part"

        file_size = 0
        download_headers = dict(headers)
        if resume and temp_path.exists():
            file_size = temp_path.stat().st_size
            download_headers["Range"] = f"bytes={file_size}-"

        client = await self._get_client()
        resp = await client.get(url, headers=download_headers, timeout=None)
        if resp.status_code == 416:
            temp_path.unlink(missing_ok=True)
            file_size = 0
            resp = await client.get(url, headers=headers, timeout=None)
        resp.raise_for_status()

        mode = "ab" if file_size > 0 and resp.status_code == 206 else "wb"
        bytes_written = 0
        with temp_path.open(mode) as f:
            async for chunk in resp.aiter_bytes(self._config.download_chunk_size):
                f.write(chunk)
                bytes_written += len(chunk)

        if product.checksum:
            computed = _compute_md5(temp_path)
            if computed.lower() != product.checksum.lower():
                temp_path.unlink(missing_ok=True)
                msg = f"Checksum mismatch for {product.name}"
                raise CDSEError(msg)

        temp_path.rename(output_path)
        self._quota.increment(bytes_written)
        return output_path

    def get_quota_usage(self) -> dict[str, int]:
        """Return current quota usage statistics."""
        return self._quota.get_usage()

    async def close(self) -> None:
        """Close the HTTP client session if open."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._quota.close()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: object,
        exc_tb: types.TracebackType | None,
    ) -> None:
        await self.close()


def _compute_md5(path: Path) -> str:
    hash_md5 = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1_048_576), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()
