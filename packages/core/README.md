# packages/core

Core utilities shared across the Aegis Baltic Analysis monorepo.

## Overview

The `core` package provides shared infrastructure used by the `ingest`, `ml`, and `api` packages:

- **Configuration** (`config.py`): Pydantic settings management via `pydantic-settings`
- **Device selection** (`device.py`): Auto-detect MPS (Apple Silicon), CUDA (Linux), or CPU with MPS SDPA-dropout fallback to CPU
- **DuckDB bounded-memory helper** (`duckdb.py`): `DuckDBConnection` context manager with hard memory limit (default 6 GB)
- **Finite-loss assertions** (`loss.py`): `assert_finite_loss` guards against NaN/Inf training losses
- **NaN guarding utilities** (`nan_guard.py`): Tensor NaN checking helpers
- **Pydantic v2 + Pandera schemas** (`schemas.py`): DataFrameModel validation and request/response schemas

## Structure

```
packages/core/
├── pyproject.toml
├── README.md
├── src/
│   └── core/
│       ├── config.py
│       ├── device.py
│       ├── duckdb.py
│       ├── loss.py
│       ├── nan_guard.py
│       └── schemas.py
└── tests/
    ├── test_device.py
    ├── test_duckdb.py
    ├── test_loss.py
    └── test_nan_guard.py
```

## Development

```bash
uv sync --project packages/core
uv run pytest packages/core/tests -v
uv run ruff check packages/core
uv run basedpyright packages/core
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
