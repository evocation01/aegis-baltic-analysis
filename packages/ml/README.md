# packages/ml

Machine learning models and training utilities for the Aegis Baltic Analysis monorepo.

## Overview

This package contains model definitions, training loops, and inference utilities.
It depends on `core` for device selection, finite-loss assertions, and DuckDB connections.

## Structure

```
packages/ml/
├── pyproject.toml
├── README.md
├── src/
│   └── ml/
│       └── __init__.py
└── tests/
```

## Development

```bash
uv sync --project packages/ml
uv run pytest packages/ml/tests -v
```
