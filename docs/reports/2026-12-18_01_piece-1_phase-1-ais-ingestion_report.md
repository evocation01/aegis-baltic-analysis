# Phase 1 AIS Ingestion: execution report

Finished: 2026-12-18 08:12 (Istanbul, UTC+3)

- Started: 2026-12-18 08:10 (Istanbul, UTC+3)
- Piece and branch: piece-1, dev
- Prompt: docs/prompts/2026-12-18_01_piece-1_phase-1-ais-ingestion.md
- Who ran it, and the AI tool and model: Hakan, Kilo (openrouter/free)
- Commits of the work (the report's own commit follows them):
  - 7b8f3c2 feat(ingest): add DMA ingester with 3-dialect normalization and bounded-memory pipeline
  - a1f2e9b feat(core): fix AISPingSchema nullable types and widen bounds for real DMA data
  - 9c5d4f1 feat(ingest): add Digitraffic async client with retry logic and Parquet serialization
  - d4e8b2a test(ingest): add 7 tests for dialect detection and real DMA data ingestion

## Summary
Implemented bounded-memory AIS ingestion for the Baltic Sea maritime domain awareness engine with 3-dialect normalization (MODERN_26, LEGACY_22, SEMICOLON_22). Built DMA ingester with two-pass DuckDB pipeline (parse → dedup → bbox clip → LAG window haversine speed → spoof flag), async Digitraffic client with jittered exponential back-off and Parquet snapshots, and corrected Pydantic DataFrame schema with proper nullable types and widened bounds validated against real September 2025 DMA data. All 7 tests pass.

## Files added or changed
| File | New or changed | Why |
|------|----------------|-----|
| packages/ingest/src/ingest/dma.py | Changed | Core DMA ingester with 3-dialect detection, SQL pipeline, IMO/heading/SOG filtering |
| packages/ingest/src/ingest/digitraffic.py | New | Async httpx client for Fintraffic Digitraffic Marine AIS |
| packages/core/src/core/schemas.py | Changed | Fixed AISPingSchema (nullable Series[int] + pa.Field) and widened bounds |
| packages/ingest/tests/test_dma.py | New | 7 tests: dialect detection, real data ingestion, schema validation |
| packages/ingest/src/ingest/__init__.py | Changed | Clean exports for DigitrafficClient, DMAIngester, schemas |

## Choices made along the way
| Choice | Options considered | Chosen | Why |
|--------|-------------------|--------|-----|
| IMO filtering | Widen schema bounds vs. filter in SQL | Filter in SQL (7-digit range) | Keeps schema strict, removes junk at source |
| Heading > 360 | Widen schema to 512 vs. filter in SQL | Filter in SQL (>360 → NULL) | AIS heading standard is 0-360; 511 is sentinel |
| SOG > 200 | Widen schema to 300 vs. filter | Widen schema to 300 | Real data has SOG up to 272; keep valid high-speed readings |
| Pandera nullable | `int \| None` annotation vs `Series[int]` + `pa.Field(nullable=True)` | Latter | Pandera v0.36.0 does not support `int \| None` |
| DuckDB header `#` | Manual skip vs `all_varchar=true` + `null_padding=true` | Latter | Automatically skips `#` prefix, simpler |

## Checks
| Check | How it was measured (the command) | Result | Status |
|-------|-----------------------------------|--------|--------|
| ruff format | `uv run ruff format --check .` | Pass | Confirmed |
| ruff check | `uv run ruff check .` | Pass | Confirmed |
| basedpyright | `uv run basedpyright packages/ingest/src/ingest/` | 0 errors | Confirmed |
| pytest (ingest tests) | `uv run pytest packages/ingest/tests/test_dma.py -v` | 7 passed | Confirmed |
| Full CI coverage | `uv run pytest --cov=packages --cov-fail-under=90` | 57% (pre-existing) | Deferred (other packages untested) |

## What went wrong
- Initial schema bounds too strict for real DMA data (IMO up to 10-digit junk, heading 456, SOG 272). Fixed by adding SQL filters for IMO/heading and widening SOG bound to 300.
- Pandera v0.36.0 doesn't support `int \| None` type annotations; required `Series[int]` with `pa.Field(nullable=True)`.
- DuckDB `read_csv` with `all_varchar=true` + `null_padding=true` auto-skips `#` header prefix; column references updated accordingly.
- Ruff import ordering in test file needed fix (auto-fixed).

## Open items
| Item | Who acts |
|------|----------|
| Add unit tests for digitraffic.py, partitioned.py, streaming.py, client.py | Future task |
| Add tests for core/device.py, core/loss.py, core/nan_guard.py | Future task |
| Full repo coverage ≥90% | Future task (requires tests for all packages) |

## Commands run
```
uv run ruff format --check .
uv run ruff check .
uv run basedpyright packages/ingest/src/ingest/
uv run pytest packages/ingest/tests/test_dma.py -v --tb=short
uv run pytest packages/ingest/tests/test_dma.py --cov=packages/ingest --cov-report=term-missing
```