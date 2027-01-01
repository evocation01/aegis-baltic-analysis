"""Ownership router serving the generated OpenSanctions ownership bundle."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException

from api.data import query_json

router = APIRouter()

_IDENTIFIER = re.compile(r"^[A-Za-z0-9]{1,20}$")


@router.get("/ownership")
async def list_ownership() -> list[dict[str, Any]]:
    """Return all ownership records."""
    return query_json(
        "ownership.json",
        "SELECT imo, name, owner_lei, mmsi, flag, risk FROM {source}",
    )


@router.get("/ownership/{identifier}")
async def get_ownership(identifier: str) -> list[dict[str, Any]]:
    """Return ownership records matching an IMO or MMSI."""
    if not _IDENTIFIER.match(identifier):
        raise HTTPException(status_code=400, detail="Identifier must be alphanumeric")
    rows = query_json(
        "ownership.json",
        f"""SELECT imo, name, owner_lei, mmsi, flag, risk FROM {{source}}
        WHERE imo = '{identifier}' OR mmsi = '{identifier}'""",
    )
    if not rows:
        raise HTTPException(status_code=404, detail=f"Ownership record {identifier} not found")
    return rows
