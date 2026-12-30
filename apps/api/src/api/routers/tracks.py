"""Tracks router with synthetic trajectory data."""

from fastapi import APIRouter, HTTPException

router = APIRouter()

SYN_TRACKS: dict[int, list[dict[str, object]]] = {
    111111111: [
        {"timestamp": "2025-09-01T00:00:00Z", "lat": 55.7, "lon": 25.3, "sog": 12.5, "cog": 45.0},
        {"timestamp": "2025-09-01T00:10:00Z", "lat": 55.72, "lon": 25.32, "sog": 12.4, "cog": 46.0},
        {"timestamp": "2025-09-01T00:20:00Z", "lat": 55.74, "lon": 25.34, "sog": 12.6, "cog": 44.0},
    ],
    222222222: [
        {"timestamp": "2025-09-01T00:00:00Z", "lat": 59.1, "lon": 24.9, "sog": 8.2, "cog": 180.0},
        {"timestamp": "2025-09-01T00:10:00Z", "lat": 59.08, "lon": 24.9, "sog": 8.0, "cog": 179.0},
    ],
}


@router.get("/tracks")
async def list_tracks() -> list[dict[str, object]]:
    """Return all synthetic vessel track points, tagged with their MMSI."""
    return [
        {**point, "mmsi": mmsi}
        for mmsi, points in SYN_TRACKS.items()
        for point in points
    ]


@router.get("/tracks/{mmsi}")
async def get_track(mmsi: int) -> list[dict[str, object]]:
    """Return a synthetic vessel track for the given MMSI."""
    if mmsi not in SYN_TRACKS:
        raise HTTPException(status_code=404, detail=f"Track for MMSI {mmsi} not found")
    return SYN_TRACKS[mmsi]
