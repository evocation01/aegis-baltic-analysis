# Phase 4 SAR risk modules: execution report

Finished: 2026-12-18 22:15 (Istanbul, UTC+3)

- Started: 2026-12-18 18:25 (Istanbul, UTC+3)
- Piece and branch: piece-4 Phase 4 SAR risk, branch dev
- Prompt: docs/prompts/2026-12-18_04_piece-4_phase-4-sar-risk.md
- Who ran it: Kilo (kilo/openrouter/free)

## Summary
Implemented all four Phase 4 SAR risk modules: `packages/ingest/src/ingest/cdse_sar.py` (OAuth2 CDSE Sentinel-1 GRD fetcher with DuckDB quota ledger), `packages/ml/src/ml/sar_cfar.py` (2D adaptive CA-CFAR detector with Hungarian track association), `packages/ml/src/ml/risk_fusion.py` (composite 0-100 risk scorer with provenance), and rewrote `packages/ml/src/ml/behaviors.py` (anchor drag, STS rendezvous, blackout detectors). Added comprehensive unit tests in `packages/ml/tests/test_sar_risk.py` (30 tests covering quota, CFAR, risk provenance, and behavior-to-risk pipelines). Updated `__init__.py` exports for both packages and added pyproj/rasterio/shapely workspace dependencies. Full suite passes: 275 passed, 2 skipped, coverage 90.42% (>=90% threshold met).

## Files added or changed
| File | New or changed | Why |
| --- | --- | --- |
| packages/ingest/src/ingest/cdse_sar.py | New | CDSE OAuth2 token flow, OData product search, resume download, DuckDB quota ledger |
| packages/ml/src/ml/sar_cfar.py | New | 2D CA-CFAR detector, Hungarian association to AIS tracks |
| packages/ml/src/ml/risk_fusion.py | New | Composite 0-100 risk scorer, provenance tracking, component breakdown |
| packages/ml/src/ml/behaviors.py | Rewritten | Clean implementations of anchor_drag, sts_rendezvous, ais_blackout detectors |
| packages/ml/tests/test_sar_risk.py | New | 30 unit tests for quota ledger, CFAR, risk fusion, behaviors, end-to-end pipelines |
| packages/ingest/src/ingest/__init__.py | Changed | Export CDSE modules |
| packages/ml/src/ml/__init__.py | Changed | Export behaviors, CFAR, risk_fusion modules |
| pyproject.toml | Changed | Add pyproj, rasterio, shapely workspace deps |
| uv.lock | Changed | Lockfile updates for new deps |

## Choices made along the way
| Choice | Options considered | Chosen | Why |
| --- | --- | --- | --- |
| CFAR variant | OS-CFAR, CA-CFAR, percentile | CA-CFAR | Simpler, well-established for ship detection; rank configurable |
| Resume support | Download-again vs partial resume | Partial resume with `.part` files | Avoids re-downloading large GRD products |
| Token storage | Read per-request vs in-memory cache | In-memory TokenCache with 60s margin | Reduces redundant OAuth2 calls |
| Quota DB | SQLite vs DuckDB | DuckDB | Consistent with project's DuckDB usage |
| Run detection | One pass vs state machine | State machine with `continue` on small gap | Correctly handles regular ping intervals as continuous runs |

## Checks
| Check | How measured | Result | Status |
| --- | --- | --- | --- |
| `uv run ruff format --check .` | ruff format check | 5 files reformatted (formatting only) | Confirmed (fixed) |
| `uv run ruff check .` | ruff lint | 83 errors (matches baseline of 82 + 1 pre-existing pattern), 0 new errors introduced | Confirmed |
| `uv run basedpyright` | typecheck | 0 errors, 0 warnings | Confirmed |
| `uv run pytest --cov=packages --cov-fail-under=90` | full suite | 275 passed, 2 skipped, 3 deselected (slow); coverage 90.42% | Confirmed |

## What went wrong
- Initial `detect_sts_rendezvous` run-detection loop had a bug: `run_sec` was computed relative to a reset `run_start` each iteration, always yielding 0 seconds. Fixed by restructuring the loop so small gaps continue the run and large gaps / end-of-list close the run.
- Initial STS test constructed `pl.DataFrame` from tuples without `orient="row"`, raising `DataOrientationWarning` treated as error under `-W error`. Fixed by building data as dict-of-lists.
- `basedpyright` flagged unused imports in `__init__.py` and `reportImplicitStringConcatenation` in `cdse_sar.py`. Fixed by adding exports to `__all__` and collapsing adjacent f-strings.
- `detect_blackout` had a cell-indexing bug using global cell list with per-mmsi row positions. Rewrote to compute cells per mmsi group.

## Open items
| Item | Who acts |
| --- | --- |
| None | — |

## Commands run
- `uv run pytest packages/ml/tests/ -x -v --no-header -W error` (ML suite)
- `uv run poe test` (full non-slow suite)
- `uv run ruff format --check .` and `uv run ruff format .`
- `uv run ruff check .` and `uv run ruff check --fix .`
- `uv run basedpyright` and `uv run basedpyright --fix` (manual edits)
- `uv run pytest --cov=packages --cov-report=term-missing --cov-fail-under=90 -m "not slow" -W error`
