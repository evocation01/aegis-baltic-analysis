"""FastAPI application for Aegis Baltic Analysis.

Provides root, health, and vessel endpoints for the data science and
intelligence application backend.
"""

import json
from pathlib import Path

from fastapi import FastAPI

from api.routers.alerts import router as alerts_router
from api.routers.cables import router as cables_router
from api.routers.health import router as health_router
from api.routers.ownership import router as ownership_router
from api.routers.sar import router as sar_router
from api.routers.tracks import router as tracks_router
from api.routers.vessels import router as vessels_router

app = FastAPI(
    title="Aegis Baltic Analysis API",
    description="Data science and intelligence application backend",
    version="0.1.0",
)

app.include_router(health_router)
app.include_router(vessels_router)
app.include_router(alerts_router)
app.include_router(cables_router)
app.include_router(tracks_router)
app.include_router(sar_router)
app.include_router(ownership_router)


@app.get("/")
async def root() -> dict[str, str]:
    """Return a welcome message.

    Returns
    -------
    dict[str, str]
        A message indicating the API is running.

    """
    return {"message": "Aegis Baltic Analysis API is running"}


def openapi(path: str = "openapi.json") -> None:
    """Write the OpenAPI spec to a file without starting a server.

    Usage:
        python -m api.openapi

    This reads the application's OpenAPI metadata and writes it to ``path``
    using FastAPI's built-in schema generation, avoiding the need to boot
    a server with `uvicorn`.

    Parameters
    ----------
    path:
        Output file path for the OpenAPI JSON spec.

    """
    schema = app.openapi()
    out = Path(path)
    out.write_text(json.dumps(schema, indent=2), encoding="utf-8")
