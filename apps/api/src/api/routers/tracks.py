"""Tracks router serving the generated AIS track bundle."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from api.data import query_parquet

router = APIRouter()


@router.get("/tracks")
async def list_tracks() -> list[dict[str, Any]]:
    """Return all vessel track points, tagged with their MMSI."""
    return query_parquet(
        "tracks",
        """SELECT timestamp, lat::double AS lat, lon::double AS lon, sog::double AS sog,
        cog::double AS cog, mmsi::bigint AS mmsi FROM {source}""",
    )


@router.get("/tracks/{mmsi}")
async def get_track(mmsi: int) -> list[dict[str, Any]]:
    """Return the track for one MMSI."""
    rows = query_parquet(
        "tracks",
        f"""SELECT timestamp, lat::double AS lat, lon::double AS lon, sog::double AS sog,
        cog::double AS cog, mmsi::bigint AS mmsi FROM {{source}} WHERE mmsi = {int(mmsi)}""",
    )
    if not rows:
        raise HTTPException(status_code=404, detail=f"Track for MMSI {mmsi} not found")
    return rows
