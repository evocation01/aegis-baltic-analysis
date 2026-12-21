# packages/ingest

Data ingestion package for the Aegis Baltic Analysis monorepo.

## Overview

This package handles data ingestion from various sources into the unified data layer:

- **DMA** (`dma.py`): Danish Maritime Authority historical AIS (3 dialects)
- **Digitraffic** (`digitraffic.py`): Fintraffic streaming AIS
- **EMODnet** (`emodnet.py`): Submarine cables/pipelines with buffer polygons
- **CDSE SAR** (`cdse_sar.py`): Copernicus Sentinel-1 SAR with quota ledger
- **OpenSanctions** (`sanctions.py`): Maritime sanctions (IMO primary, MMSI fallback)
- **GLEIF** (`gleif.py`): Corporate ownership graph (2-hop unmasking)
- **Client** (`client.py`): Async httpx client base
- **Partitioned** (`partitioned.py`): Partitioned Parquet reader/writer
- **Streaming** (`streaming.py`): Streaming ingestion utilities

## Structure

```
packages/ingest/
├── pyproject.toml
├── README.md
├── src/
│   └── ingest/
│       ├── cdse_sar.py
│       ├── client.py
│       ├── digitraffic.py
│       ├── dma.py
│       ├── emodnet.py
│       ├── gleif.py
│       ├── partitioned.py
│       ├── sanctions.py
│       └── streaming.py
└── tests/
    ├── test_client.py
    ├── test_digitraffic.py
    ├── test_dma.py
    ├── test_gleif_client.py
    ├── test_partitioned.py
    ├── test_sanctions_gleif.py
    └── test_streaming.py
```

## Development

```bash
uv sync --project packages/ingest
uv run pytest packages/ingest/tests -v
uv run ruff check packages/ingest
uv run basedpyright packages/ingest
```

## Engineering Standards

| Tool | Configuration |
|------|--------------|
| Package management | `uv` exclusively |
| Type checking | `basedpyright` strict |
| Linting | `ruff` with `select = ["ALL"]` |
| Formatting | `ruff format` |
| Testing | `pytest` with warnings treated as errors |

See [AGENTS.md](../../AGENTS.md) for full engineering standards.
