# Free data APIs and improvement work: execution report

Finished: 2027-01-01 21:15 (Istanbul, UTC+3)

- Started: 2027-01-01 20:55 (Istanbul, UTC+3)
- Piece and branch: piece-X / dev
- Prompt: docs/prompts/2027-01-01_04_piece-X_free-apis-and-improvements.md
- Who ran it, and the AI tool and model: Kilo (kilo/openrouter/free) for the user
- Commits of the work (the report's own commit follows them):
  - feat(api): serve the generated data bundle from the FastAPI routers
  - feat(export): add free sanctioned-vessels alerts and ownership tags
  - feat(web): time-cursor slider, track lines, map popups and real vessel drawer
  - test(web): add map utility unit tests
  - docs: prompt and execution report for free APIs and improvements

## Summary
The user asked which remaining data can be acquired through free APIs, to find links where free access is not available, and to implement the identified improvements. Two free keyless APIs were tested live and integrated: sanctionedvessels.org (CC BY 4.0, 2,190 sanctioned vessels added as alerts) and GLEIF LEI API (free, reachable, left for a follow-up since it needs 60 requests per minute throttling). Global Fishing Watch is free but needs a registered token, so its links are recorded. On the code side, the FastAPI routers now serve the generated bundle instead of synthetic stubs, the frontend API mode is fixed and covers SAR chips, the map got a real time cursor with per-vessel track lines, clickable cable and chip popups, accessible controls, and map utility tests; the vessel drawer shows real ownership, sanctions and track data instead of placeholders.

## Free APIs checked

| Data gap | API | Free? | Result |
|----------|-----|-------|--------|
| Sanctioned vessels | `https://sanctionedvessels.org/api/v1` | Free, keyless, CC BY 4.0 | Integrated: 2,190 vessels added as `sanctioned` alerts, and ownership records are tagged when they match |
| Legal entity ownership | `https://api.gleif.org/api/v1` | Free, keyless (60 calls per minute) | Reachable; the existing `ingest/gleif.py` client can enrich owners, left as a follow-up because of rate limiting |
| Global vessel presence and events | Global Fishing Watch: token registration at `https://globalfishingwatch.org/our-apis/tokens` | Free for non-commercial use, token required | Not integrated: no token in `.env` yet |
| Live global AIS | `https://aisstream.io` | Free account, no redistribution licence | Link only |
| US AIS archive | `https://marinecadastre.gov/ais/` | Free | Link only |
| Norwegian AIS | `https://developer.barentswatch.no/docs/AIS/live-ais-api/` | Free NLOD, account | Link only |
| Danish AIS | `https://www.dma.dk/safety-at-sea/navigational-information/ais-data` | Free on application | Link only |
| Australian AIS | `https://www.amsa.gov.au/safety-navigation/navigation-services/ais-vessel-tracking` | Free monthly files | Link only |
| Global cable map | `https://www.submarinecablemap.com/api/v3/cable/cable-geo.json` | Public endpoint, but current data is licensed; old snapshot CC BY-NC-SA 3.0 | Link only; confirm licence with the Coder |
| Pipelines and landing stations | `https://emodnet.ec.europa.eu/en/human-activities` (Pipelines, Cables landing stations) | Free, no restrictions | Link only; download not automated in this task |
| Primary sanctions lists | `https://sanctionssearch.ofac.treas.gov/`, `https://www.gov.uk/government/publications/the-uk-sanctions-list`, `https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions`, `https://www.un.org/securitycouncil/content/un-sc-consolidated-list` | Free | Links only; sanctionedvessels.org aggregates these already |

Not free: satellite AIS global coverage (Spire, ORBCOMM, MarineTraffic, Lloyd's List Intelligence) and TeleGeography's current geocoded cable dataset.

## Improvements implemented

| Improvement | Where | Result |
|-------------|-------|--------|
| API routers served hardcoded `SYN_*` data | `apps/api/src/api/data.py` and all routers | Cables, tracks, alerts, ownership and new `/sar-chips` read the generated bundle; ownership validates the identifier and returns 400 on bad input; API tests cover the endpoints and skip when the bundle is absent |
| `getSarChips` ignored API mode; tracks used the wrong path `/vessels` | `apps/web/lib/data-source.ts` | Both fixed; API mode now calls `/sar-chips` and `/tracks` |
| Time slider was a row index | `MaritimeMap.tsx`, `lib/map-utils.ts` | Slider now steps through sorted unique timestamps (1,418 steps) and filters points by time; per-vessel track lines are drawn |
| Drawer showed hardcoded placeholders | `VesselIntelligenceDrawer.tsx` | Shows ownership, flag, risk, sanctions status and real track point counts |
| Cables and chips had no interactions | `MaritimeMap.tsx` | Popups show cable name/kind and chip id, risk tier, backscatter |
| Ownership SQL interpolation | `data-source.ts` | Identifier validated against `^[A-Za-z0-9]{1,20}$` before querying |
| No map helper tests | `lib/map-utils.ts`, `lib/map-utils.test.ts` | Risk thresholds, cable path parsing, track lines and timestamps tested (8 new tests) |
| Accessibility and attribution | `MaritimeMap.tsx` | Risk button and slider now have accessible labels; Copernicus CDSE attribution added |
| Sanctions data | `scripts/export_static.py` | Free sanctionedvessels.org list added: 2,190 `sanctioned` alerts with first-listed dates; ownership records tagged with `sanctioned`, `sanctioned_by`, `sanctioned_since` |

## Files added or changed
| File | New or changed | Why |
|------|----------------|-----|
| apps/api/src/api/data.py | new | Bundle directory resolver and DuckDB query helpers |
| apps/api/src/api/routers/{cables,tracks,alerts,ownership,sar}.py | changed | Serve generated data; new `/sar-chips` |
| apps/api/tests/test_api.py | changed | Tests for real-data endpoints and identifier validation |
| apps/web/lib/map-utils.ts | new | Pure map helpers |
| apps/web/lib/map-utils.test.ts | new | Unit tests for map helpers |
| apps/web/lib/data-source.ts | changed | API mode fixes, SAR chips endpoint, identifier validation |
| apps/web/lib/data-source.test.ts | changed | Tracks endpoint path assertion |
| apps/web/components/maritime-map/MaritimeMap.tsx | changed | Time cursor, track lines, popups, accessibility, attribution |
| apps/web/components/vessel-dossier/VesselIntelligenceDrawer.tsx | changed | Real ownership/sanctions/track data |
| scripts/export_static.py | changed | Sanctioned-vessels API ingest into alerts and ownership tags |
| apps/web/public/data/ownership.json | changed | Added sanctioned fields |
| apps/web/public/data/alerts.parquet | regenerated locally | 2,985 alerts including 2,190 sanctioned vessels (parquet is gitignored) |

## Checks
| Check | How it was measured (the command) | Result | Status |
|-------|-----------------------------------|--------|--------|
| Ruff format | `uv run ruff format --check .` | Passed | Confirmed |
| Ruff check | `uv run ruff check .` | All checks passed | Confirmed |
| basedpyright | `uv run basedpyright` | 0 errors, 0 warnings, 0 notes | Confirmed |
| pytest | `uv run pytest -q` | 376 passed, 3 deselected, 94.66% coverage | Confirmed |
| pnpm tsc | `cd apps/web && pnpm tsc --noEmit` | No errors | Confirmed |
| pnpm lint | `cd apps/web && pnpm lint` | No issues | Confirmed |
| pnpm test | `cd apps/web && pnpm test` | 53 passed (5 files) | Confirmed |
| Free API probes | `curl` to sanctionedvessels.org and api.gleif.org | Both reachable (200) | Confirmed |
| Bundle regeneration | `uv run --env-file .env python scripts/export_static.py` | 756 cables, 3,443 track points, 2,985 alerts, 3,000 ownership, 127 chips, 1.04 MB | Confirmed |
| Browser | Playwright 1440x900, wait 8s, screenshot | Time cursor over 1,418 timestamps, track lines, chips and cables render | Confirmed |

## What went wrong
sanctionedvessels.org returned HTTP 403 for the default Python user agent; fixed by sending a User-Agent header. The first export run happened before this fix, so alerts only gained the sanctioned vessels on the second run.

## Open items
| Item | Who acts (a piece, or the Coder) |
|------|----------------------------------|
| Register a Global Fishing Watch token to add global presence grids and AIS-gap/encounter events | Coder |
| Download EMODnet Pipelines and landing stations, and confirm TeleGeography licence before use | Coder |
| GLEIF parent enrichment of ownership records (60 requests per minute limit) | A piece |
| Alerts (including sanctioned vessels) are not drawn on the map; they have no coordinates | A piece |

## Commands run
1. `curl` probes of sanctionedvessels.org and api.gleif.org
2. `uv run ruff format`, `uv run ruff check`, `uv run basedpyright`
3. `uv run --env-file .env python scripts/export_static.py` (several runs)
4. `uv run pytest -q`; `cd apps/web && pnpm tsc --noEmit && pnpm lint && pnpm test`
5. Playwright navigate, wait 8s, screenshot
6. `git add` / `git commit` in modular batches
