"""API router modules for the Aegis Baltic Analysis FastAPI application."""

from __future__ import annotations

from .alerts import router as alerts_router
from .cables import router as cables_router
from .ownership import router as ownership_router
from .sar import router as sar_router
from .tracks import router as tracks_router
from .vessels import router as vessels_router

__all__ = [
    "alerts_router",
    "cables_router",
    "ownership_router",
    "sar_router",
    "tracks_router",
    "vessels_router",
]
