"""FastAPI application for Aegis Baltic Analysis.

Provides health and root endpoints for the data science and intelligence
application backend.
"""

import json
from pathlib import Path

from fastapi import FastAPI

app = FastAPI(
    title="Aegis Baltic Analysis API",
    description="Data science and intelligence application backend",
    version="0.1.0",
)


@app.get("/")
async def root() -> dict[str, str]:
    """Return a welcome message.

    Returns
    -------
    dict[str, str]
        A message indicating the API is running.

    """
    return {"message": "Aegis Baltic Analysis API is running"}


@app.get("/health")
async def health() -> dict[str, str]:
    """Return the health status of the API.

    Returns
    -------
    dict[str, str]
        A status indicator.

    """
    return {"status": "ok"}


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
