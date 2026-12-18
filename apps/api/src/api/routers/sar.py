"""SAR events router with synthetic dark vessel and detection data."""

from fastapi import APIRouter, HTTPException

router = APIRouter()

SYN_SAR_EVENTS = [
    {
        "event_id": "sar-001",
        "event_type": "dark_vessel",
        "mmsi": 123456789,
        "detected_at": "2025-09-01T12:00:00Z",
        "risk_score": 87.5,
        "nfa_likelihood": 0.92,
        "sar_detections": 3,
        "status": "active",
    },
    {
        "event_id": "sar-002",
        "event_type": "sts_encounter",
        "mmsis": [111111111, 222222222],
        "encountered_at": "2025-09-02T08:30:00Z",
        "risk_score": 63.2,
        "nfa_likelihood": 0.45,
        "sar_detections": 1,
        "status": "resolved",
    },
]


@router.get("/sar/{event_id}")
async def get_sar_event(event_id: str) -> dict[str, object]:
    """Return a synthetic SAR event record by event ID."""
    for event in SYN_SAR_EVENTS:
        if event["event_id"] == event_id:
            return event
    raise HTTPException(status_code=404, detail=f"SAR event {event_id} not found")
