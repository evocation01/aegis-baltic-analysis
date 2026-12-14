"""Health router."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    """Return the health status of the API.

    Returns
    -------
    dict[str, str]
        A status indicator.

    """
    return {"status": "ok"}
