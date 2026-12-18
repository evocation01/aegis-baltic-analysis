"""Ownership/LEI router with synthetic corporate structure data."""

from fastapi import APIRouter, HTTPException

router = APIRouter()

SYN_OWNERSHIP = [
    {
        "imo": "9001234",
        "ship_name": "Example Vessel",
        "owner_lei": "549300ABCDEF123456",
        "ultimate_parent": "549300XYZDEF123456",
        "ownership_chain": [
            {"lei": "549300ABCDEF123456", "name": "Parent Corp", "relation": "ultimate_parent"},
            {"lei": "549300XYZDEF123456", "name": "Subsidiary Ltd", "relation": "direct_parent"},
        ],
    },
    {
        "imo": "9009876",
        "ship_name": "Another Vessel",
        "owner_lei": "549300DEF0123456",
        "ultimate_parent": None,
        "ownership_chain": [
            {"lei": "549300DEF0123456", "name": "Solo Ops", "relation": "standalone"},
        ],
    },
]


@router.get("/ownership/{imo}")
async def get_ownership(imo: str) -> dict[str, object]:
    """Return synthetic ownership/LEI record for the given IMO."""
    for record in SYN_OWNERSHIP:
        if record["imo"] == imo:
            return record
    raise HTTPException(status_code=404, detail=f"Ownership record for IMO {imo} not found")
