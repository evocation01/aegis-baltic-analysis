# Aegis-Baltic Analysis

All-Source Maritime Domain Awareness, Dark-Vessel, and Subsea Critical-Infrastructure Protection Engine for the Baltic Sea and Danish Straits.

A monorepo implementing a four-layer intelligence stack:

1. **TrAISformer** - Sparse four-hot causal trajectory autoregression (PyTorch MPS/CUDA)
2. **GeoTrackNet NFA** - Geospatial *a contrario* Number of False Alarms anomaly scoring
3. **Adaptive CFAR SAR Verification** - Quota-guarded Copernicus Sentinel-1 radar cross-correlation for non-emitting dark vessels
4. **Corporate Knowledge Graph** - Multi-hop ownership unmasking leveraging OpenSanctions and GLEIF LEI registers

## Repository Structure

```
.
├── packages/
│   ├── core/                 # Device selection (MPS/CUDA/CPU), finite-loss assertions, DuckDB bounded-memory helper, Pandera schemas
│   │   ├── src/core/
│   │   │   ├── config.py     # Configuration management
│   │   │   ├── device.py     # Auto-detect MPS/CUDA/CPU device
│   │   │   ├── duckdb.py     # Bounded-memory DuckDB helper
│   │   │   ├── loss.py       # Finite-loss guards
│   │   │   ├── nan_guard.py  # NaN guarding utilities
│   │   │   └── schemas.py    # Pydantic v2 + Pandera DataFrameModel schemas
│   │   └── tests/
│   │       ├── test_device.py
│   │       ├── test_duckdb.py
│   │       ├── test_loss.py
│   │       └── test_nan_guard.py
│   ├── ingest/               # Multi-source data ingestion (DMA, Digitraffic, EMODnet, CDSE, OpenSanctions, GLEIF)
│   │   ├── src/ingest/
│   │   │   ├── cdse_sar.py   # Copernicus Sentinel-1 SAR fetcher with quota ledger
│   │   │   ├── client.py     # Async httpx client base
│   │   │   ├── digitraffic.py# Fintraffic Digitraffic Marine AIS streaming
│   │   │   ├── dma.py        # Danish Maritime Authority historical AIS (3 dialects)
│   │   │   ├── emodnet.py    # Submarine cables/pipelines with 2-nm buffer polygons
│   │   │   ├── gleif.py      # GLEIF LEI corporate ownership graph (2-hop, 7-field gate)
│   │   │   ├── partitioned.py# Partitioned Parquet reader/writer
│   │   │   ├── sanctions.py  # OpenSanctions Maritime loader (IMO primary, MMSI fallback)
│   │   │   └── streaming.py  # Streaming ingestion utilities
│   │   └── tests/
│   │       ├── test_client.py
│   │       ├── test_digitraffic.py
│   │       ├── test_dma.py
│   │       ├── test_gleif_client.py
│   │       ├── test_partitioned.py
│   │       ├── test_sanctions_gleif.py
│   │       └── test_streaming.py
│   └── ml/                   # Machine learning models (tracks, TrAISformer, NFA, behaviors, risk fusion, SAR CFAR, benchmark, adversarial)
│       ├── src/ml/
│       │   ├── adversarial.py   # Phase 6: bounded AIS telemetry perturbation stress test
│       │   ├── behaviors.py     # Phase 4: anchor-drag, STS rendezvous, AIS blackout detection
│       │   ├── benchmark.py     # Phase 6: 3-tier evaluation harness (kinematic / Isolation Forest / TrAISformer+NFA)
│       │   ├── evaluation.py    # Evaluation harness with leak detection
│       │   ├── exporter.py      # Phase 5: static showcase exporter (< 50 MB bundle)
│       │   ├── features.py      # Polars 2.1 lazy feature loaders (scan_parquet/scan_csv)
│       │   ├── models.py        # PyTorch 2.15 BaseModel, ModelCheckpoint, ModelExporter
│       │   ├── nfa.py           # Phase 3: GeoTrackNet geospatial a contrario NFA detector
│       │   ├── risk_fusion.py   # Phase 4: composite 0-100 risk scorer with provenance
│       │   ├── sar_cfar.py      # Phase 4: 2D adaptive CFAR + Hungarian association
│       │   ├── tracks.py        # Phase 3: Polars lazy track builder, FourHotTokenizer, resampling
│       │   └── traisformer.py   # Phase 3: causal Transformer decoder (4 layers, 8 heads, d_model=256)
│       └── tests/
│           ├── test_adversarial.py
│           ├── test_benchmark.py
│           ├── test_evaluation.py
│           ├── test_exporter.py
│           ├── test_features.py
│           ├── test_models.py
│           ├── test_sar_risk.py
│           ├── test_tracks.py
│           └── test_traisformer_nfa.py
├── apps/
│   ├── api/                  # FastAPI backend (offline OpenAPI export, DuckDB-backed queries)
│   │   ├── src/api/
│   │   │   └── routers/      # /vessels, /tracks/{mmsi}, /alerts, /cables, /sar/{event_id}, /ownership/{imo}
│   │   └── tests/
│   └── web/                  # Next.js App Router (Tailwind v4, @hey-api/openapi-ts, DuckDB-WASM worker)
│       ├── app/
│       ├── components/
│       │   ├── duckdb-worker/
│       │   ├── maritime-map/   # MapLibre GL JS + deck.gl (TripsLayer, PathLayer, BitmapLayer, ScatterplotLayer)
│       │   └── vessel-dossier/
│       ├── lib/
│       │   └── api-client/     # Generated OpenAPI TypeScript client
│       ├── public/
│       │   └── data/           # Static showcase bundle (< 50 MB)
│       └── tests/              # Vitest unit tests + Playwright E2E tests
├── docs/
│   ├── README.md               # Documentation layout guide
│   ├── EVALUATION.md           # Phase 6: methodology, M4 benchmarks, ablation tables, failure modes
│   ├── AGENTS - PyTorch.md     # PyTorch-specific agent rules
│   └── Aegis-Baltic — Complete Project Canvas & Execution Blueprint.md  # Full execution blueprint
├── .github/workflows/ci.yml
├── pyproject.toml              # uv workspace root
├── uv.lock
├── AGENTS.md                   # Engineering standards (Git rules, documentation rules, lint/type/test pipeline)
└── LICENSE.md
```

## Current Test Coverage (ML Package)

| Module | Statements | Missed | Coverage |
|--------|-----------|--------|----------|
| `__init__.py` | 14 | 0 | 100% |
| `adversarial.py` | 52 | 0 | 100% |
| `behaviors.py` | 201 | 16 | 92% |
| `benchmark.py` | 224 | 33 | 85% |
| `evaluation.py` | 65 | 5 | 92% |
| `exporter.py` | 98 | 2 | 98% |
| `features.py` | 67 | 0 | 100% |
| `models.py` | 62 | 2 | 97% |
| `nfa.py` | 112 | 7 | 94% |
| `risk_fusion.py` | 119 | 1 | 99% |
| `sar_cfar.py` | 179 | 7 | 96% |
| `tracks.py` | 167 | 0 | 100% |
| `traisformer.py` | 141 | 28 | 80% |

All **173 ML tests pass** (2 skipped for ONNX availability). Static type checking (`basedpyright`) passes with 0 errors. Linting (`ruff check` + `ruff format --check`) passes cleanly.

## Requirements

- Python 3.12+ (`uv` is used exclusively for Python dependency management)
- Node.js + pnpm for the web frontend
- macOS with Apple Silicon (M4, 16 GB RAM) for local development, or Linux with CUDA for cloud

## Getting Started

```bash
# Sync dependencies for the uv workspace (all packages)
uv sync --all-packages

# Install additional optional dependencies (sklearn, lightgbm, onnx, etc.)
uv add --package ml scikit-learn lightgbm onnx onnxruntime onnxscript

# Run quality checks via poethepoet
uv run poe format    # ruff format
uv run poe check     # ruff format --check, ruff check, basedpyright
uv run poe test      # pytest with 90% coverage threshold, warnings as errors

# Phase 6 benchmarks (automated 3-tier evaluation + adversarial stress test)
uv run poe benchmark

# Export OpenAPI contract from FastAPI app
uv run poe export-openapi

# Web frontend
cd apps/web
pnpm install
pnpm generate:client   # generate OpenAPI client from apps/api/openapi.json
pnpm dev
pnpm build
```

## Engineering Standards

| Tool | Configuration |
|------|--------------|
| Package management | `uv` exclusively (pyproject.toml + uv.lock) |
| Type checking | `basedpyright` strict all (`typeCheckingMode = "all"`, `pythonPlatform = "All"`) |
| Linting | `ruff` with `select = ["ALL"]` + security (`S`/Bandit) and bugbear (`B`) rules |
| Formatting | `ruff format` |
| Testing | `pytest` with 90% coverage threshold, warnings treated as errors |
| Schema validation | Pydantic v2 + Pandera `DataFrameModel` |
| Git workflow | Work on `dev` branch; PRs into `main` by Coder; max 5 files per commit |

See [AGENTS.md](AGENTS.md) for the full engineering standards and
[docs/README.md](docs/README.md) for the repository documentation layout.

## Phases

- **Phase 1** - Bounded-memory AIS ingestion & 3-dialect normalization (`packages/core`, `packages/ingest`)
- **Phase 2** - Subsea infrastructure, OpenSanctions Maritime & GLEIF corporate ownership graph (`packages/ingest`)
- **Phase 3** - TrAISformer Trajectory Model & Geospatial a contrario NFA detector (`packages/ml`)
- **Phase 4** - Event-Driven Sentinel-1 SAR Dark-Vessel Matcher & Composite Risk Fusion (`packages/ml`, `packages/ingest`)
- **Phase 5** - FastAPI Backend, Static Showcase Exporter & Next.js MapLibre/deck.gl Command UI (`apps/api`, `packages/ml`, `apps/web`)
- **Phase 6** - 3-Tier Benchmarking, Adversarial Stress Test & Academic Packaging (`packages/ml`, `docs/EVALUATION.md`)

See [docs/Aegis-Baltic — Complete Project Canvas & Execution Blueprint.md](docs/Aegis-Baltic%20%E2%80%94%20Complete%20Project%20Canvas%20&%20Execution%20Blueprint.md) for the full phase-by-phase execution blueprint with dedicated AI coding prompts for each phase.

## Non-Commercial Research Data Notice

This monorepo is for non-commercial research and development use only. Any use of source code, datasets, or other data assets contained in or referenced by this repository is subject to the following constraints:

- **OpenSanctions data rules**: this repository does not include OpenSanctions data or derived content; any OpenSanctions-derived datasets or models must comply with OpenSanctions licensing, attribution, and redistribution requirements.
- **Danish PSI Act constraints**: data originating from Danish public sector sources must respect the Danish Public Sector Information rules, including any applicable access restrictions, provenance, and reuse limitations.
- **CC BY 4.0 attributions**: user interfaces, footers, visual dashboards, and code repositories must clearly state *"Source: Fintraffic / digitraffic.fi, license CC 4.0 BY"* and *"Source: EMODnet Human Activities, Cogea Srl"*.
- **EU Copernicus Open Access Regulations**: SAR acquisitions must be programmatically limited using a persistent local quota ledger, triggering only upon elevated risk scores.

This notice is unambiguous and replaces any implied commercial use permission. For commercial deployment, the rights and obligations under this notice must be explicitly agreed in writing by the rights holder.
