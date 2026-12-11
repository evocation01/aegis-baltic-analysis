# packages/ingest

Data ingestion package for the Aegis Baltic Analysis monorepo.

## Overview

This package handles data ingestion from various sources into the unified data layer.
It depends on `core` for device selection and DuckDB connections.

## Structure

```
packages/ingest/
├── pyproject.toml
├── README.md
├── src/
│   └── ingest/
│       └── __init__.py
└── tests/
```

## Development

```bash
uv sync --project packages/ingest
uv run pytest packages/ingest/tests -v
```
