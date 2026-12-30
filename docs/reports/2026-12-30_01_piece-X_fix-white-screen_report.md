# Fix white screen on web frontend: execution report

Finished: 2026-12-30 12:36 (Istanbul, UTC+3)

- Started: 2026-12-30 10:11 (Istanbul, UTC+3)
- Piece and branch: X, dev
- Prompt: docs/prompts/2026-12-30_01_piece-X_fix-white-screen.md
- Who ran it, and the AI tool and model: user, Kilo (openrouter/free)
- Commits of the work (the report's own commit follows them):
  - fix(web): correct DuckDB JSON reads, register static data files, fix init race
  - fix(web): restore map rendering and guard provider promise rejections

## Summary
Diagnosed and fixed the white-screen frontend. Four distinct faults were found and repaired: a concurrent-initialisation race in `UnifiedDataProvider` that let queries run before DuckDB files were registered; JSON files read with `read_parquet` (needs `read_json_auto`); a MapLibre map-init effect that never reset its instance ref after cleanup, so the map was destroyed and never recreated; and a MapLibre web-worker URL that failed to load under Next.js 16 Turbopack. The map now renders the Baltic Sea with cables, tracks and SAR chip layers loaded, with zero console errors.

## Files added or changed
| File | New or changed | Why |
|------|----------------|-----|
| apps/web/components/duckdb-worker/index.ts | changed | Added `registerFiles()` to register `/data/*` static files with DuckDB-WASM |
| apps/web/components/duckdb-worker/index.test.ts | changed | Added `registerFileURL` and `DuckDBDataProtocol` mocks |
| apps/web/lib/data-source.ts | changed | Fixed concurrent init race (`_duckDbPromise`); switched JSON reads to `read_json_auto`; added `name` to ownership query |
| apps/web/lib/data-source.test.ts | changed | Updated SQL expectations to `read_json_auto`; added `registerFileURL` mock |
| apps/web/components/maritime-map/MaritimeMap.tsx | changed | `setWorkerUrl` for Turbopack; reset `mapInstance.current` in cleanup; `.catch()` on provider calls |
| apps/web/components/vessel-dossier/VesselIntelligenceDrawer.tsx | changed | `.catch()` on ownership provider call to avoid unhandled rejection |

## Choices made along the way
| Choice | Options considered | Chosen | Why |
|--------|--------------------|--------|-----|
| How to read JSON in DuckDB-WASM | `read_parquet`, `read_json_auto` | `read_json_auto` | Parquet reader rejects JSON with "No magic bytes"; JSON reader auto-detects the NDJSON/array formats present |
| MapLibre worker under Turbopack | copy worker to `public/`, `setWorkerUrl(new URL(...))` | `setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url))` | Documented MapLibre approach for Next.js 15+ with Turbopack; emits hashed asset automatically |
| Registering static files | `registerFileBuffer` via fetch, `registerFileURL` HTTP | `registerFileURL` HTTP | Docs confirm glob works over the file registry; files served same-origin from `public/data` |

## Checks
| Check | How it was measured (the command) | Result | Status |
|-------|-----------------------------------|--------|--------|
| Web unit tests | `cd apps/web && pnpm test` | 4 files, 45 tests passed | Confirmed |
| TypeScript | `cd apps/web && pnpm exec tsc --noEmit` | no output (exit 0) | Confirmed |
| Browser render | Playwright on http://localhost:3000 | Map canvas, 3 data layers, 5 features each, 0 console errors | Confirmed |
| Lint | `cd apps/web && pnpm lint` | `next lint` removed in Next.js 16; no ESLint config present | Failed (pre-existing, unrelated) |

## What went wrong
- `pnpm lint` fails because `next lint` was removed in Next.js 16 and the project has no ESLint config. This predates the fix and is not caused by these changes.
- The favicon returns 404, a pre-existing minor issue.

## Open items
| Item | Who acts (a piece, or the Coder) |
|------|----------------------------------|
| Replace `next lint` with an ESLint config or remove the script | Coder |
| Map re-initialises whenever track/cable/SAR state changes (view resets) — could be split into init + layer-update effects | Follow-up |

## Commands run
1. `git status`, `git log --oneline -10`, `git diff`
2. read README.md, AGENTS.md, web source files
3. `uv run python -c "import duckdb; ..."` to inspect parquet coordinates
4. `cd apps/web && pnpm test`
5. `cd apps/web && pnpm exec tsc --noEmit`
6. `cd apps/web && pnpm lint`
7. Playwright browser navigation/evaluation on http://localhost:3000
8. `git add` / `git commit` for modular commits (see below)
