"""Alert router with synthetic data for development and schema validation."""

from fastapi import APIRouter

router = APIRouter()

SYN_ALERTS = [
    {
        "id": "alert-001",
        "type": "cable_proximity",
        "bbox": [-180.0, -90.0, 180.0, 90.0],
        "start_date": "2025-01-01T00:00:00Z",
        "end_date": "2025-12-31T23:59:59Z",
    },
    {
        "id": "alert-002",
        "type": "nfa_anomaly",
        "cell_id": "h3-jx942",
        "start_date": "2025-03-15T00:00:00Z",
        "end_date": "2025-03-16T00:00:00Z",
    },
    {
        "id": "alert-003",
        "type": "scheduled_sweep",
        "start_date": "2025-06-01T06:00:00Z",
        "end_date": "2025-06-01T18:00:00Z",
    },
]


@router.get("/alerts")
async def list_alerts() -> list[dict[str, object]]:
    """Return synthetic alert records for development and schema validation."""
    return SYN_ALERTS
