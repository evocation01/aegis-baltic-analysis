"""Cables router serving the generated EMODnet cable bundle."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from api.data import query_parquet

router = APIRouter()


@router.get("/cables")
async def list_cables() -> list[dict[str, Any]]:
    """Return worldwide subsea cable records with centroid and geometry path."""
    return query_parquet(
        "cables",
        "SELECT id, name, kind, lon::double AS lon, lat::double AS lat, path FROM {source}",
    )
