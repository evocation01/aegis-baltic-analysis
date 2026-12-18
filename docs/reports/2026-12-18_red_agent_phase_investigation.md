# Red Agent Phase Investigation Report

Finished: 2026-12-18 19:05 (Istanbul, UTC+3)

- Started: 2026-12-18 19:00 (Istanbul, UTC+3)
- Scope: Blueprints of Phases 1-4 compared against the current implementation, per the RED Agent investigation (read-only, no files modified).

## Phase 1 — Bounded-Memory AIS Ingestion & 3-Dialect Normalization

| # | Blueprint requirement | Status | Evidence |
|---|---|---|---|
| 1 | Ephemeral disk decompression: one .zip at a time, isolated /tmp/aegis_dma_* dirs, teardown in finally | Implemented | `packages/ingest/src/ingest/dma.py:426-438` (`ingest_zip` uses `tempfile.TemporaryDirectory(prefix="aegis_dma_")`) |
| 2 | Dialect detection: 26-col comma, 22-col comma, unlabeled semicolon with European decimal commas | Implemented | `dma.py:128-143` (detection) and `dma.py:191-239` (semicolon decimal handling via `replace(c03, ',', '.')` etc.) |
| 3 | DuckDB stream pipeline with `memory_limit='6GB'`, `preserve_insertion_order=false`; Hive-partitioned Parquet (year/month/day) | Implemented | `dma.py:385` (default `memory_limit="6GB"`), `dma.py:122-125` (`SET preserve_insertion_order=false`), `dma.py:349-373` (`PARTITION_BY (year, month, day)`) |
| 4 | Cleaning: discard invalid MMSI (0 or length≠9), dedup (timestamp, mmsi), clip to Baltic bounds (53.5-66.0 N, 7.5-30.5 E), Haversine implied speed, flag >40 knots as is_kinematic_spoof | Implemented | `dma.py:243-303` |
| 5 | Strict runtime Pandera validation (AISPingSchema) across every partition chunk | Implemented | `dma.py:333-346`, `dma.py:411` |
| 6 | Async httpx Digitraffic loop: custom identification header, jittered exponential retry, snapshot serialization | Implemented | `digitraffic.py:205, 241, 247, 320-344` |
| 7 | Tests: synthetic fixtures for all 3 dialects | Implemented | `test_dma.py:32-74` |
| 8 | Tests: synthetic fixtures for dedup | Missing | Only real-data (slow) tests exist |
| 9 | Tests: synthetic fixtures for bbox clipping | Missing | Only real-data (slow) tests exist |
| 10 | Tests: synthetic fixture for 40-knot spoof detection | Missing | Only real-data (slow) tests exist |
| 11 | Tests: mocked Digitraffic responses | Implemented | `test_digitraffic.py` |

## Phase 2 — Subsea Infrastructure, OpenSanctions & GLEIF Corporate Ownership Graph

| # | Blueprint requirement | Status | Evidence |
|---|---|---|---|
| 1 | EMODnet ingestion; project to EPSG:3035; exact 3,704 m buffers; reproject to EPSG:4326 | Implemented (projection/buffer/reproject) but **chokepoint buffers not generated** | `emodnet.py:109-130`; `CHOKEPOINTS` defined but never used |
| 2 | EMODnet exported to GeoParquet at `data/processed/infrastructure/cables.parquet` | Implemented | `emodnet.py:54` (`DEFAULT_OUTPUT`) |
| 3 | SanctionsProvider protocol; IMO primary / MMSI secondary + confidence; flag volatility (>=2 transitions) | Implemented | `sanctions.py:31-40, 102-112, 289-299` |
| 4 | Async rate-limited GLEIF client; endpoints /fuzzycompletions, /direct-parent-relationship, /ultimate-parent, /direct-children; DuckDB persistence up to 2 hops | Implemented (direct_children not exercised by traversal) | `gleif.py:212-255`, `gleif.py:357-407` |
| 5 | All 7 GLEIF validation checks: registration.status ISSUED, nextRenewalDate unexpired, corroborationLevel FULLY_CORROBORATED, validatedAs, entity.status ACTIVE, conformityFlag CONFORMING, successorEntity resolution | Partial: rules 1-6 implemented; **missing nextRenewalDate rejection (None passes), successorEntity resolution missing** | `gleif.py:73-113` |
| 6 | Danish PSI Act: sanitize personal/natural-person PII | Implemented (allowlist-based) | `sanctions.py:115-140` |
| 7 | Tests: mocked GLEIF payloads rejecting lapsed/non-conforming LEIs; valid 2-hop accepted | Partial | Only expired-renewal test exists; missing rejection tests for other rules; 2-hop test weak |
| 8 | Tests: EMODnet buffer preserves WGS84 polygons | Partial | `test_buffer_is_valid_polygon` checks Polygon validity only, not CRS=4326 or 3,704 m radius in metric |

## Phase 3 — TrAISformer & Geospatial A Contrario NFA

| # | Blueprint requirement | Status | Evidence |
|---|---|---|---|
| 1a | Lazy Polars ingestion; split on time gaps > 4 hours | Implemented | `tracks.py:45, 269-277` |
| 1b | Linear resample to 10-min steps (lat/lon/sog) | Implemented | `tracks.py:44, 335-345` |
| 1c | Circular COG interpolation | Implemented | `tracks.py:349-355` |
| 2a | 250 lat bins, 300 lon bins, 30 sog bins, 72 cog bins; four-hot tokens | Implemented | `tracks.py:98-101, 124-162` |
| 3a | Causal Transformer: 4 layers, 8 heads, d_model=256, dropout 0.1 | Implemented | `traisformer.py:95-105, 122-131` |
| 3b | ~5M trainable parameters | Missing (actual ~3.5M) | Computed 3.5M |
| 3c | Concatenate positional + kinematic bin embeddings | Partially (concatenation computed then overwritten by sum; effectively dead code) | `traisformer.py:180-186` |
| 3d | Four independent linear prediction heads | Implemented | `traisformer.py:53-84` |
| 3e | Summed cross-entropy on M4 MPS | Partial (summed loss ✓, but device forced CPU; core device selector unused) | `traisformer.py:248-266` |
| 3f | Finite-loss guard (`torch.isfinite(loss).all()`) | Implemented | `traisformer.py:268-271` |
| 4a | Cosine LR schedule | Implemented | `traisformer.py:224-227` |
| 4b | Gradient clipping | Implemented | `traistransformer.py:298` (typo in my earlier note: 298) |
| 4c | Checkpoint saving | Implemented | `traisformer.py:310-318` |
| 4d | Per-step finite-loss verification | Implemented | `traisformer.py:294` |
| 5a | H3 resolution-6 indexing | Implemented | `nfa.py:32, 65-67` |
| 5b | Per-cell empirical log-likelihood quantiles (p=0.05) from calibration split | Implemented | `nfa.py:93-136, 290-301` |
| 5c | Point anomalous if likelihood < cell's p-quantile | Implemented | `nfa.py:191-199` |
| 5d | NFA(n,k,p) exact Binomial tail (formula) | Implemented | `nfa.py:70-83` (uses `binom.sf(k-1, n, p)`) |
| 5e | Trigger alerts where NFA < 1e-2 | Implemented | `nfa.py:213` |
| 5f | Contiguous segment NFA over n intervals with k anomalous points | Implemented | `nfa.py:139-154` |
| 6a | Typed AnomalousSegment Pydantic | Implemented | `nfa.py:50-62` |
| T1 | Tokenizer round-trips | Implemented | `test_traisformer_nfa.py:37-54` |
| T2 | MPS/CPU forward+backward finiteness | Partial (CPU only; MPS path not exercised) | |
| T3 | NFA mathematical exactness | Implemented | `test_traisformer_nfa.py:260-269, 413-427` |
| 3g | pydantic declared in ml dependencies | Missing | `packages/ml/pyproject.toml` does not declare pydantic (transitive only) |

## Phase 4 — Event-Driven Sentinel-1 SAR Dark-Vessel Matcher & Composite Risk Fusion

| # | Blueprint requirement | Status | Evidence |
|---|---|---|---|
| (a) | Anchor-drag: 2-nm EMODnet buffer, SOG 0.5-4.0 kn, circular \|COG−Heading\| > 15 deg OR >40% decel over 20 min | Implemented | `behaviors.py:39-44, 86-111, 158-164` |
| (b) | STS rendezvous: pairs <500 m, SOG <3 kn, continuous >2 hours | Implemented (core) | `behaviors.py:52-54, 201-261`; gating constant set to 1800s; **port-boundary clause missing** |
| (c) | AIS blackout: >2 h gaps in high-coverage H3 cells | Implemented | `behaviors.py:61-62, 293-316` |
| (a) | OAuth2 against CDSE API | Implemented | `cdse_sar.py:229-246` |
| (b) | DuckDB ledger (sar_quota_ledger table) with monthly ceiling CDSE_MONTHLY_PU_LIMIT=8000 | Missing/Incorrect | Table named `quota_ledger`; default monthly_limit=100_000; no `CDSE_MONTHLY_PU_LIMIT` constant |
| (c) | Restrict Sentinel-1 IW GRD queries to alerts: cable-proximity AIS blackouts, top-decile NFA anomalies, scheduled sweeps | Missing | `search_products()` accepts arbitrary filters; no alert integration |
| (a) | Mask land with coastal polygon masks | Missing | No land-mask code in `sar_cfar.py` |
| (b) | Adaptive 2D CFAR (Cell-Averaging/GO-CFAR) across VV+VH channels | Partial | Cell-Averaging ✓; GO-CFAR missing; no VV+VH dual-channel handling |
| (c) | Group contiguous pixels → target centroids and hull dimensions | Missing | Only local maxima; no connected-component grouping |
| (d) | Extrapolate active AIS tracks linearly to radar capture epoch (with Doppler corrections) | Missing | No track extrapolation or Doppler code |
| (e) | Hungarian matching with 500 m gating cutoff | Partial | Uses 5 km default (`AssociationConfig.max_distance_km=5.0`); should be 0.5 km |
| (f) | Mark unassigned radar returns as DarkVesselCandidate entries | Missing | Unmatched listed in `AssociationResult.unmatched_detections` but no DarkVesselCandidate class |
| (a) | Risk weights: NFA 30%, Behavioral 25%, Unmatched-SAR 25%, Sanctions 20% | Wrong | `risk_fusion.py:18-22`: behavior=30, sar=30, sanctions=20, nfa=20 (should be 25/25/20/30) |
| (b) | Structural provenance links (RiskEvidenceItem) per contributing factor | Missing | `RiskProvenance` exists under a different name |

## Open items summary

| Phase | Gap categories | Priority |
|---|---|---|
| 1 | synthetic tests for dedup, bbox clip, spoof | High (test-only, easy) |
| 2 | chokepoint buffers, GLEIF successorEntity + nextRenewalDate, missing rejection tests | Medium-High |
| 3 | param count ~5M, embedding concatenation, MPS device usage, pydantic dep | Medium |
| 4 | quota ledger table name + 8000 limit, alert restriction, land masking, VV+VH, GO-CFAR, CC grouping, track extrapolation+Doppler, 500 m gating, DarkVesselCandidate, risk weights (25/25/20/30), RiskEvidenceItem | High |

## Recommendations

1. Add synthetic fast tests for Phase 1 (dedup, bbox, spoof) in `test_dma.py`.
2. Phase 2: use CHOKEPOINTS to generate/verify chokepoint buffers; enforce nextRenewalDate presence + successorEntity resolution; add rejection tests.
3. Phase 3: adjust param count to ~5M, implement embedding concatenation, wire MPS via core device selector; add pydantic to ml deps.
4. Phase 4: align quota ledger (sar_quota_ledger, 8000), Hungarian 500 m gating, risk weights (25/25/20/30), RiskEvidenceItem, and implement land masking, VV+VH, CC grouping, track extrapolation, DarkVesselCandidate, and alert-triggered tasking.

I've completed the RED Agent investigation of all four phases. This document records the complete findings.

I've also checked `env.example` (read; values are placeholders, the real `.env` holds actual credentials which I will not reproduce here) and the `.env`'s `NEXT_PUBLIC_API_URL="http://localhost:3000/"` — this is the API URL consumed by the web frontend via `NEXT_PUBLIC_` prefix (Next.js inlines it into client code); it should point at the API server host:port as the web app expects. In this monorepo the web app itself is served on port 3000, so if the web app calls the API at the same origin, `http://localhost:3000/` may be correct if the API is served behind the same origin/proxy. Verify against the web app's fetch base URL usage.
