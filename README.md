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

## Non-Commercial Research Data Notice

This monorepo template is for non-commercial research and development use
only. Any use of source code, datasets, or other data assets contained in or
referenced by this repository is subject to the following constraints:

- OpenSanctions data rules: this repository does not include OpenSanctions
  data or derived content; any OpenSanctions-derived datasets or models must
  comply with OpenSanctions licensing, attribution, and redistribution
  requirements.
- Danish PSI Act constraints: data originating from Danish public sector
  sources must respect the Danish Public Sector Information rules, including
  any applicable access restrictions, provenance, and reuse limitations.

This notice is unambiguous and replaces any implied commercial use
permission. For commercial deployment, the rights and obligations under
this notice must be explicitly agreed in writing by the rights holder.
