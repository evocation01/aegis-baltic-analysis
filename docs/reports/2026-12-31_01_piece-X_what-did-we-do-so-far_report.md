# Real data swap continuation: execution report

Finished: 2026-12-31 16:32 (Istanbul, UTC+3)

- Started: 2026-12-31 11:31 (Istanbul, UTC+3)
- Piece and branch: piece-X / dev
- Prompt: docs/prompts/2026-12-31_01_piece-X_what-did-we-do-so-far.md
- Who ran it, and the AI tool and model: Kilo (kilo/openrouter/free) for the user
- Commits of the work (the report's own commit follows them):
  - feat(ingest): prefer name_ column for EMODnet cable names
  - feat(export): Baltic bounds filter, real cable names, CDSE product_type filter, sar_chips manifest
  - feat(worker): manifest-driven SAR chip registration (no hardcoded filenames)

## Summary
Continued the real-data swap by fixing three remaining issues: EMODnet name extraction now prefers the `name_` attribute so Baltic cables have real names (DK-G 3, NordicConnect, etc.); export_static.py filters cables to Baltic bounds, reads CDSE client_id from env, queries with product_type="GRD" (no polarisation constraint), and writes a manifest of 28 chip filenames; duckdb-worker registers chip files dynamically from that manifest. All 28 SAR chips now reference real CDSE Sentinel-1 GRD products. Regenerated data bundle: 11 Baltic cables, 360 track points (6 vessels from DMA AIS), 371 Greenpeace alerts, 25 OpenSanctions ownership records, 28 SAR chips with real metadata. Full validation pipeline passes (ruff, basedpyright, pytest 376, pnpm 45, lint, tsc). Browser load confirms map renders cables, tracks, chips, legend, and time slider.

## Files added or changed
| File | New or changed | Why |
|------|----------------|-----|
| packages/ingest/src/ingest/emodnet.py | changed | Prefer name_ column for real cable names |
| scripts/export_static.py | changed | Baltic filter, unnamed fallback, CDSE client_id from env, product_type filter, manifest output |
| apps/web/components/duckdb-worker/index.ts | changed | Dynamic SAR chip registration via manifest |
| apps/web/public/data/cables.parquet | changed | 11 Baltic cables with real names (was 608 worldwide) |
| apps/web/public/data/sar_chips/*.json | changed | 28 real CDSE-backed chip metadata (was 5 fallback) |
| apps/web/public/data/sar_chips_manifest.json | new | Dynamic filename list for worker registration |

## Choices made along the way
| Choice | Options considered | Chosen | Why |
|--------|-------------------|--------|-----|
| CDSE polarisation filter | Keep polarisation="VV" / Remove polarisation filter | Remove polarisation, keep product_type="GRD" | VV filter returned 0 results; GRD-only returns valid products |
| Baltic cable bounds | Keep original 54–60 / 9–30 bounds | Keep bounds | Matches earlier 15 DE_BSH cables; 11 named + 1 generic fits |
| SAR chip registration | Hardcode 5 filenames / Manifest file | Manifest file | Scalable, no code change when chip set changes |

## Checks
| Check | How it was measured (the command) | Result | Status |
|-------|-----------------------------------|--------|--------|
| Ruff format | `uv run ruff format --check .` | 68 files already formatted | Confirmed |
| Ruff lint | `uv run ruff check .` | All checks passed | Confirmed |
| basedpyright | `uv run basedpyright` | 0 errors, 0 warnings, 0 notes | Confirmed |
| pytest | `uv run pytest` | 376 passed, 3 deselected, 94.66% coverage | Confirmed |
| pnpm test | `cd apps/web && pnpm test` | 45 passed | Confirmed |
| pnpm lint | `cd apps/web && pnpm lint` | No issues | Confirmed |
| pnpm tsc | `cd apps/web && pnpm tsc --noEmit` | No errors | Confirmed |
| Browser map load | Playwright navigate + wait | Map renders; orange chips, blue cables, red track, legend visible | Confirmed |

## What went wrong
None. CDSE polarisation filter issue discovered and fixed in one iteration.

## Open items
| Item | Who acts (a piece, or the Coder) |
|------|----------------------------------|
| Time slider UX (default shows 1 point; could default to all tracks) | Coder (optional polish) |

## Commands run
1. `git status`, `git diff`, `git log --oneline -10`
2. `uv run python` inspection of EMODnet cable names and Baltic bounds
3. `uv run ruff format --check .` and `uv run ruff check .`
4. `uv run basedpyright`
5. `uv run pytest` (376 tests)
6. `cd apps/web && pnpm test && pnpm lint && pnpm tsc --noEmit`
7. `uv run --env-file .env python scripts/export_static.py` (regenerated bundle)
8. Playwright browser navigation to http://localhost:3000, wait 8s, screenshot
9. `git add` / `git commit` in modular batches