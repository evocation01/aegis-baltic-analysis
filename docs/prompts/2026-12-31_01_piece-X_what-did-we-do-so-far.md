Received: 2026-12-31 11:31 (Istanbul, UTC+3)

Piece: X
Given by: the user
AI tool and model: kilo/openrouter/free

The user asked "What did we do so far?" to resume a paused real-data swap task in the Aegis Baltic Analysis project. The follow-on task replaces remaining synthetic placeholder data with real AIS, cable, alert, ownership, and SAR chip data, validates, and commits:
- Remove/update hardcoded chip filenames in duckdb-worker/index.ts
- Regenerate cables.parquet (Baltic-filtered EMODnet with real names), tracks.parquet (DMA AIS), alerts.parquet (Greenpeace), ownership.json (OpenSanctions)
- Fix CDSE product_type/polarisation bbox handling and client_id from env; generate real SAR chip metadata via CDSE at canonical Baltic locations
- Write sar_chips manifest; run export; run ruff/flake8/pyright/pytest and pnpm test/lint/tsc
- Commit modularly and push docs/prompts + docs/reports
