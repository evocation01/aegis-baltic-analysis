# Real static data bundle for the web frontend: execution report

Finished: 2026-12-30 22:34 (Istanbul, UTC+3)

- Started: 2026-12-30 17:52 (Istanbul, UTC+3)
- Piece and branch: X, dev
- Prompt: docs/prompts/2026-12-30_02_piece-X_real-data-fix.md
- Who ran it, and the AI tool and model: user, Kilo (openrouter/free)
- Commits of the work (the report's own commit follows them):
  - e9b4b60 feat(ml): regenerate static data bundle from real sources
  - e26e1c6 chore(api): simplify list_tracks comprehension formatting
  - 85a1342 feat(data): replace synthetic ownership with OpenSanctions vessels
  - 9b276cd … 641cd38 feat(data): add real cable-centroid SAR chips (batches 1–6)

## Summary
The web frontend was fed by `scripts/export_static.py`, which built every static file from hard-coded synthetic data (5 chokepoint cables, 2 synthetic vessel tracks, 1 alert, 3 ownership rows, 5 chokepoint SAR chip locations). The script was rewritten to read the real sources already present in the repository: EMODnet cable geometry, DMA AIS pings, Greenpeace shadow-fleet passings and OpenSanctions vessel records. The bundle now holds 28 real cables, 360 track points across 6 vessels, 371 alerts, 25 ownership records and 28 SAR chips at real cable centroids. The map was verified in the browser with the new data.

## Files added or changed
| File | New or changed | Why |
|------|----------------|-----|
| scripts/export_static.py | changed | Rewritten to build tracks, alerts, cables, ownership and SAR chips from real data sources |
| apps/web/public/data/ownership.json | changed | 25 real vessel records from OpenSanctions maritime.csv (IMO prefix cleaned) |
| apps/web/public/data/sar_chips/*.json | changed | Old 5 chokepoint chips deleted; 28 new chips at EMODnet cable centroids added |
| apps/api/src/api/routers/tracks.py | changed | Single-line comprehension formatting only |
| docs/prompts/2026-12-30_02_piece-X_real-data-fix.md | new | Prompt record |
| docs/reports/2026-12-30_02_piece-X_real-data-fix_report.md | new | This report |

Note: the generated `tracks.parquet`, `alerts.parquet` and `cables.parquet` files are ignored by `.gitignore` (`*.parquet`), so they are regenerated locally by running the script and are not committed.

## Choices made along the way
| Choice | Options considered | Chosen | Why |
|--------|--------------------|--------|-----|
| Tracks source | Existing synthetic tracks, full DMA ingest, sample DMA | Sample 6 moving Baltic vessels over 3 h from `aisdk-2025-09-01.csv` | Real AIS without a multi-gigabyte ingest; keeps the bundle under 50 MB |
| Vessel selection | Any vessel, vessels with movement | Vessels with `max(sog) > 5` inside the time window | Avoids stationary docked vessels making flat tracks |
| Cables | Processed `cables.parquet` (12 rows, name = shapefile stem), raw DE BSH shapefile | Raw `DE_BSH_CONTIS_Data_CablesLine.shp` (28 features) | Provides real cable names (`name_`) and centroids; processed parquet collapsed all names to the filename |
| Alerts | Greenpeace false-flags CSV, Greenpeace shadow fleet CSV | Shadow fleet passings (371) | Has a timestamp per passing, which the alert schema needs |
| Ownership identifiers | Leave IMO with `IMO` prefix, clean | Strip `IMO` prefix; deterministic `LEI-` from SHA-256 of IMO | Matches existing ownership schema; no real LEI data in OpenSanctions |
| SAR chip locations | Chokepoints, cable centroids, alert origins | Cable centroids | Same count as cables and derived from the real cable geometry |
| Cable coverage | All EMODnet country shapefiles | German BSH shapefile only | Only DE/UK/FR/ES/MT shapefiles exist locally; DE BSH is the only Baltic one. Baltic-wide coverage needs additional EMODnet data (see Open items) |

## Checks
| Check | How it was measured (the command) | Result | Status |
|-------|-----------------------------------|--------|--------|
| Python format | `uv run ruff format --check .` | 68 files already formatted | Confirmed |
| Python lint | `uv run ruff check .` | All checks passed | Confirmed |
| Python types | `uv run basedpyright` | 0 errors, 0 warnings, 0 notes | Confirmed |
| Python tests | `uv run pytest` | 376 passed, 3 deselected, coverage 94.72% | Confirmed |
| Web unit tests | `cd apps/web && pnpm test` | 4 files, 45 tests passed | Confirmed |
| Web lint | `cd apps/web && pnpm lint` | clean | Confirmed |
| Web types | `cd apps/web && pnpm tsc --noEmit` | clean | Confirmed |
| Browser render | Playwright on http://localhost:3000 | Map shows 28 cable dots, vessel track dot, time slider `2025-09-01T00:00:00Z`; data fetch HTTP 200; 25 ownership records; only a favicon 404 in console | Confirmed |

## What went wrong
- DuckDB's `read_csv_auto` parsed the DMA `# Timestamp` column as TIMESTAMP already, so the `strptime` wrapper was rejected; fixed by casting directly.
- Vessel selection initially picked a docked vessel (sog 0) because the time window was applied only after vessel selection; fixed by applying the cutoff inside the vessel query.
- OpenSanctions `imo` values carry an `IMO` prefix (e.g. `IMO9427366`); stripped.
- `ruff` flagged naive-datetime construction (`DTZ007`) for the Greenpeace `Passed At` strings; one `# noqa: DTZ007` was added with the reason noted above the line.

## Open items
| Item | Who acts (a piece, or the Coder) |
|------|----------------------------------|
| Baltic-wide cable coverage: only the German BSH shapefile is local; download the EMODnet Baltic-wide cables to get cables off the DE/SE coast | Follow-up |
| CDSE SAR chip fetching for real imagery (currently metadata only at cable centroids) | Follow-up |
| Alerts are not rendered on the map (`getAlerts` unused in components); wire an alerts layer if wanted | Follow-up |

## Commands run
1. `git status`, `git diff`, `git log --oneline -10`
2. `uv run python` (DuckDB/polars/geopandas) to inspect DMA, EMODnet, Greenpeace and OpenSanctions sources
3. `uv run python scripts/export_static.py`
4. `uv run ruff format --check .`, `uv run ruff check .`, `uv run basedpyright`, `uv run pytest`
5. `cd apps/web && pnpm test && pnpm lint && pnpm tsc --noEmit`
6. `uv run python -m uvicorn api.main:app --port 8000` and `pnpm dev` for browser verification
7. Playwright navigation, evaluation and screenshot on http://localhost:3000
8. `git add` / `git commit` in modular batches (≤5 files per commit)
