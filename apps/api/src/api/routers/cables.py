"""Cables router with synthetic EMODnet infrastructure data."""
from fastapi import APIRouter

router = APIRouter()

SYN_CABLES = [
    {
        "id": "cable-001",
        "name": "Baltic Telecom Cable A",
        "kind": "telecom",
        "geometry": {"type": "LineString", "coordinates": [[10.0, 54.0], [12.0, 55.0]]},
        "buffer": {
            "type": "Polygon",
            "coordinates": [
                [[10.0, 54.0], [12.0, 55.0], [12.5, 55.2], [10.5, 54.2], [10.0, 54.0]]
            ],
        },
    },
    {
        "id": "cable-002",
        "name": "Baltic Power Interconnector",
        "kind": "power",
        "geometry": {"type": "LineString", "coordinates": [[19.0, 60.0], [21.0, 61.0]]},
        "buffer": {
            "type": "Polygon",
            "coordinates": [
                [[19.0, 60.0], [21.0, 61.0], [21.5, 61.2], [19.5, 60.2], [19.0, 60.0]]
            ],
        },
    },
]


@router.get("/cables")
async def list_cables() -> list[dict[str, object]]:
    """Return synthetic cable records for development and schema validation."""
    return SYN_CABLES
