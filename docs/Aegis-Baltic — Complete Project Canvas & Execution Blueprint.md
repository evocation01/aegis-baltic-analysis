# **Aegis-Baltic — Complete Project Canvas & Execution Blueprint**

All-Source Maritime Domain Awareness, Dark-Vessel, and Subsea Critical-Infrastructure Protection Engine for the Baltic Sea and Danish Straits.

# **1\. Executive Project Canvas**

| Canvas Dimension | Architectural Specification & Strategy |
| :---- | :---- |
| **Codename & Mission** | **Aegis-Baltic**: All-Source Maritime Domain Awareness, Dark-Vessel, and Subsea Critical-Infrastructure Protection Engine tailored specifically to the high-density, contested waters of the Baltic Sea and Danish Straits. |
| **Core Uniqueness** | Replaces naive static geofences with a synchronized four-layer intelligence stack:1. **TrAISformer**: Sparse four-hot causal trajectory autoregression.2. **GeoTrackNet NFA**: Geospatial *a contrario* Number of False Alarms anomaly calibration scoring.3. **Adaptive CFAR SAR Verification**: Quota-guarded Copernicus Sentinel-1 radar cross-correlation for non-emitting dark vessels.4. **Corporate Knowledge Graph**: Multi-hop ownership unmasking leveraging OpenSanctions and GLEIF LEI registers. |
| **Target Users & Use Cases** | **Stakeholders**: Operational maritime intelligence analysts (EMSA, NATO MARCOM pattern), marine hull and P\&I syndicates, critical subsea power and telecom cable operators, and OSINT investigative coalitions.**Scenarios**: Monitoring shadow-fleet sanctions evasion, interdicting intentional AIS transponder tampering, and early-warning tripwires for subsea infrastructure sabotage (e.g., deliberate anchor-drag and seabed loitering). |
| **Hardware & Runtime Target** | **Local Development**: MacBook Pro M4 (16 GB unified memory, macOS environment, PyTorch 2.15 with MPS backend, DuckDB 2.0 capped at 6 GB RAM, Polars 2.1 lazy pipelines).**Portability**: Deterministic cross-compilation and execution on Linux CUDA instances configured through standard `uv` environment markers. |
| **Software Engineering Standards** | Monorepo structured with `uv` workspaces (Python 3.12 target runtime). Static type verification via `basedpyright` in strict mode (`typeCheckingMode = "all"`, `pythonPlatform = "All"`), comprehensive linting through `ruff` (`select = ["ALL"]`), test integrity via `pytest` (minimum 80% branch coverage with warnings configured as errors). Structural schema validation driven by Pydantic v2 and Pandera `DataFrameModel`. Offline contract generation using FastAPI OpenAPI reflection feeding a Next.js App Router frontend with TypeScript strictness and `@hey-api/openapi-ts` client generation. |
| **Frontend & Zero-Cost Deployment** | Next.js App Router running MapLibre GL JS interleaved with deck.gl layers (`TripsLayer`, `PathLayer`, `BitmapLayer`, `ScatterplotLayer`) decoupled from SSR via `next/dynamic(..., { ssr: false })`. Public deployment runs fully statically on Vercel Free Tier querying optimized GeoParquet bundles (\< 50 MB total) directly through an in-browser DuckDB-WASM Web Worker. Dual-mode capability seamlessly fails over to an optional FastAPI backend on Render with Neon Postgres when an active API URL is supplied. |
| **Primary Validation Targets** | Trajectory prediction displacement error strictly \< 10 nautical miles across a 10-hour forecast horizon on held-out Danish Maritime Authority (DMA) Baltic tracks. Precision-Recall Area Under Curve (PR-AUC) and Brier calibration curves on synthetic 3-hour AIS blackout and cable-loitering injections. Resilient performance across a 1-day adversarial AIS coordinate-perturbation stress test. Full empirical cross-validation against the June–October 2025 Greenpeace Germany Skagen shadow-fleet passage register. |
| **Key Risks & Mitigations** | **1\. Copernicus SAR Quota Depletion**: Bounded monthly Processing Unit (PU) counter enforced locally within DuckDB; tasking restricted strictly to high-NFA anomalies or cable buffer violations.  **2\. DMA CSV Dialect Ingestion Out-of-Memory (OOM)**: Single-day-at-a-time decompression into temporary file storage combined with DuckDB 2.0 streaming pipeline.  **3\. OpenSanctions Licensing Compliance**: Explicit non-commercial research licensing declaration alongside strict modular decoupling behind dedicated repository adapter interfaces.  **4\. Danish PSI Act Privacy Mandates**: Hard prohibition against joining maritime telemetry with personal registry data or identifying non-corporate natural persons. |

# **2\. Data Sources, Quotas & Compliance Matrix**

| Source | Format & Footprint | Rate Limits / Cadence | License & Legal Constraints |
| :---- | :---- | :---- | :---- |
| **Danish Maritime Authority (DMA) Historical AIS** | Daily zipped CSV archives (\~570 MB zip, expanding to 1.5–2.6 GB raw CSV, \~10M records/day across 22-column, 26-column, and semicolon dialects). | Offline daily archives; decompression restricted strictly to single-file streaming processing via `/tmp`. | **Danish PSI Act Compliance**: Strictly prohibit cross-referencing, joining, or aggregating AIS positional tracks with personal licensee registers, private vessel ownership rolls, or identifiable individuals. |
| **Fintraffic Digitraffic Marine AIS** | Real-time Baltic AIS streaming over HTTP REST and WebSocket feeds. Preferred over aisstream.io due to predictable, clear data usage rights. | Continuous live stream; programmatic polling with automated backoff and identification metadata. | **CC BY 4.0**: Application user interfaces, footers, visual dashboards, and code repositories must clearly state: *"Source: Fintraffic / digitraffic.fi, license CC 4.0 BY"*. |
| **EMODnet Human Activities** | Submarine telecommunication cables, submarine high-voltage power interconnectors, and hydrocarbon pipelines in WFS and Shapefile formats. | Periodic static refresh; batch-converted into localized GeoParquet partitions. | **CC BY 4.0**: User interface dashboards and data lineage tables must explicitly display proper legal attribution to the EMODnet Human Activities Portal and Cogea Srl. |
| **Copernicus Data Space Ecosystem (CDSE)** | Sentinel-1 Interferometric Wide (IW) Ground Range Detected (GRD) VV/VH dual-polarization synthetic aperture radar (SAR) amplitude chips via STAC and Sentinel Hub APIs. | Free tier allocations: 10,000 requests and 10,000 Processing Units (PU) per rolling month (\~300 requests/minute). Direct S3 egress capped at 4 concurrent threads and 12 TB per 30 days. | **EU Copernicus Open Access Regulations**: Operational pipeline must programmatically limit calls using a persistent local quota ledger, triggering SAR acquisitions solely upon elevated risk scores. |
| **OpenSanctions Maritime** | Canonical JSON entity definitions (`entities.ftm.json`) and structured target representations (`targets.simple.csv`) covering \~264k maritime assets, registered operators, and sanctioned vessels. | Daily scheduled pipeline ingestion; cached index validation executed prior to full data download. | **Non-Commercial Research Access**: Codebase, distribution packages, and public deployment instances must carry clear non-commercial research designations, isolating access points behind dedicated provider adapters. |
| **GLEIF LEI Direct Hierarchy** | Structured REST API JSON outputs exposing full Legal Entity Identifier (LEI) relational trees (`/fuzzycompletions`, `/direct-parent-relationship`, `/ultimate-parent`, `/direct-children`). | On-demand REST lookups cached locally in persistent DuckDB relations to eliminate redundant egress. | **Open Global LEI Foundation Terms**: Corporate entity links require strict validation against a 7-field data quality criteria prior to acceptance into the maritime corporate graph. |
| **Greenpeace Germany Skagen Validation Set** | Static empirical transit registry (`20251002_skagen_passings_shadow_fleet.csv`) and affiliated false-flag documentation covering Baltic movements from June 19 to October 2, 2025\. | Static offline historical benchmark dataset. | **Open Research Reference**: Maintained strictly as an isolated, independent external ground-truth validation set for zero-shot performance audits. |

# **3\. Pre-Phase (Phase \-1): Prerequisites & Manual Setup Checklist**

## **1\. Repository & License Setup**

* Verify that the base template successfully passes `uv run poe check`, `uv run pytest`, and `pnpm --dir apps/web test`.  
* Establish a pristine, clean reference git tag `v0.1.0-template` prior to generating any domain-specific operational code.  
* Introduce an explicit root `LICENSE` file (MIT or Apache-2.0 for engine source code) paired with an unambiguous "Non-Commercial Research Data Notice" directly within the root `README.md` addressing OpenSanctions data rules and Danish PSI Act constraints.  
* Validate that `.gitignore` prevents unintentional leakage of large or sensitive artifacts:

```
data/raw/
data/processed/
data/sar/
*.parquet
*.duckdb
.env
```

## **2\. Accounts, API Keys & Environment Configuration**

* Establish a free CDSE user account on `dataspace.copernicus.eu`. Navigate to **Dashboard \-\> User Settings \-\> OAuth Clients** and instantiate an OAuth credential to produce `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET`.  
* Configure Fintraffic access by specifying an identifying user agent string; no secret key is required.  
* Confirm direct programmatic access to GLEIF LEI endpoints and OpenSanctions bulk static assets without authentication.  
* Construct the working `.env` file (and mirroring `.env.example`) containing the following variables:

```
CDSE_CLIENT_ID="your-cdse-client-id"
CDSE_CLIENT_SECRET="your-cdse-client-secret"
CDSE_MONTHLY_PU_LIMIT=8000
DIGITRAFFIC_USER="aegis-baltic-research/0.1"
AEGIS_DATA_DIR="./data"
DUCKDB_MEMORY_LIMIT="6GB"
NEXT_PUBLIC_API_URL=""
```

## **3\. Manual Data Downloads & Disk Budget (\~25–35 GB Allocation)**

* Initialize local disk directories across the repository workspace:

```
mkdir -p data/raw/dma data/raw/emodnet data/raw/opensanctions data/raw/greenpeace data/processed data/sar data/showcase
```

* **DMA AIS**: Manually download 14 consecutive daily `.zip` files from `http://aisdata.ais.dk/` covering the period June through October 2025 to align directly with the Greenpeace validation horizon (\~8 GB zipped archive; expands significantly during batch extraction). Save directly into `data/raw/dma/`.  
* **EMODnet Infrastructure**: Download Baltic/European Submarine Telecom, Power Cables, and Hydrocarbon Pipelines Shapefile/GeoJSON archives from the EMODnet Human Activities Portal into `data/raw/emodnet/`.  
* **OpenSanctions Maritime**: Fetch `entities.ftm.json` and `targets.simple.csv` from `https://www.opensanctions.org/datasets/maritime/` into `data/raw/opensanctions/`.  
* **Greenpeace Validation Ground Truth**: Download `20251002_skagen_passings_shadow_fleet.csv` alongside the affiliated false-flag tracking CSV from `https://daten.greenpeace.de/dataset/shadow-fleet-vessels-passing-skagen-june-19-to-oct-2-2025` into `data/raw/greenpeace/`.

## **4\. Workspace Dependency Additions**

* Add core scientific, machine learning, and spatial data packages to the workspace:

```
uv add --package ingest duckdb polars pandera httpx shapely pyproj
uv add --package ml torch h3 rasterio scipy lightgbm scikit-learn
```

* Install WebGL rendering, geospatial visualization, and map primitives inside the Next.js frontend package:

```
pnpm --dir apps/web add maplibre-gl deck.gl @deck.gl/mapbox @deck.gl/layers @deck.gl/geo-layers @deck.gl/aggregation-layers
```

# **4\. Phase-by-Phase Execution Blueprint & Dedicated AI Coding Prompts**

## **Phase 1: Bounded-Memory AIS Ingestion & 3-Dialect Normalization**

* **Objective**: Stream and standardize multi-gigabyte historical DMA archives alongside real-time Baltic Fintraffic telemetry directly into unified, partitioned Parquet datasets while strictly operating under a 6.0 GB RAM memory ceiling on Apple Silicon M4.  
* **Target Modules**: `packages/core/src/core/schemas.py`, `packages/ingest/src/ingest/dma.py`, `packages/ingest/src/ingest/digitraffic.py`, `packages/ingest/tests/test_dma.py`.  
* **Technical Specifications**:  
  * Implement an ephemeral disk decompression strategy: process only one daily archive (`.zip`) at a time inside isolated `/tmp/aegis_dma_*` directories, enforcing teardown inside `finally` blocks.  
  * Implement heuristic header and delimiter dialect detection to handle all historical DMA variations:  
    1. Modern 26-column comma-delimited layout.  
    2. Legacy 22-column comma-delimited layout.  
    3. Unlabeled semicolon-delimited layout utilizing European comma decimal notation (`45,123`).  
  * Stream processing pipeline using DuckDB 2.0 primitives (`SET memory_limit='6GB'; SET preserve_insertion_order=false;`) outputting directly to Hive-partitioned Parquet (`data/processed/ais/year=YYYY/month=MM/day=DD/part.parquet`).  
  * Apply cleaning logic: discard invalid MMSI entries (`mmsi == 0` or length \!= 9), deduplicate identical `(timestamp, mmsi)` observations, constrain points within Baltic Sea bounding coordinates (Lat 53.5°N to 66.0°N, Lon 7.5°E to 30.5°E), compute Haversine delta speeds between consecutive chronological pings per vessel, and flag `is_kinematic_spoof = True` when implied speed exceeds 40 knots.  
  * Run strict runtime Pandera schema validation (`AISPingSchema`) across every transformed partition chunk before finalizing writes to storage.  
  * Construct an asynchronous `httpx` ingestion loop for live Fintraffic Digitraffic Marine AIS telemetry, utilizing custom identification headers, jittered exponential retry curves, and automated snapshot serialization.  
* **Definition of Done**: 14 days of raw compressed DMA archives are fully ingested and transformed with process resident memory (RSS) remaining strictly \< 6.5 GB. Comprehensive `pytest` coverage passes across all three dialects, kinematic anomaly detection, and schema compliance. Clean execution of `poe check` with zero linting or type violations.

```
Act as a staff Python data engineer working in our existing Phase 0 uv workspace (basedpyright strict all, ruff ALL, pytest >= 80% coverage, DuckDB 2.0, Polars 2.1, Pandera, Pydantic v2). Implement Phase 1 of Aegis-Baltic in packages/core and packages/ingest.

1. In packages/core/src/core/schemas.py, define a Pydantic v2 config model (BalticBounds) and a Pandera DataFrameModel (AISPingSchema) for normalized AIS records (timestamp_utc, mmsi, imo, lat, lon, sog, cog, heading, nav_status, ship_type, is_kinematic_spoof).
2. In packages/ingest/src/ingest/dma.py, build a bounded-memory DMA historical AIS ingester that: extracts one .zip at a time to a temp directory and cleans it up in a finally block; auto-detects all 3 historical DMA CSV dialects (22-col comma, headerless semicolon with decimal commas, 26-col comma); streams normalization via our DuckDB 2.0 helper (memory_limit='6GB', preserve_insertion_order=false); drops mmsi == 0, deduplicates (timestamp_utc, mmsi), clips to Baltic bounds (53.5–66.0 N, 7.5–30.5 E), flags consecutive-ping haversine implied speed > 40 knots as is_kinematic_spoof; validates against AISPingSchema; and writes Hive-partitioned Parquet (year=YYYY/month=MM/day=DD).
3. In packages/ingest/src/ingest/digitraffic.py, build an async httpx client for Fintraffic Digitraffic Marine AIS sending the configured Digitraffic-User header and mapping live locations to AISPingSchema.
4. Add comprehensive pytest unit tests in packages/ingest/tests/test_dma.py using small synthetic CSV fixtures covering all 3 dialects, deduplication, bounding-box clipping, and 40-knot spoof detection, plus mocked Digitraffic responses.
```

## **Phase 2: Subsea Infrastructure, OpenSanctions Maritime & GLEIF Corporate Ownership Graph**

* **Objective**: Construct accurate spatial risk corridors around critical Baltic underwater infrastructure and generate a validated, 2-hop corporate ownership graph linking vessels to beneficial entities with strict compliance controls.  
* **Target Modules**: `packages/ingest/src/ingest/emodnet.py`, `packages/ingest/src/ingest/sanctions.py`, `packages/ingest/src/ingest/gleif.py`, `packages/ingest/tests/test_sanctions_gleif.py`.  
* **Technical Specifications**:  
  * Ingest EMODnet submarine cables and pipelines into GeoParquet (`data/processed/infrastructure/cables.parquet`). Project raw coordinates to metric coordinate reference system (EPSG:3035 \- ETRS89-extended / LAEA Europe) to generate exact **2-nautical-mile (3,704 m) corridor buffer polygons** encompassing strategic chokepoints (Bornholm Basin, Gotland Deep, Gulf of Finland, Skagen passage, Fehmarn Belt), subsequently reprojecting output geometries back to EPSG:4326.  
  * Wrap OpenSanctions Maritime ingestion within a decoupled `SanctionsProvider` protocol. Match vessel telemetry primarily via immutable 7-digit IMO numbers, employing MMSI identification as a secondary, confidence-tagged fallback. Compute historical flag-volatility metrics (identifying vessels with \>= 2 flag state transitions within observed operations).  
  * Build an asynchronous, rate-limited GLEIF LEI graph traversal client querying corporate hierarchy endpoints (`/fuzzycompletions`, `/direct-parent-relationship`, `/ultimate-parent`, `/direct-children`), persisting relationships up to 2 hops away within local DuckDB tables.  
  * Implement GLEIF's **7-field validation gate** before committing any corporate relationship: verify `registration.status == "ISSUED"`, validate `nextRenewalDate` is unexpired, verify `corroborationLevel == "FULLY_CORROBORATED"`, validate legal establishment via `validatedAs`, assert `entity.status == "ACTIVE"`, verify conformance through `conformityFlag == "CONFORMING"`, and resolve `successorEntity` references.  
  * Guarantee strict compliance with the Danish PSI Act: sanitize and eliminate any personal, natural-person identifying data not published within official public international sanctions lists.  
* **Definition of Done**: EMODnet infrastructure layers and 2-nautical-mile buffer geometries are compiled into valid GeoParquet. OpenSanctions and GLEIF components build a validated DuckDB corporate graph applying all 7 validation rules. Full test coverage validates IMO matching, flag-frequency detection, and rejection of lapsed LEI records.

```
Using our existing uv workspace conventions (basedpyright strict all, ruff ALL, pytest), implement Phase 2 of Aegis-Baltic in packages/ingest.

1. In packages/ingest/src/ingest/emodnet.py, load EMODnet submarine telecom cables, power cables, and pipelines (GeoJSON/Shapefile via shapely/pyproj), project to EPSG:3035 to generate exact 2-nautical-mile (3,704 m) corridor buffer polygons, reproject to EPSG:4326, and export both raw geometries and buffers to GeoParquet.
2. In packages/ingest/src/ingest/sanctions.py, define a SanctionsProvider Protocol and an OpenSanctionsMaritimeLoader parsing entities.ftm.json and targets.simple.csv. Index primarily on 7-digit IMO (with MMSI secondary fallback tagged with match confidence), compute past_flags_count, and extract owning/operating company names.
3. In packages/ingest/src/ingest/gleif.py, build an async httpx GLEIF LEI client backed by a local DuckDB cache table resolving owning/operating companies up to 2 hops (/fuzzycompletions, /direct-parent-relationship, /ultimate-parent). Enforce all 7 GLEIF quality checks (registration.status == "ISSUED", nextRenewalDate, corroborationLevel == "FULLY_CORROBORATED", validatedAs, entity.status == "ACTIVE", conformityFlag == "CONFORMING", successorEntity) and record rejection reasons cleanly.
4. Write unit tests in packages/ingest/tests/test_sanctions_gleif.py with mocked GLEIF JSON payloads verifying that lapsed/non-conforming LEIs are rejected while valid 2-hop parent links are accepted, and that EMODnet buffer geometry generation preserves valid WGS84 polygons.
```

## **Phase 3: TrAISformer Trajectory Model & Geospatial A Contrario NFA Detector**

* **Objective**: Train a lightweight multimodal four-hot trajectory Transformer utilizing PyTorch MPS on Apple Silicon, and layer a spatially calibrated GeoTrackNet-style *a contrario* Number of False Alarms (NFA) detector on top.  
* **Target Modules**: `packages/ml/src/ml/tracks.py`, `packages/ml/src/ml/traisformer.py`, `packages/ml/src/ml/nfa.py`, `packages/ml/tests/test_traisformer_nfa.py`.  
* **Technical Specifications**:  
  * **Track Assembly**: Ingest partitioned AIS Parquet lazily via Polars 2.1. Partition continuous vessel tracks along temporal gaps exceeding 4 hours. Linearly resample positional and speed attributes (`lat`, `lon`, `sog`) to regular 10-minute steps while applying circular angular interpolation to course over ground (`cog`).  
  * **Four-Hot Tokenization**: Discretize kinematic continuous inputs across fixed Baltic spatial and operational ranges into uniform discrete bins (250 bins for latitude, 300 bins for longitude, 30 bins for SOG, and 72 bins for COG). Map every tracking interval into four concurrent discrete categorical tokens.  
  * **TrAISformer Architecture**: Implement a causal Transformer decoder (4 layers, 8 attention heads, embedding dimension \$d\_{\\text{model}} \= 256\$, dropout 0.1, \~5M trainable parameters). Concatenate positional and kinematic bin embeddings, routing outputs to four independent linear prediction heads trained via summed cross-entropy loss on M4 MPS. Protect backward execution using an explicit finite-loss guard (`torch.isfinite(loss).all()`).  
  * **Geospatial A Contrario NFA Scoring**: Index points to Uber H3 resolution-6 spatial hexagonal partitions. Establish baseline empirical log-likelihood distributions \$p^{(C\_i)}\$ for every cell \$C\_i\$ from model inferences across a held-out calibration split. Mark a track point anomalous if its model likelihood drops into the lower \$p\$-quantile (\$p \= 0.05\$) of its cell. For any trajectory segment spanning \$n\$ intervals with \$k\$ anomalous points, calculate the tail probability under a Binomial distribution:  
    \$\$\\text{NFA}(n, k, p) \= N\_{\\text{tests}} \\sum\_{j=k}^{n} \\binom{n}{j} p^j (1 \- p)^{n \- j}\$\$  
    Trigger alert notifications on track segments where \$\\text{NFA} \< \\varepsilon\$ (defaulting to \$\\varepsilon \= 10^{-2}\$).  
* **Definition of Done**: Trajectory Transformer completes training runs over 14 days of Baltic tracks on Apple Silicon MPS using \< 4 GB RAM without numerical instability. Validation MAE on held-out 10-hour track forecasts achieves \< 10 nautical miles. The NFA pipeline reliably isolates synthetic spatial anomalies from standard transit flows.

```
Using our workspace conventions (basedpyright strict all, ruff ALL, PyTorch 2.15 MPS with our packages/core device selector and finite-loss guard), implement Phase 3 of Aegis-Baltic in packages/ml.

1. In packages/ml/src/ml/tracks.py, build a Polars 2.1 lazy track builder that splits AIS pings per MMSI on time gaps > 4 hours, resamples to 10-minute intervals (handling circular COG wrapping), and discretizes [lat, lon, sog, cog] into four-hot bin indices via a serializable FourHotTokenizer.
2. In packages/ml/src/ml/traisformer.py, implement a 4-layer causal Transformer (d_model=256, 8 heads, PyTorch nn.TransformerEncoder with causal mask) that embeds the four discrete indices, concatenates them, predicts next-step logits for all four heads, and trains with multi-head cross-entropy loss. Include a training loop using M4 MPS, cosine LR schedule, gradient clipping, checkpoint saving, and per-step torch.isfinite(loss).all() verification.
3. In packages/ml/src/ml/nfa.py, implement the GeoTrackNet-style geospatial a contrario detector: map points to H3 resolution-6 cells, fit per-cell empirical log-likelihood quantiles on a calibration split (with fallback to global quantiles for sparse cells), compute exact log-space Binomial tail NFA(n, k, p) scores over sliding/contiguous track segments using scipy.stats.binom.sf, and emit typed AnomalousSegment Pydantic objects.
4. Add fast synthetic-track unit tests in packages/ml/tests/test_traisformer_nfa.py testing tokenizer round-trips, MPS/CPU forward+backward pass finiteness, and NFA mathematical exactness.
```

## **Phase 4: Event-Driven Sentinel-1 SAR Dark-Vessel Matcher & Composite Risk Fusion**

* **Objective**: Implement heuristics for anchor-dragging, subsea loitering, and ship-to-ship rendezvous; integrate an automated Copernicus Sentinel-1 SAR dark-vessel extraction pipeline governed by strict budget limits; and combine these signals into an explainable 0–100 risk score.  
* **Target Modules**: `packages/ml/src/ml/behaviors.py`, `packages/ingest/src/ingest/cdse_sar.py`, `packages/ml/src/ml/sar_cfar.py`, `packages/ml/src/ml/risk_fusion.py`, `packages/ml/tests/test_sar_risk.py`.  
* **Technical Specifications**:  
  * **Behavioral Heuristics Engine**:  
    * *Cable Anchor-Dragging/Loitering*: Detect vessels within EMODnet 2-nm infrastructure buffers traveling at 0.5–4.0 knots exhibiting persistent angular divergence between course and heading (\$\|\\text{COG} \- \\text{Heading}\| \> 15^\\circ\$) or rapid velocity decreases (\> 40% deceleration over a 20-minute window).  
    * *Ship-to-Ship (STS) Rendezvous Graph*: Detect vessel pairs operating outside port boundaries maintaining distances \< 500 m with speeds \< 3 knots continuously for \> 2 hours.  
    * *AIS Blackout Detection*: Flag missing transponder intervals exceeding 2 hours when positioned inside high-coverage H3 cells near critical pipelines, cables, or chokepoint straits.  
  * **Quota-Governed CDSE SAR Retrieval**: Manage OAuth2 authentication against the Copernicus Data Space API. Maintain a persistent DuckDB transaction ledger (`sar_quota_ledger`) recording request allocations against a monthly ceiling (`CDSE_MONTHLY_PU_LIMIT = 8000`). Restrict Sentinel-1 IW GRD radar chip queries to alerts triggered by cable-proximity AIS blackouts, top-decile NFA anomalies, or scheduled sweeps.  
  * **2D Adaptive Clutter CFAR & Hungarian Association**: Mask land geometries using high-resolution coastal polygon masks. Execute an adaptive 2D Cell-Averaging / Greatest-Of Constant False Alarm Rate (CFAR) algorithm across VV+VH backscatter channels to segment bright marine targets. Group contiguous pixels to calculate target centroids and estimate hull dimensions. Extrapolate active AIS tracks linearly to the radar capture epoch (incorporating Doppler shift corrections) and solve the bipartite association problem using the Hungarian algorithm (`scipy.optimize.linear_sum_assignment`) with a 500 m gating cutoff. Mark unassigned radar returns as `DarkVesselCandidate` entries.  
  * **Composite Multi-Source Risk Engine**: Synthesize indicators into a calibrated 0–100 integer score:  
    * Trajectory NFA Anomaly Score (30% weight)  
    * Physical Behavioral Violations: Anchor-drag / STS / Blackouts (25% weight)  
    * Correlation with Unmatched SAR Radar Detections (25% weight)  
    * Sanctions Exposure & Ownership Obfuscation: 2-hop graph distance & flag volatility (20% weight)  
      Retain full structural provenance links (`RiskEvidenceItem`) for each contributing factor.  
* **Definition of Done**: Quota controls prevent API calls beyond the configured limit. The CFAR and Hungarian association routines separate matched from uncoordinated targets on synthetic radar tests. The risk aggregation pipeline generates explainable, validated score profiles across all active entities.

```
Implement Phase 4 of Aegis-Baltic across packages/ingest and packages/ml following our strict uv workspace standards.

1. In packages/ml/src/ml/behaviors.py, implement vectorized Polars/Shapely detectors for: (a) cable-corridor anchor-drag (inside 2-nm EMODnet buffer, SOG 0.5–4.0 kn, circular |COG - Heading| > 15 deg or sudden deceleration), (b) open-water STS rendezvous (pairs < 500 m apart, SOG < 3 kn, > 2 hours), and (c) suspicious AIS blackouts (> 2 hours in high-coverage H3 cells).
2. In packages/ingest/src/ingest/cdse_sar.py, implement an async OAuth2 Copernicus CDSE Sentinel-1 IW GRD cutout fetcher backed by a persistent DuckDB sar_quota_ledger table that strictly enforces CDSE_MONTHLY_PU_LIMIT and raises QuotaBudgetExceededError before making any request that would exceed the cap.
3. In packages/ml/src/ml/sar_cfar.py, implement a 2D adaptive sea-clutter CFAR detector on NumPy/rasterio VV/VH backscatter arrays with land masking, connected-component target centroiding, linear AIS propagation to the SAR acquisition timestamp, and scipy.optimize.linear_sum_assignment matching to identify unmatched DarkVesselCandidate targets.
4. In packages/ml/src/ml/risk_fusion.py, build the composite 0–100 risk scorer combining NFA, behavioral flags, SAR dark-vessel hits, and OpenSanctions/GLEIF exposure with structured RiskEvidenceItem provenance.
5. Add unit tests in packages/ml/tests/test_sar_risk.py verifying quota enforcement, synthetic speckled SAR CFAR detection + Hungarian matching, and composite risk provenance.
```

## **Phase 5: FastAPI Backend, Static Showcase Exporter & Next.js MapLibre/deck.gl Command UI**

* **Objective**: Expose contract-first typed APIs, export a static Baltic showcase (\< 50 MB) for zero-cost Vercel deployment, and implement the WebGL maritime intelligence dashboard.  
* **Target Modules**: `apps/api/src/api/routers/{vessels,alerts,cables,sar,ownership}.py`, `packages/ml/src/ml/exporter.py`, `apps/web/components/maritime-map/`, `apps/web/components/vessel-dossier/`, `apps/web/lib/data-source.ts`.  
* **Technical Specifications**:  
  * **Contract-First FastAPI Endpoints**: Implement fully typed routes (`/vessels`, `/tracks/{mmsi}`, `/alerts`, `/cables`, `/sar/{event_id}`, `/ownership/{imo}`) backed by Pydantic models. Export `openapi.json` offline and generate a client SDK in `apps/web/lib/api-client/` using `@hey-api/openapi-ts`.  
  * **Static Showcase Exporter**: Bundle curated incident slices into `apps/web/public/data/` under a strict 50 MB total footprint: `tracks.parquet`, `alerts.parquet`, `cables.parquet`, `ownership.json`, and optimized, georeferenced Sentinel-1 SAR PNG chips.  
  * **Dual-Mode Data Client**: If `NEXT_PUBLIC_API_URL` is omitted, query `public/data/*.parquet` using an in-browser DuckDB-WASM Web Worker (enforcing 2 GiB memory and 500k feature safety bounds). When defined, route queries through the generated API client.  
  * **WebGL Mapping Dashboard**: Integrate MapLibre GL JS with deck.gl layers:  
    * `TripsLayer`: Visualizes temporal vessel trajectories.  
    * `PathLayer`: Renders EMODnet subsea infrastructure and 2-nm safety corridors.  
    * `BitmapLayer`: Overlays Sentinel-1 SAR amplitude chips.  
    * `ScatterplotLayer`: Highlights dark vessel candidates and STS encounter nodes.  
      Wrap the mapping viewport using `next/dynamic(..., { ssr: false })` to avoid SSR hydration mismatches.  
  * **Interactive Analysis & Attribution**: Include temporal playback controls, risk-severity filtering, and a collapsible **Vessel Intelligence Drawer** displaying NFA likelihood curves, SAR detection overlays, and multi-hop corporate trees. Display required CC BY 4.0 attributions in the footer for **Fintraffic / digitraffic.fi** and **EMODnet Human Activities / Cogea Srl**.  
* **Definition of Done**: Frontend builds without TypeScript errors (`pnpm --dir apps/web build`). Static deployment runs on Vercel Free Tier using DuckDB-WASM without a live backend. Playwright tests verify map rendering, alert filtering, and drawer interaction.

```
Implement Phase 5 of Aegis-Baltic across apps/api, packages/ml/src/ml/exporter.py, and apps/web (Next.js App Router, TypeScript strict, Tailwind v4, Vitest, Playwright).

1. In apps/api/src/api/routers/, implement typed FastAPI routers for /vessels, /tracks/{mmsi}, /alerts, /cables, /sar/{event_id}, and /ownership/{imo} backed by DuckDB queries over our processed Parquet/JSON artifacts. Export openapi.json offline and regenerate apps/web/lib/api-client/ with @hey-api/openapi-ts.
2. In packages/ml/src/ml/exporter.py, build an exporter producing a < 50 MB curated static bundle in apps/web/public/data/ (Parquet tracks/alerts/cables, ownership JSON, and georeferenced SAR PNG cutouts).
3. In apps/web/lib/data-source.ts, implement a unified typed data provider that defaults to querying public/data/*.parquet via our DuckDB-WASM Web Worker and switches to the generated FastAPI client when NEXT_PUBLIC_API_URL is defined.
4. In apps/web/components/maritime-map/, build an interleaved MapLibre GL JS + deck.gl WebGL component (TripsLayer, PathLayer, BitmapLayer, ScatterplotLayer) wrapped in next/dynamic(..., { ssr: false }), paired with a time scrubber, risk-tier filter, clickable Vessel Intelligence Drawer (NFA timeline, SAR chip preview, 2-hop ownership tree), and required CC BY 4.0 attribution footers for Fintraffic Digitraffic and EMODnet/Cogea Srl.
5. Add Vitest unit tests for the dual-mode data provider and a Playwright E2E test verifying the dashboard renders and opens a vessel dossier.
```

## **Phase 6: 3-Tier Benchmarking, Adversarial Stress Test & Academic Packaging**

* **Objective**: Evaluate model performance across baseline comparisons, ablation experiments, external shadow-fleet cross-validation, and adversarial drift testing, supported by clear technical documentation.  
* **Target Modules**: `packages/ml/src/ml/benchmark.py`, `packages/ml/src/ml/adversarial.py`, `docs/EVALUATION.md`, `README.md`.  
* **Technical Specifications**:  
  * **Three-Tier Evaluation Suite**: Benchmark detection models against identical held-out DMA Baltic trajectory sets:  
    * *Tier 1*: Kinematic thresholds combined with static H3 spatial density baselines.  
    * *Tier 2*: Isolation Forest and gradient-boosted trees (LightGBM) trained on rolling track kinematics.  
    * *Tier 3*: Four-hot TrAISformer architecture paired with geospatial *a contrario* NFA scoring.  
  * **Operational Performance Metrics**: Measure trajectory displacement error (MAE in nautical miles) across 1-hour, 4-hour, and 10-hour forecast horizons (targeting \< 10 nm at 10 hours). Evaluate synthetic anomaly injections (simulating 3-hour transponder blackouts and low-speed cable loitering) using PR-AUC, F1 scores, and Brier calibration curves rather than unweighted accuracy.  
  * **External Ground-Truth Cross-Validation**: Evaluate detected entities against the Greenpeace Germany Skagen benchmark (`20251002_skagen_passings_shadow_fleet.csv` and false-flags list), measuring detection recall over confirmed shadow-fleet transits.  
  * **Adversarial Telemetry Robustness**: Inject bounded coordinate and speed perturbations (gradual GPS drift from 200 m to 2 km) over a 24-hour test period to quantify performance degradation across each model tier.  
  * **Technical Documentation**: Produce an evaluation document (`docs/EVALUATION.md`) outlining operational constraints, Apple Silicon M4 throughput figures, ablation outcomes, and known error profiles (e.g., false positives from inshore fishing fleets or SAR azimuth ambiguities in high seas).  
* **Definition of Done**: Automated benchmarks run via `uv run poe benchmark`, generating reproducible metrics summaries. All continuous integration tests pass, and the public Vercel demonstration is active.

```
Implement Phase 6 of Aegis-Baltic in packages/ml/src/ml/benchmark.py, packages/ml/src/ml/adversarial.py, and docs/EVALUATION.md.

1. In benchmark.py, implement a reproducible 3-tier evaluation harness comparing: (1) Kinematic + H3 coverage rules, (2) Isolation Forest + LightGBM on track features, and (3) TrAISformer + Geospatial NFA. Compute 1h/4h/10h trajectory prediction MAE (nautical miles), PR-AUC and calibration metrics on synthetic 3-hour blackout and cable-loitering injections, and cross-validation overlap against the Greenpeace Skagen shadow-fleet CSVs. Output a structured JSON report and Markdown summary table.
2. In adversarial.py, implement a bounded AIS telemetry perturbation stress test injecting subtle progressive coordinate/speed drift and reporting PR-AUC degradation across all 3 tiers.
3. Add a poe benchmark task in pyproject.toml and generate a template docs/EVALUATION.md detailing methodology, M4 16 GB DuckDB/MPS memory benchmarks, ablation tables, and explicit failure-mode analysis (fishing-fleet false alarms, SAR sea-clutter limits).
```

# **5\. Final Portfolio & Hosting Checklist**

* Deploy the Next.js frontend to the Vercel Free Tier using static DuckDB-WASM mode, and verify the production deployment link in the primary `README.md`.  
* Ensure visible CC BY 4.0 data attribution in the application footer for both Fintraffic Digitraffic (`Source: Fintraffic / digitraffic.fi, license CC 4.0 BY`) and EMODnet (`Source: EMODnet Human Activities, Cogea Srl`).  
* Include non-commercial data notices for OpenSanctions bulk files and reference the Danish PSI Act privacy protections within the project documentation.  
* Provide an architectural summary detailing Baltic dark-vessel detection with DuckDB, TrAISformer, and Sentinel-1 SAR integration, cross-referencing live benchmarks and demonstration scenarios.

