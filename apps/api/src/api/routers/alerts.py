"""Alerts router serving the generated alerts bundle."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from api.data import query_parquet

router = APIRouter()


@router.get("/alerts")
async def list_alerts() -> list[dict[str, Any]]:
    """Return alerts from the generated bundle."""
    return query_parquet(
        "alerts",
        """SELECT id, type, vessel_name, imo, flag, vessel_type,
        start_date::varchar AS start_date, end_date::varchar AS end_date FROM {source}""",
    )
