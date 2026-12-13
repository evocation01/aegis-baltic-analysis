# Root README

# aegis-baltic-analysis

A monorepo template for a data science and intelligence application targeting
Apple Silicon (M4, 16 GB RAM, macOS) locally and Linux CUDA in cloud
environments.

## Structure

```
.
├── packages/
│   ├── core/       # Device selection (MPS/CUDA/CPU), finite-loss assertions, DuckDB bounded-memory helper
│   ├── ingest/    # Data ingestion
│   └── ml/        # Machine learning models
├── apps/
│   ├── api/       # FastAPI app with offline OpenAPI.json export
│   └── web/       # Next.js App Router (Tailwind v4, @hey-api/openapi-ts, DuckDB-WASM worker)
├── .github/workflows/ci.yml
├── pyproject.toml       # uv workspace root
├── uv.lock
```

## Requirements

- Python 3.12+ (`uv` is used for all Python commands)
- Node.js + pnpm for the web frontend
- macOS with Apple Silicon (M4) for local development, or Linux with CUDA for cloud

## Getting started

```bash
# Sync dependencies for the uv workspace (all packages, including workspace members)
uv sync --all-packages

# Run tasks via poethepoet (use `uv run poe <task>` because poe may not be on PATH)
uv run poe format    # ruff format
uv run poe check     # ruff format --check, ruff check, basedpyright
uv run poe test      # pytest with 90% coverage threshold, warnings as errors
uv run poe export-openapi  # export openapi.json from the FastAPI app

# Web frontend
cd apps/web
pnpm install
pnpm generate:client   # generate OpenAPI client from apps/api/openapi.json
pnpm dev
```

## Python configuration

- Python 3.12
- PyTorch 2.15: macOS resolves the standard PyPI MPS wheel; Linux resolves
  CUDA wheels (install torch from https://download.pytorch.org/whl/cu124 on Linux)
- basedpyright: `typeCheckingMode = "all"`, `pythonPlatform = "All"`
- ruff: `select = ["ALL"]` with minimal documented ignores
- pytest: 90% coverage threshold, warnings treated as errors

See [AGENTS.md](AGENTS.md) for the full engineering standards and
[docs/README.md](docs/README.md) for the repository documentation layout.
