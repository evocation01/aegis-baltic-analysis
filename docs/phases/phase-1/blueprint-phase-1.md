Phase 1: Bounded-Memory AIS Ingestion & 3-Dialect Normalization
Objective: Stream and standardize multi-gigabyte historical DMA archives alongside real-time Baltic Fintraffic telemetry directly into unified, partitioned Parquet datasets while strictly operating under a 6.0 GB RAM memory ceiling on Apple Silicon M4.
Target Modules: packages/core/src/core/schemas.py, packages/ingest/src/ingest/dma.py, packages/ingest/src/ingest/digitraffic.py, packages/ingest/tests/test_dma.py.
Technical Specifications:
Implement an ephemeral disk decompression strategy: process only one daily archive (.zip) at a time inside isolated /tmp/aegis_dma_* directories, enforcing teardown inside finally blocks.
Implement heuristic header and delimiter dialect detection to handle all historical DMA variations:
Modern 26-column comma-delimited layout.
Legacy 22-column comma-delimited layout.
Unlabeled semicolon-delimited layout utilizing European comma decimal notation (45,123).
Stream processing pipeline using DuckDB 2.0 primitives (SET memory_limit='6GB'; SET preserve_insertion_order=false;) outputting directly to Hive-partitioned Parquet (data/processed/ais/year=YYYY/month=MM/day=DD/part.parquet).
Apply cleaning logic: discard invalid MMSI entries (mmsi == 0 or length != 9), deduplicate identical (timestamp, mmsi) observations, constrain points within Baltic Sea bounding coordinates (Lat 53.5°N to 66.0°N, Lon 7.5°E to 30.5°E), compute Haversine delta speeds between consecutive chronological pings per vessel, and flag is_kinematic_spoof = True when implied speed exceeds 40 knots.
Run strict runtime Pandera schema validation (AISPingSchema) across every transformed partition chunk before finalizing writes to storage.
Construct an asynchronous httpx ingestion loop for live Fintraffic Digitraffic Marine AIS telemetry, utilizing custom identification headers, jittered exponential retry curves, and automated snapshot serialization.
Definition of Done: 14 days of raw compressed DMA archives are fully ingested and transformed with process resident memory (RSS) remaining strictly < 6.5 GB. Comprehensive pytest coverage passes across all three dialects, kinematic anomaly detection, and schema compliance. Clean execution of poe check with zero linting or type violations.
