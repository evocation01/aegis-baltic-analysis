"""Async client for Fintraffic Digitraffic Marine AIS.

Provides an async HTTP client for fetching live AIS vessel locations and
metadata from the Digitraffic API, with identification headers, jittered
exponential retry, and mapping of live locations to the AIS ping schema.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING, Any, Self

import duckdb
import httpx
import pandas as pd
from core.schemas import AISPingSchema

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "DigitrafficClient",
    "DigitrafficError",
    "VesselMetadata",
    "map_location_to_ping",
    "write_snapshot",
]

BASE_URL = "https://meri.digitraffic.fi"
LOCATIONS_ENDPOINT = "/api/ais/v1/locations"
VESSELS_ENDPOINT = "/api/ais/v1/vessels"

NAV_STATUS_NAMES: dict[int, str] = {
    0: "Under way using engine",
    1: "At anchor",
    2: "Not under command",
    3: "Restricted maneuverability",
    4: "Constrained by draught",
    5: "Moored",
    6: "Aground",
    7: "Engaged in fishing",
    8: "Under way sailing",
    9: "Reserved (DG/HS/MP cat C, HSC, WIG)",
    10: "Reserved (DG/HS/MP cat A, WIG)",
    11: "Power-driven vessel towing astern",
    12: "Power-driven vessel pushing ahead/towing alongside",
    13: "Reserved",
    14: "AIS-SART active",
    15: "Undefined",
}

SHIP_TYPE_CATEGORIES: dict[int, str] = {
    30: "Fishing",
    31: "Towing",
    32: "Towing (long/wide)",
    33: "Dredging",
    34: "Diving ops",
    35: "Military ops",
    36: "Sailing",
    37: "Pleasure craft",
    50: "Pilot vessel",
    51: "Search and rescue",
    52: "Tug",
    53: "Port tender",
    54: "Anti-pollution",
    55: "Law enforcement",
}


def _ship_type_name(code: int) -> str | None:
    """Map AIS numeric ship type to a category name."""
    if code in SHIP_TYPE_CATEGORIES:
        return SHIP_TYPE_CATEGORIES[code]
    if 60 <= code <= 69:
        return "Passenger"
    if 70 <= code <= 79:
        return "Cargo"
    if 80 <= code <= 89:
        return "Tanker"
    if 90 <= code <= 99:
        return "Other"
    return None


def _nav_status_name(code: int) -> str | None:
    """Map AIS numeric navigational status to a name."""
    return NAV_STATUS_NAMES.get(code)


def _timestamp_to_utc(timestamp_s: int | None, timestamp_ms: int | None) -> datetime | None:
    """Convert Digitraffic timestamp (seconds or milliseconds) to naive UTC datetime."""
    if timestamp_ms is not None and timestamp_ms > 1_000_000_000_000:
        return datetime.fromtimestamp(timestamp_ms / 1000.0, tz=UTC).replace(tzinfo=None)
    if timestamp_s is not None and timestamp_s > 1_000_000_000:
        return datetime.fromtimestamp(timestamp_s, tz=UTC).replace(tzinfo=None)
    return None


def map_location_to_ping(
    feature: dict[str, Any],
    metadata: Mapping[int, VesselMetadata] | None = None,
) -> dict[str, Any] | None:
    """Map a Digitraffic GeoJSON Feature to an AIS ping dict.

    Returns None if the feature lacks required fields (mmsi, geometry,
    valid timestamp).
    """
    mmsi = feature.get("mmsi")
    if mmsi is None:
        return None

    geometry = feature.get("geometry")
    if not geometry or geometry.get("type") != "Point":
        return None
    coords = geometry.get("coordinates")
    if not coords or len(coords) < 2:
        return None
    lon, lat = coords[0], coords[1]

    props = feature.get("properties", {})
    sog = props.get("sog")
    if sog == 102.3:
        sog = None
    cog = props.get("cog")
    if cog == 360.0:
        cog = None
    heading = props.get("heading")
    if heading == 511:
        heading = None

    nav_status = None
    nav_stat_code = props.get("navStat")
    if nav_stat_code is not None:
        nav_status = _nav_status_name(nav_stat_code)

    timestamp_utc = _timestamp_to_utc(props.get("timestamp"), props.get("timestampExternal"))
    if timestamp_utc is None:
        return None

    meta = metadata.get(mmsi) if metadata else None
    imo = meta.imo if meta else None
    ship_type = _ship_type_name(meta.ship_type) if meta else None

    return {
        "timestamp_utc": timestamp_utc,
        "mmsi": mmsi,
        "imo": imo,
        "lat": lat,
        "lon": lon,
        "sog": sog,
        "cog": cog,
        "heading": heading,
        "nav_status": nav_status,
        "ship_type": ship_type,
        "is_kinematic_spoof": False,
    }


@dataclass(frozen=True)
class VesselMetadata:
    """Enriched vessel metadata from /vessels endpoint."""

    mmsi: int
    imo: int | None
    ship_type: int | None
    name: str | None
    call_sign: str | None
    destination: str | None


class DigitrafficError(Exception):
    """Raised when a Digitraffic request fails after retries."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class DigitrafficClient:
    """Async HTTP client for Fintraffic Digitraffic Marine AIS."""

    def __init__(
        self,
        *,
        user_agent: str = "aegis-baltic-research/0.1",
        max_retries: int = 3,
        backoff_factor: float = 0.5,
        timeout: float = 30.0,
    ) -> None:
        self._user_agent = user_agent
        self._max_retries = max_retries
        self._backoff_factor = backoff_factor
        self._timeout = httpx.Timeout(timeout)
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> Self:
        self._client = httpx.AsyncClient(
            base_url=BASE_URL,
            timeout=self._timeout,
            headers={"Digitraffic-User": self._user_agent},
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @property
    def client(self) -> httpx.AsyncClient:
        """Return the underlying AsyncClient, creating it if needed."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=BASE_URL,
                timeout=self._timeout,
                headers={"Digitraffic-User": self._user_agent},
            )
        return self._client

    async def _get_json(self, path: str, params: dict[str, str] | None = None) -> Any:
        last_exc: BaseException | None = None
        for attempt in range(self._max_retries + 1):
            try:
                resp = await self.client.get(path, params=params)
                resp.raise_for_status()
                return resp.json()
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code < 500 or attempt == self._max_retries:
                    break
                delay = self._backoff_factor * (2**attempt) + random.uniform(0, 0.1)  # noqa: S311
                await asyncio.sleep(delay)
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt == self._max_retries:
                    break
                delay = self._backoff_factor * (2**attempt) + random.uniform(0, 0.1)  # noqa: S311
                await asyncio.sleep(delay)

        status_code: int | None = None
        if last_exc is not None and hasattr(last_exc, "response"):
            resp = getattr(last_exc, "response", None)
            if resp is not None and hasattr(resp, "status_code"):
                status_code = resp.status_code
        msg = f"Request failed after {self._max_retries} retries: {last_exc}"
        raise DigitrafficError(msg, status_code=status_code)

    async def fetch_locations(
        self,
        *,
        mmsi: int | None = None,
        since: int | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch latest vessel locations from /api/ais/v1/locations."""
        params: dict[str, str] = {}
        if mmsi is not None:
            params["mmsi"] = str(mmsi)
        if since is not None:
            params["from"] = str(since)

        data = await self._get_json(LOCATIONS_ENDPOINT, params)
        features = data.get("features", [])
        if not isinstance(features, list):
            return []
        return features

    async def fetch_metadata(self) -> dict[int, VesselMetadata]:
        """Fetch vessel metadata from /api/ais/v1/vessels and index by MMSI."""
        data = await self._get_json(VESSELS_ENDPOINT)
        vessels = data.get("vessels", [])
        if not isinstance(vessels, list):
            return {}

        result: dict[int, VesselMetadata] = {}
        for v in vessels:
            mmsi = v.get("mmsi")
            if mmsi is None:
                continue
            result[mmsi] = VesselMetadata(
                mmsi=mmsi,
                imo=v.get("imo"),
                ship_type=v.get("shipType"),
                name=v.get("name"),
                call_sign=v.get("callSign"),
                destination=v.get("destination"),
            )
        return result

    async def fetch_pings(
        self,
        *,
        mmsi: int | None = None,
        since: int | None = None,
        include_metadata: bool = True,
    ) -> list[dict[str, Any]]:
        """Fetch locations and optionally enrich with vessel metadata."""
        features = await self.fetch_locations(mmsi=mmsi, since=since)
        metadata = await self.fetch_metadata() if include_metadata else {}
        pings = []
        for f in features:
            ping = map_location_to_ping(f, metadata)
            if ping:
                pings.append(ping)

        if pings:
            df = pd.DataFrame(pings)
            AISPingSchema.validate(df, lazy=True)
        return pings

    async def run_poller(
        self,
        *,
        snapshot_dir: Path | None = None,
        max_polls: int = 10,
        poll_interval: float = 60.0,
        mmsi: int | None = None,
    ) -> int:
        """Poll locations repeatedly, writing snapshots if directory provided.

        Returns total pings collected.
        """
        if snapshot_dir:
            snapshot_dir.mkdir(parents=True, exist_ok=True)

        total = 0
        for _ in range(max_polls):
            pings = await self.fetch_pings(mmsi=mmsi)
            total += len(pings)
            if snapshot_dir and pings:
                ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
                snap_path = snapshot_dir / f"digitraffic_snapshot_{ts}.parquet"
                write_snapshot(pings, snap_path)
            await asyncio.sleep(poll_interval)
        return total


def _q(path: Path | str) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def write_snapshot(pings: list[dict[str, Any]], path: Path) -> None:
    """Write a snapshot of pings to Parquet using DuckDB."""
    df = pd.DataFrame(pings)
    if df.empty:
        return
    con = duckdb.connect(":memory:")
    try:
        con.execute("CREATE OR REPLACE TEMP VIEW pings AS SELECT * FROM df")
        con.execute(f"COPY pings TO {_q(path)} (FORMAT PARQUET, COMPRESSION zstd)")
    finally:
        con.close()
