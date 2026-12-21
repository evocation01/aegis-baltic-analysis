# packages/ml

Machine learning package for the Aegis Baltic Analysis monorepo.

## Overview

This package contains model definitions, training loops, and inference utilities. It implements a four-layer intelligence stack:

| Module | Phase | Description |
|--------|-------|-------------|
| `tracks.py` | 3 | Polars lazy track builder, FourHotTokenizer, resampling |
| `traisformer.py` | 3 | Causal 4-layer Transformer decoder (4 layers, 8 heads, d_model=256) |
| `nfa.py` | 3 | GeoTrackNet geospatial *a contrario* Number of False Alarms detector |
| `behaviors.py` | 4 | Anchor-drag, STS rendezvous, AIS blackout detection |
| `risk_fusion.py` | 4 | Composite 0-100 risk scorer with provenance tracking |
| `sar_cfar.py` | 4 | Adaptive CFAR SAR verification + Hungarian association |
| `exporter.py` | 5 | Static showcase exporter (< 50 MB bundle) |
| `benchmark.py` | 6 | 3-tier evaluation harness (kinematic / Isolation Forest / TrAISformer+NFA) |
| `adversarial.py` | 6 | Bounded AIS telemetry perturbation stress test |
| `evaluation.py` | 6 | Evaluation harness with leak detection |
| `features.py` | — | Polars 2.1 lazy feature loaders (scan_parquet/scan_csv) |
| `models.py` | — | PyTorch BaseModel, ModelCheckpoint, ModelExporter |

## Structure

```
packages/ml/
├── pyproject.toml
├── README.md
├── src/
│   └── ml/
│       ├── adversarial.py
│       ├── behaviors.py
│       ├── benchmark.py
│       ├── evaluation.py
│       ├── exporter.py
│       ├── features.py
│       ├── models.py
│       ├── nfa.py
│       ├── risk_fusion.py
│       ├── sar_cfar.py
│       ├── tracks.py
│       └── traisformer.py
└── tests/
    ├── test_adversarial.py
    ├── test_benchmark.py
    ├── test_evaluation.py
    ├── test_exporter.py
    ├── test_features.py
    ├── test_models.py
    ├── test_sar_risk.py
    ├── test_tracks.py
    └── test_traisformer_nfa.py
```

## Development

```bash
uv sync --project packages/ml
uv add --package ml scikit-learn lightgbm onnx onnxruntime
uv run pytest packages/ml/tests -v
uv run ruff check packages/ml
uv run basedpyright packages/ml

# Phase 6 benchmarks
uv run poe benchmark
uv run poe benchmark-adversarial
```

## Current Test Coverage

| Module | Coverage |
|--------|----------|
| `__init__.py` | 100% |
| `adversarial.py` | 100% |
| `behaviors.py` | 92% |
| `benchmark.py` | 92% |
| `evaluation.py` | 100% |
| `exporter.py` | 98% |
| `features.py` | 100% |
| `models.py` | 97% |
| `nfa.py` | 94% |
| `risk_fusion.py` | 99% |
| `sar_cfar.py` | 96% |
| `tracks.py` | 100% |
| `traisformer.py` | 99% |

All **376 tests pass** with overall coverage **94.97%** (90% gate required).

## Engineering Standards

| Tool | Configuration |
|------|--------------|
| Package management | `uv` exclusively |
| Type checking | `basedpyright` strict |
| Linting | `ruff` with `select = ["ALL"]` |
| Formatting | `ruff format` |
| Testing | `pytest` with warnings treated as errors |

See [AGENTS.md](../../AGENTS.md) for full engineering standards.
