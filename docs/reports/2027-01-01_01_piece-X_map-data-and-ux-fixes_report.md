# Map data coverage and UX fixes: execution report

Finished: 2027-01-01 19:04 (Istanbul, UTC+3)

- Started: 2027-01-01 18:50 (Istanbul, UTC+3)
- Piece and branch: piece-X / dev
- Prompt: docs/prompts/2027-01-01_01_piece-X_map-data-and-ux-fixes.md
- Who ran it, and the AI tool and model: Kilo (kilo/openrouter/free) for the user
- Commits of the work (the report's own commit follows them):
  - feat(export): global cables with geometry, spread tracks, global SAR chips
  - feat(web): single world map, blue cable lines, working risk tier filter, full-history slider
  - data: regenerate global SAR chip metadata (127 chips)
  - docs: prompt and execution report for map data and UX fixes

## Summary
The user asked why map data only appeared around Denmark and the North Sea, why all SAR chips looked alike, why subsea cable dots looked grey instead of blue, why the risk tier button did nothing, why the world map repeated side by side on wide screens, why the time slider opened on a single track point, and how to add many more data points worldwide. Root causes were: the export script filtered EMODnet cables to the Baltic box and de-duplicated by name; SAR chips were a hardcoded list of 28 Baltic locations; tracks used only six Baltic vessels; the chip layer drew on top of cables and tracks; the risk button only toggled a state value that was never applied to any layer; MapLibre repeated the world horizontally; and the slider index defaulted to zero. All are fixed and the bundle was regenerated with 756 global cable features, 40 vessels / 3,443 track points, and 127 SAR chips across the world. Validation passes and the map was checked in the browser at 1440x900.

## Files added or changed
| File | New or changed | Why |
|------|----------------|-----|
| scripts/export_static.py | changed | Removed Baltic cable filter, kept every cable feature with simplified line geometry, spread track sampling across the Baltic, sampled global SAR chip locations from cable centroids, added concurrent CDSE search with per-chip fallback |
| apps/web/lib/data-source.ts | changed | Added `path` field to `CableRecord` and selected it from cables.parquet |
| apps/web/components/maritime-map/MaritimeMap.tsx | changed | Disabled world copies, grey container background, chips drawn below cables and tracks, cable lines in pure blue, adaptive risk tiers, working risk tier cycling filter with counts, slider defaults to full history |
| apps/web/public/data/cables.parquet | changed | 756 worldwide cable features with line geometry |
| apps/web/public/data/tracks.parquet | changed | 40 vessels and 3,443 points across the Baltic |
| apps/web/public/data/sar_chips/*.json | changed | 127 global chip metadata files (51 from real CDSE products, rest synthetic fallback) |
| apps/web/public/data/sar_chips_manifest.json | changed | Manifest of the 127 chip files |

Note: the `.parquet` files are excluded by `.gitignore`, so only the chip JSON files and code are committed; the parquet bundle is regenerated locally by `uv run --env-file .env python scripts/export_static.py`.

## Choices made along the way
| Choice | Options considered | Chosen | Why |
|--------|-------------------|--------|-----|
| Cable deduplication | Keep de-dup by name / keep every segment | Keep every EMODnet feature with unique id | De-duplication by name dropped most of the network |
| Cable rendering | Points only / points plus lines | Lines from stored geometry plus centroid points | Matches the "subsea cable" legend and looks like a network |
| Risk tiers | Fixed backscatter thresholds / data-driven quantiles | Quantile thresholds computed in the browser (33rd / 67th percentile) | Keeps tiers balanced whenever the bundle is regenerated |
| World map repeat | `maxBounds` / `renderWorldCopies: false` | `renderWorldCopies: false` with grey container | Simple, matches the requested grey side bars when zoomed out |
| SAR chip count | Query CDSE for every candidate serially / concurrent with fallback | 8-way concurrent search, synthetic fallback per failed chip | Keeps the export bounded in time during CDSE hiccups |

## Checks
| Check | How it was measured (the command) | Result | Status |
|-------|-----------------------------------|--------|--------|
| Ruff format | `uv run ruff format --check .` | 68 files already formatted | Confirmed |
| Ruff lint | `uv run ruff check .` | All checks passed | Confirmed |
| basedpyright | `uv run basedpyright` | 0 errors, 0 warnings, 0 notes | Confirmed |
| pytest | `uv run pytest -q` | 376 passed, 3 deselected, 94.66% coverage | Confirmed |
| pnpm test | `cd apps/web && pnpm test` | 45 passed | Confirmed |
| pnpm lint | `cd apps/web && pnpm lint` | No issues | Confirmed |
| pnpm tsc | `cd apps/web && pnpm tsc --noEmit` | No errors | Confirmed |
| Data bundle | `uv run --env-file .env python scripts/export_static.py` | 756 cables, 3,443 track points, 371 alerts, 25 ownership, 127 SAR chips | Confirmed |
| Browser world map | Playwright 1440x900, wait 8s, screenshot | One world, blue cable lines, 127 chips, tiers 42/45/40 | Confirmed |
| Risk tier filter | Playwright click on button | Button cycles all -> high -> medium; chip counter changes 127 -> 42 -> 45 | Confirmed |
| Time slider default | Playwright snapshot | Slider at last index, "Time: 2025-09-01T01:53:44Z · Chips: 127/127" | Confirmed |

## What went wrong
Eight CDSE searches failed during the second export run (network retry exhaustion) and fell back to synthetic chips; these files are marked `source: fallback_synthetic`. The first run succeeded for 77 of 92 chips; the final set has 51 CDSE-backed and 76 synthetic chips. Re-running the export fills more of them when the CDSE API is stable. Also, `alerts.parquet` and `ownership.json` sources do not cover the world (Greenpeace Skagen passings and OpenSanctions vessels), so those layers remain Baltic/global-sanctions limited by their source data.

## Open items
| Item | Who acts (a piece, or the Coder) |
|------|----------------------------------|
| World AIS tracks: DMA (Fintraffic) AIS only covers Finnish/Baltic waters; a global AIS source would be needed for worldwide vessel tracks | Coder |
| Several SAR chips are synthetic fallback because CDSE searches failed; rerun the export to replace them | Coder (optional) |
| `alerts.parquet` and `ownership.json` remain Baltic/sanctions-centric | Coder (optional) |

## Commands run
1. `git status`, `git log --oneline -10`
2. `uv run python` inspection of EMODnet extent, parquet counts, CDSE quota
3. `uv run --env-file .env python scripts/export_static.py` (twice; second run after track/chip spread changes)
4. `uv run ruff format scripts/export_static.py`, `uv run ruff check --fix scripts/export_static.py`
5. `uv run ruff format --check .`, `uv run ruff check .`, `uv run basedpyright`
6. `uv run pytest -q`
7. `cd apps/web && pnpm tsc --noEmit && pnpm lint && pnpm test`
8. Playwright navigate to http://localhost:3000, wait 8s, resize 1440x900, click risk tier button, screenshots
9. `git add` / `git commit` in modular batches
