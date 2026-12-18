"""Tests for the Digitraffic async client."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import duckdb
import httpx
import pandas as pd
import pytest
from ingest.digitraffic import (
    BASE_URL,
    LOCATIONS_ENDPOINT,
    VESSELS_ENDPOINT,
    DigitrafficClient,
    DigitrafficError,
    VesselMetadata,
    _nav_status_name,
    _ship_type_name,
    _timestamp_to_utc,
    map_location_to_ping,
    write_snapshot,
)

# =================== Helper function tests ===================


def test_ship_type_name_fishing() -> None:
    """Test ship type mapping for fishing (30)."""
    assert _ship_type_name(30) == "Fishing"


def test_ship_type_name_towing() -> None:
    """Test ship type mapping for towing (31)."""
    assert _ship_type_name(31) == "Towing"


def test_ship_type_name_passenger_range() -> None:
    """Test ship type mapping for passenger range (60-69)."""
    for code in [60, 65, 69]:
        assert _ship_type_name(code) == "Passenger"


def test_ship_type_name_cargo_range() -> None:
    """Test ship type mapping for cargo range (70-79)."""
    for code in [70, 75, 79]:
        assert _ship_type_name(code) == "Cargo"


def test_ship_type_name_tanker_range() -> None:
    """Test ship type mapping for tanker range (80-89)."""
    for code in [80, 85, 89]:
        assert _ship_type_name(code) == "Tanker"


def test_ship_type_name_other_range() -> None:
    """Test ship type mapping for other range (90-99)."""
    for code in [90, 95, 99]:
        assert _ship_type_name(code) == "Other"


def test_ship_type_name_unknown() -> None:
    """Test ship type mapping returns None for unknown codes."""
    assert _ship_type_name(999) is None
    assert _ship_type_name(-1) is None


def test_nav_status_name_known() -> None:
    """Test nav status mapping for known codes."""
    assert _nav_status_name(0) == "Under way using engine"
    assert _nav_status_name(1) == "At anchor"
    assert _nav_status_name(15) == "Undefined"


def test_nav_status_name_unknown() -> None:
    """Test nav status mapping returns None for unknown codes."""
    assert _nav_status_name(99) is None
    assert _nav_status_name(-1) is None


def test_timestamp_to_utc_ms() -> None:
    """Test timestamp conversion from milliseconds."""
    ts_ms = 1_700_000_000_000
    result = _timestamp_to_utc(None, ts_ms)
    assert result is not None
    assert result.year == 2023
    assert result.month == 11
    assert result.tzinfo is None


def test_timestamp_to_utc_s() -> None:
    """Test timestamp conversion from seconds."""
    ts_s = 1_700_000_000
    result = _timestamp_to_utc(ts_s, None)
    assert result is not None
    assert result.year == 2023
    assert result.month == 11
    assert result.tzinfo is None


def test_timestamp_to_utc_prefers_ms() -> None:
    """Test ms timestamp takes precedence when both provided."""
    ts_s = 1_700_000_000
    ts_ms = 1_700_000_000_000
    result = _timestamp_to_utc(ts_s, ts_ms)
    assert result is not None
    assert result.year == 2023


def test_timestamp_to_utc_none() -> None:
    """Test timestamp conversion returns None for invalid/None inputs."""
    assert _timestamp_to_utc(None, None) is None
    assert _timestamp_to_utc(0, 0) is None
    assert _timestamp_to_utc(-1, -1) is None


# =================== map_location_to_ping tests ===================


def test_map_location_to_ping_valid() -> None:
    """Test mapping a valid GeoJSON feature to ping."""
    feature = {
        "mmsi": 2190064,
        "geometry": {"type": "Point", "coordinates": [11.519047, 56.716570]},
        "properties": {
            "sog": 10.5,
            "cog": 180.0,
            "heading": 185,
            "navStat": 0,
            "timestamp": 1_700_000_000,
        },
    }
    result = map_location_to_ping(feature)
    assert result is not None
    assert result["mmsi"] == 2190064
    assert result["lat"] == 56.716570
    assert result["lon"] == 11.519047
    assert result["sog"] == 10.5
    assert result["cog"] == 180.0
    assert result["heading"] == 185
    assert result["nav_status"] == "Under way using engine"
    assert result["is_kinematic_spoof"] is False


def test_map_location_to_ping_missing_mmsi() -> None:
    """Test mapping returns None when mmsi is missing."""
    feature = {
        "geometry": {"type": "Point", "coordinates": [11.519047, 56.716570]},
        "properties": {"timestamp": 1_700_000_000},
    }
    assert map_location_to_ping(feature) is None


def test_map_location_to_ping_missing_geometry() -> None:
    """Test mapping returns None when geometry is missing."""
    feature = {"mmsi": 2190064, "properties": {"timestamp": 1_700_000_000}}
    assert map_location_to_ping(feature) is None


def test_map_location_to_ping_invalid_geometry() -> None:
    """Test mapping returns None for non-Point geometry."""
    feature = {
        "mmsi": 2190064,
        "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 1]]},
        "properties": {"timestamp": 1_700_000_000},
    }
    assert map_location_to_ping(feature) is None


def test_map_location_to_ping_missing_coords() -> None:
    """Test mapping returns None when coordinates are missing."""
    feature = {
        "mmsi": 2190064,
        "geometry": {"type": "Point", "coordinates": []},
        "properties": {"timestamp": 1_700_000_000},
    }
    assert map_location_to_ping(feature) is None


def test_map_location_to_ping_sentinel_sog() -> None:
    """Test mapping converts SOG 102.3 sentinel to None."""
    feature = {
        "mmsi": 2190064,
        "geometry": {"type": "Point", "coordinates": [11.519047, 56.716570]},
        "properties": {"sog": 102.3, "timestamp": 1_700_000_000},
    }
    result = map_location_to_ping(feature)
    assert result is not None
    assert result["sog"] is None


def test_map_location_to_ping_sentinel_cog() -> None:
    """Test mapping converts COG 360.0 sentinel to None."""
    feature = {
        "mmsi": 2190064,
        "geometry": {"type": "Point", "coordinates": [11.519047, 56.716570]},
        "properties": {"cog": 360.0, "timestamp": 1_700_000_000},
    }
    result = map_location_to_ping(feature)
    assert result is not None
    assert result["cog"] is None


def test_map_location_to_ping_sentinel_heading() -> None:
    """Test mapping converts heading 511 sentinel to None."""
    feature = {
        "mmsi": 2190064,
        "geometry": {"type": "Point", "coordinates": [11.519047, 56.716570]},
        "properties": {"heading": 511, "timestamp": 1_700_000_000},
    }
    result = map_location_to_ping(feature)
    assert result is not None
    assert result["heading"] is None


def test_map_location_to_ping_no_timestamp() -> None:
    """Test mapping returns None when timestamp is missing."""
    feature = {
        "mmsi": 2190064,
        "geometry": {"type": "Point", "coordinates": [11.519047, 56.716570]},
        "properties": {},
    }
    assert map_location_to_ping(feature) is None


def test_map_location_to_ping_with_metadata() -> None:
    """Test mapping enriches with vessel metadata."""
    feature = {
        "mmsi": 2190064,
        "geometry": {"type": "Point", "coordinates": [11.519047, 56.716570]},
        "properties": {"timestamp": 1_700_000_000},
    }
    metadata: Mapping[int, VesselMetadata] = {
        2190064: VesselMetadata(
            mmsi=2190064,
            imo=1234567,
            ship_type=70,
            name="Test Vessel",
            call_sign="OY123",
            destination="Helsinki",
        )
    }
    result = map_location_to_ping(feature, metadata)
    assert result is not None
    assert result["imo"] == 1234567
    assert result["ship_type"] == "Cargo"


# =================== DigitrafficError tests ===================


def test_digitraffic_error_message() -> None:
    """Test DigitrafficError message."""
    error = DigitrafficError("Request failed", status_code=500)
    assert str(error) == "Request failed"
    assert error.status_code == 500


def test_digitraffic_error_no_status() -> None:
    """Test DigitrafficError without status code."""
    error = DigitrafficError("Connection failed", status_code=None)
    assert str(error) == "Connection failed"
    assert error.status_code is None


# =================== DigitrafficClient tests ===================


def make_handler(responses: list[httpx.Response | Exception]) -> Any:
    """Create a MockTransport handler that returns sequential responses."""
    call_count = [0]

    def handler(_request: httpx.Request) -> httpx.Response:
        idx = call_count[0]
        call_count[0] += 1
        if idx < len(responses):
            response = responses[idx]
            if isinstance(response, Exception):
                raise response
            return response
        return httpx.Response(500, json={"error": "no more responses"})

    return handler


@pytest.mark.asyncio
async def test_digitraffic_client_context_manager() -> None:
    """Test DigitrafficClient async context manager."""
    async with DigitrafficClient() as client:
        assert client._client is not None
        assert isinstance(client._client, httpx.AsyncClient)


@pytest.mark.asyncio
async def test_digitraffic_client_lazy_create() -> None:
    """Test client property lazily creates AsyncClient."""
    client = DigitrafficClient()
    assert client._client is None
    httpx_client = client.client
    assert httpx_client is not None
    assert httpx_client.base_url == BASE_URL
    # No close() method, just use context manager or let gc handle it


@pytest.mark.asyncio
async def test_digitraffic_client_close_idempotent() -> None:
    """Test context manager close is idempotent."""
    async with DigitrafficClient() as client:
        _ = client.client
        assert client._client is not None
    # After context exit, client should be closed
    async with DigitrafficClient() as client:
        pass
    # Second context manager also works


@pytest.mark.asyncio
async def test_digitraffic_client_get_json_success() -> None:
    """Test _get_json returns parsed JSON on success."""
    handler = make_handler([httpx.Response(200, json={"data": "test"})])
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        result = await client._get_json("/test")
        assert result == {"data": "test"}


@pytest.mark.asyncio
async def test_digitraffic_client_get_json_404_no_retry() -> None:
    """Test _get_json doesn't retry on 4xx errors."""
    handler = make_handler([httpx.Response(404, json={"error": "not found"})])
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient(max_retries=2) as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        with pytest.raises(DigitrafficError) as exc_info:
            await client._get_json("/test")
        assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_digitraffic_client_get_json_500_retry_then_success() -> None:
    """Test _get_json retries on 5xx then succeeds."""
    responses = [
        httpx.Response(500, json={"error": "server"}),
        httpx.Response(200, json={"data": "ok"}),
    ]
    handler = make_handler(responses)
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient(max_retries=2, backoff_factor=0.001) as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        result = await client._get_json("/test")
        assert result == {"data": "ok"}


@pytest.mark.asyncio
async def test_digitraffic_client_get_json_exhaust_retries() -> None:
    """Test _get_json exhausts retries on persistent 5xx."""
    responses = [httpx.Response(500, json={"error": "server"})] * 4
    handler = make_handler(responses)
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient(max_retries=3, backoff_factor=0.001) as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        with pytest.raises(DigitrafficError) as exc_info:
            await client._get_json("/test")
        assert exc_info.value.status_code == 500


@pytest.mark.asyncio
async def test_digitraffic_client_get_json_request_error_retry() -> None:
    """Test _get_json retries on connection error then succeeds."""

    def handler(_request: httpx.Request) -> httpx.Response:
        handler.call_count += 1
        if handler.call_count == 1:
            error_msg = "Connection refused"
            raise httpx.RequestError(error_msg)
        return httpx.Response(200, json={"data": "ok"})

    handler.call_count = 0
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient(max_retries=2, backoff_factor=0.001) as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        result = await client._get_json("/test")
        assert result == {"data": "ok"}


@pytest.mark.asyncio
async def test_digitraffic_client_get_json_exhaust_request_error() -> None:
    """Test _get_json exhausts retries on persistent connection error."""

    def handler(_request: httpx.Request) -> httpx.Response:
        error_msg = "Connection refused"
        raise httpx.RequestError(error_msg)

    transport = httpx.MockTransport(handler)
    async with DigitrafficClient(max_retries=2, backoff_factor=0.001) as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        with pytest.raises(DigitrafficError) as exc_info:
            await client._get_json("/test")
        assert exc_info.value.status_code is None


@pytest.mark.asyncio
async def test_digitraffic_fetch_locations() -> None:
    """Test fetch_locations returns features."""
    features = [
        {
            "mmsi": 2190064,
            "geometry": {"type": "Point", "coordinates": [11.5, 56.7]},
            "properties": {"timestamp": 1_700_000_000},
        }
    ]
    handler = make_handler([httpx.Response(200, json={"features": features})])
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        result = await client.fetch_locations()
        assert len(result) == 1
        assert result[0]["mmsi"] == 2190064


@pytest.mark.asyncio
async def test_digitraffic_fetch_locations_with_params() -> None:
    """Test fetch_locations with mmsi and since params."""
    handler = make_handler([httpx.Response(200, json={"features": []})])
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        await client.fetch_locations(mmsi=2190064, since=1_700_000_000)


@pytest.mark.asyncio
async def test_digitraffic_fetch_locations_invalid_response() -> None:
    """Test fetch_locations handles non-list features."""
    handler = make_handler([httpx.Response(200, json={"features": "not a list"})])
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        result = await client.fetch_locations()
        assert result == []


@pytest.mark.asyncio
async def test_digitraffic_fetch_metadata() -> None:
    """Test fetch_metadata indexes vessels by MMSI."""
    vessels = [
        {
            "mmsi": 2190064,
            "imo": 1234567,
            "shipType": 70,
            "name": "Vessel 1",
            "callSign": "OY123",
            "destination": "Port A",
        },
        {
            "mmsi": 2190065,
            "imo": 7654321,
            "shipType": 30,
            "name": "Vessel 2",
            "callSign": "OY456",
            "destination": "Port B",
        },
    ]
    handler = make_handler([httpx.Response(200, json={"vessels": vessels})])
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        metadata = await client.fetch_metadata()
        assert 2190064 in metadata
        assert metadata[2190064].imo == 1234567
        assert metadata[2190064].ship_type == 70
        assert metadata[2190064].name == "Vessel 1"
        assert metadata[2190064].call_sign == "OY123"
        assert metadata[2190064].destination == "Port A"
        assert 2190065 in metadata
        assert metadata[2190065].ship_type == 30


@pytest.mark.asyncio
async def test_digitraffic_fetch_metadata_invalid_response() -> None:
    """Test fetch_metadata handles non-list vessels."""
    handler = make_handler([httpx.Response(200, json={"vessels": "not a list"})])
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        result = await client.fetch_metadata()
        assert result == {}


@pytest.mark.asyncio
async def test_digitraffic_fetch_metadata_skips_missing_mmsi() -> None:
    """Test fetch_metadata skips vessels without mmsi."""
    vessels = [
        {"mmsi": None, "imo": 1234567, "shipType": 70, "name": "Vessel 1"},
        {"mmsi": 2190065, "imo": 7654321, "shipType": 30, "name": "Vessel 2"},
    ]
    handler = make_handler([httpx.Response(200, json={"vessels": vessels})])
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        metadata = await client.fetch_metadata()
        assert 2190065 in metadata
        assert None not in metadata


@pytest.mark.asyncio
async def test_digitraffic_fetch_pings_no_metadata() -> None:
    """Test fetch_pings without metadata enrichment."""
    features = [
        {
            "mmsi": 2190064,
            "geometry": {"type": "Point", "coordinates": [11.5, 56.7]},
            "properties": {"timestamp": 1_700_000_000},
        }
    ]
    handler = make_handler([httpx.Response(200, json={"features": features})])
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        with patch("ingest.digitraffic.AISPingSchema.validate"):
            pings = await client.fetch_pings(include_metadata=False)
        assert len(pings) == 1
        assert pings[0]["mmsi"] == 2190064
        assert pings[0]["imo"] is None
        assert pings[0]["ship_type"] is None


@pytest.mark.asyncio
async def test_digitraffic_fetch_pings_with_metadata() -> None:
    """Test fetch_pings with metadata enrichment."""
    features = [
        {
            "mmsi": 2190064,
            "geometry": {"type": "Point", "coordinates": [11.5, 56.7]},
            "properties": {"timestamp": 1_700_000_000},
        }
    ]
    vessels = [
        {
            "mmsi": 2190064,
            "imo": 1234567,
            "shipType": 70,
            "name": "Test",
            "callSign": "OY123",
            "destination": "Helsinki",
        }
    ]
    handler = make_handler([
        httpx.Response(200, json={"features": features}),
        httpx.Response(200, json={"vessels": vessels}),
    ])
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        with patch("ingest.digitraffic.AISPingSchema.validate"):
            pings = await client.fetch_pings(include_metadata=True)
        assert len(pings) == 1
        assert pings[0]["imo"] == 1234567
        assert pings[0]["ship_type"] == "Cargo"


@pytest.mark.asyncio
async def test_digitraffic_run_poller_no_snapshot() -> None:
    """Test run_poller without snapshot directory."""
    features = [
        {
            "mmsi": 2190064,
            "geometry": {"type": "Point", "coordinates": [11.5, 56.7]},
            "properties": {"timestamp": 1_700_000_000},
        }
    ]
    # 3 polls * 2 requests each (locations + vessels) = 6 responses
    responses = [
        httpx.Response(200, json={"features": features}),
        httpx.Response(200, json={"vessels": []}),
    ] * 3
    handler = make_handler(responses)
    transport = httpx.MockTransport(handler)
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        with patch("ingest.digitraffic.AISPingSchema.validate"):
            total = await client.run_poller(max_polls=3, poll_interval=0.01)
        assert total == 3


@pytest.mark.asyncio
async def test_digitraffic_run_poller_with_snapshot(tmp_path: Path) -> None:
    """Test run_poller writes snapshots."""
    features = [
        {
            "mmsi": 2190064,
            "geometry": {"type": "Point", "coordinates": [11.5, 56.7]},
            "properties": {"timestamp": 1_700_000_000},
        }
    ]
    # 2 polls * 2 requests each (locations + vessels) = 4 responses
    responses = [
        httpx.Response(200, json={"features": features}),
        httpx.Response(200, json={"vessels": []}),
    ] * 2
    handler = make_handler(responses)
    transport = httpx.MockTransport(handler)
    snap_dir = tmp_path / "snapshots"
    async with DigitrafficClient() as client:
        client._client = httpx.AsyncClient(base_url=BASE_URL, transport=transport)
        with patch("ingest.digitraffic.AISPingSchema.validate"):
            total = await client.run_poller(snapshot_dir=snap_dir, max_polls=2, poll_interval=1.1)
        assert total == 2
        parquet_files = list(snap_dir.glob("*.parquet"))
        assert len(parquet_files) == 2


# =================== write_snapshot tests ===================


def test_write_snapshot_writes_parquet(tmp_path: Path) -> None:
    """Test write_snapshot writes pings to Parquet."""
    pings = [
        {
            "timestamp_utc": datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC),
            "mmsi": 2190064,
            "imo": 1234567,
            "lat": 56.7,
            "lon": 11.5,
            "sog": 10.0,
            "cog": 180.0,
            "heading": 185,
            "nav_status": "Under way using engine",
            "ship_type": "Cargo",
            "is_kinematic_spoof": False,
        }
    ]
    path = tmp_path / "snapshot.parquet"
    write_snapshot(pings, path)
    assert path.exists()
    # Verify the parquet file is readable by duckdb
    con = duckdb.connect()
    try:
        result = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()
        assert result[0] == 1
    finally:
        con.close()


def test_write_snapshot_empty_list(tmp_path: Path) -> None:
    """Test write_snapshot does nothing for empty list."""
    path = tmp_path / "empty.parquet"
    write_snapshot([], path)
    assert not path.exists()


def test_write_snapshot_multiple_pings(tmp_path: Path) -> None:
    """Test write_snapshot writes multiple pings."""
    pings = [
        {
            "timestamp_utc": datetime(2025, 1, 1, 12, 0, i, tzinfo=UTC),
            "mmsi": 2190064 + i,
            "imo": 1234567 + i,
            "lat": 56.7,
            "lon": 11.5,
            "sog": 10.0,
            "cog": 180.0,
            "heading": 185,
            "nav_status": "Under way using engine",
            "ship_type": "Cargo",
            "is_kinematic_spoof": False,
        }
        for i in range(3)
    ]
    path = tmp_path / "multi.parquet"
    write_snapshot(pings, path)
    con = duckdb.connect()
    try:
        result = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()
        assert result[0] == 3
    finally:
        con.close()
