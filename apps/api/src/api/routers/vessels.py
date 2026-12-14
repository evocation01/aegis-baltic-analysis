"""Vessel router with synthetic (made-up) vessel data."""

from fastapi import APIRouter

router = APIRouter()

SYN_VESSELS = [
    {
        "vessel_id": "SYN-001",
        "latitude": 55.7,
        "longitude": 25.3,
        "speed_knots": 12.5,
        "heading_deg": 45.0,
    },
    {
        "vessel_id": "SYN-002",
        "latitude": 59.1,
        "longitude": 24.9,
        "speed_knots": 8.2,
        "heading_deg": 180.0,
    },
]


@router.get("/vessels")
async def list_vessels() -> list[dict[str, object]]:
    """Return the synthetic vessel records.

    The records are made-up data used only for local development and
    schema validation; no real vessel data is included.

    Returns
    -------
    list[dict[str, object]]
        A list of synthetic vessel records.

    """
    return SYN_VESSELS
