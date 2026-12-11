# apps/api

FastAPI application with offline OpenAPI spec generation.

## Overview

- FastAPI 0.115+ with Pydantic v2 for API schemas
- Uvicorn 0.34+ for ASGI server
- Offline `openapi.json` export via `python -m api.openapi` without booting a server

## Structure

```
apps/api/
├── pyproject.toml
├── README.md
├── openapi.json          # Generated offline spec (committed)
├── src/
│   └── api/
│       ├── __init__.py
│       ├── main.py       # FastAPI app
│       └── openapi.py    # Offline export script
└── tests/
```

## Commands

```bash
# Run dev server
uv run --project apps/api uvicorn api.main:app --reload

# Export OpenAPI spec offline
poe export-openapi
# or directly:
uv run --project apps/api python -m api.openapi

# Run tests
uv run pytest apps/api/tests -v
```

## OpenAPI Client Generation

The generated `openapi.json` is consumed by the web frontend:

```bash
cd apps/web
pnpm generate:client
```
