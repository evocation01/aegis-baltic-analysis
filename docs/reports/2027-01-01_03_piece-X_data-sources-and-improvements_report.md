# Remaining data sources and improvement audit: execution report

Finished: 2027-01-01 20:53 (Istanbul, UTC+3)

- Started: 2027-01-01 20:53 (Istanbul, UTC+3)
- Piece and branch: piece-X / dev
- Prompt: docs/prompts/2027-01-01_03_piece-X_data-sources-and-improvements.md
- Who ran it, and the AI tool and model: Kilo (kilo/openrouter/free) for the user
- Commits of the work (the report's own commit follows them):
  - docs: data source research and improvement audit

## Summary
The user asked where the remaining data gaps can be filled and what else can be improved. This is a research and audit task: no code changed. The report lists concrete vendors, public authorities and non-governmental sources per open gap (global AIS tracks, SAR events, cable completeness, ownership and sanctions, alert dates) with licence notes, and ranks the code and user-experience improvements found by reading the frontend, API routers, worker and export scripts. The highest-value code fixes are: the FastAPI routers still serve synthetic data instead of the generated bundle, the time slider is a row index rather than a time cursor, the vessel drawer contains hardcoded placeholder values, and alerts are never shown on the map.

## Files added or changed
| File | New or changed | Why |
|------|----------------|-----|
| docs/prompts/2027-01-01_03_piece-X_data-sources-and-improvements.md | new | Save the prompt verbatim |
| docs/reports/2027-01-01_03_piece-X_data-sources-and-improvements_report.md | new | This research report |

## Remaining data and where to get it

### 1. Global AIS vessel tracks (current gap: DMA covers the Baltic only)

| Source | Coverage | Access and licence | Fit |
|--------|----------|--------------------|-----|
| Global Fishing Watch Vessels and 4Wings APIs | Global, 2012 to about 96 hours ago; hourly positions and individual vessel tracks | Free non-commercial API token; commercial use requires permission | Best free global tracks; hourly sampling is too sparse for dense coastal tracks but good for worldwide vessel presence |
| Global Fishing Watch Events API (`public-global-encounters-events:latest`, `public-global-loitering-events:latest`, `public-global-gaps-events:latest`, `public-global-port-visits-events:latest`) | Global | Same token | Directly supplies dark-vessel (AIS gap), encounter/STS and loitering alerts with positions and dates, which the current alerts lack |
| AISStream.io | Global live WebSocket, community receivers | Free account, no redistribution licence | Live layer only; uneven mid-ocean coverage |
| MarineCadastre.gov (NOAA and BOEM) | United States waters, 2009 onwards | Free public data, GeoParquet from 2024 | Deep historical archive for American waters |
| Danish Maritime Authority AIS | Danish waters and Baltic approaches | Free, daily files on application | Fits the current Baltic focus; could extend the DMA track set |
| Kystverket and BarentsWatch | Norwegian economic zone, Svalbard, Jan Mayen | Free under Norwegian Licence for Open Government Data (NLOD), API registration | Nordic extension of the track layer |
| Australian Maritime Safety Authority | Australian search-and-rescue region | Free monthly shapefiles | Indo-Pacific extension at roughly hourly resolution |
| AISHub | Global pooled feed | Reciprocity: must contribute a receiver feed | Personal or research use; terms vary |
| Commercial satellite AIS (Spire, ORBCOMM, Lloyd's List Intelligence, MarineTraffic) | Global, including mid-ocean | Paid licence | Only real option for continuous mid-ocean tracks |

Recommended path: add a Global Fishing Watch ingest module (presence grid plus events) behind an optional `GFW_API_TOKEN`, and optionally a Danish Maritime Authority file reader to extend the Baltic tracks.

### 2. SAR and alert coverage

| Gap | Source | Notes |
|-----|--------|-------|
| Chip imagery is metadata only; chips are a single date window (September to October 2025) | CDSE OData catalogue (already integrated) with Sentinel-1 GRD; Copernicus Data Space STAC API for bulk search | Widen the date window or add a start/end parameter to the export script |
| Thermal and night-time dark-vessel detections | NASA FIRMS (fire and thermal anomalies), VIIRS night lights | Free; complements SAR for ship-to-ship transfers |
| AIS-gap and encounter events | Global Fishing Watch Events API | See section 1 |
| Historical alert dates for the 424 false-flag records | The Greenpeace report publication date (2 October 2025); the CSV itself has no event date | Keep empty until a dated source (for example Global Fishing Watch or Equasis detention records) is joined |

### 3. Subsea cable completeness

| Source | What it adds | Access and licence |
|--------|--------------|--------------------|
| EMODnet Human Activities Pipelines dataset | Pipelines and power interconnectors, which the current telecom-only file omits | Free, no restrictions; add the layer to the export |
| EMODnet Cables: Landing Stations | Cable landing points for context and labels | Free |
| TeleGeography Submarine Cable Map (`submarinecablemap.com` JSON API) | ~690 cable systems with owners, suppliers, ready-for-service dates and landing points | Old snapshot published under CC BY-NC-SA 3.0; current geocoded dataset is licensed annually; map references are CC BY-SA 4.0 |
| OpenStreetMap submarine cables | Power cables and some telecom routes | ODbL, free with attribution and share-alike |

### 4. Ownership, sanctions and vessel identity

| Source | What it adds | Access and licence |
|--------|--------------|--------------------|
| OpenSanctions maritime CSV (already used) | Consolidated watchlists, IMO, MMSI, flag, risk | CC BY-NC 4.0; commercial use needs a licence |
| GLEIF LEI API | Legal entity names, addresses and parent relationships for owners | Free, public API; the `ingest/gleif.py` module already exists |
| sanctionedvessels.org API | Nightly sanctions records from eight authorities with dates and source documents | CC BY 4.0, free and keyless, CORS enabled |
| OFAC Sanctions List Service, UK OFSI, EU Financial Sanctions Database, UN Consolidated List | Primary designations | Free, public download or API |
| IMO GISIS | Ship and company particulars | Free, registration required, no bulk API |
| Equasis | Registered owner, ISM manager, port state control history | Free with registration; bulk extraction is forbidden by its terms |
| Paris MoU and Tokyo MoU inspection databases | Detentions and deficiencies | Free web search |

### 5. Supporting context

| Layer | Source | Licence |
|-------|--------|---------|
| Vessel density rasters | EMODnet Human Activities Shipping Density | Free |
| Bathymetry | GEBCO gridded bathymetry | Free with attribution |
| Ports and anchorages | EMODnet Main Ports; Global Fishing Watch anchorages reference | Free |

## Improvements to be done

Ranked by impact against effort.

| Rank | Improvement | Where |
|------|-------------|-------|
| 1 | FastAPI routers return hardcoded `SYN_*` data instead of the generated bundle; make them read the same parquet and JSON files as the static frontend | `apps/api/src/api/routers/*.py` |
| 2 | `getSarChips()` ignores `NEXT_PUBLIC_API_URL`; in API mode it still calls the DuckDB worker, and no `/sar-chips` endpoint exists | `apps/web/lib/data-source.ts`, `apps/api` |
| 3 | Time slider steps through a concatenated row index of 40 vessels, not a real time cursor; sort by timestamp and add per-vessel track lines so the slider animates the day | `MaritimeMap.tsx` |
| 4 | Vessel drawer shows hardcoded placeholders (NFA likelihood 0.84, fixed chip ids, ownership depth 2); wire it to provider data and alerts | `VesselIntelligenceDrawer.tsx` |
| 5 | Alerts are loaded by nobody and drawn nowhere; add an alerts panel or markers once coordinates exist | `MaritimeMap.tsx` |
| 6 | Cable and chip features have no click interaction; add popups with cable name and kind, and chip backscatter, date and SAR product id | `MaritimeMap.tsx` |
| 7 | Ownership query interpolates the identifier directly into SQL; validate it as digits before querying | `data-source.ts` |
| 8 | No tests cover `MaritimeMap` helpers (risk thresholds, cable path parsing, GeoJSON builders); extract them and unit-test | `apps/web` |
| 9 | The 127 chip JSON files are registered and read through DuckDB; a single combined parquet would cut request count and startup time | `scripts/export_static.py`, worker |
| 10 | Parquet files are gitignored, so a Vercel build depends on generating the bundle in CI; add a build step or commit the bundle | repository config |
| 11 | Legend entries are static; add click-to-toggle per layer and a cable kind filter | `MaritimeMap.tsx` |
| 12 | Accessibility: the risk tier button has no accessible state announcement and the slider has no label | `MaritimeMap.tsx` |
| 13 | Traces are redrawn entirely on every slider tick (rebuilding all GeoJSON); throttle with requestAnimationFrame | `MaritimeMap.tsx` |
| 14 | Risk tiers are backscatter quantiles only; connect the ML risk fusion output once it is wired to the static bundle | `packages/ml` |
| 15 | Data attribution line omits the SAR source and CDSE terms; add them to the legend footer | `MaritimeMap.tsx` |

## Choices made along the way
| Choice | Options considered | Chosen | Why |
|--------|-------------------|--------|-----|
| Scope | Implement the top improvements now / audit only | Audit and report only | The user asked to check and report; implementation can follow |
| AIS recommendation | Single vendor / layered regional and Global Fishing Watch | Layered | No single free source covers the world with dense tracks; Global Fishing Watch gives presence and events, regional archives give resolution |

## Checks
| Check | How it was measured (the command) | Result | Status |
|-------|-----------------------------------|--------|--------|
| Repository inspected | Read routers, data source, map, drawer, export script | Findings listed above | Confirmed |
| External sources checked | Web search on 2027-01-01 (English sources, checked date in results) | Sources and licences recorded | Confirmed |

## What went wrong
Nothing failed. Licence caveats: Global Fishing Watch and OpenSanctions are free for non-commercial use only, and TeleGeography's current cable dataset requires a paid licence; these should be confirmed with the project owner before ingestion.

## Open items
| Item | Who acts (a piece, or the Coder) |
|------|----------------------------------|
| Choose which of the ranked improvements to implement first | Coder |
| Obtain a Global Fishing Watch token (non-commercial) if global tracks and events are wanted | Coder |
| Decide whether non-commercial licences (OpenSanctions, Global Fishing Watch) are acceptable for the project | Coder |
| Make the API routers read the real bundle instead of synthetic data | A piece |

## Commands run
1. Read `apps/api/src/api/routers/*.py`, `apps/web/lib/data-source.ts`
2. Web searches for free AIS sources, submarine cable datasets, vessel ownership and sanctions APIs, Global Fishing Watch Events API and EMODnet Human Activities datasets
3. `git add` / `git commit` / `git push` for the prompt and this report
