Phase 4: Event-Driven Sentinel-1 SAR Dark-Vessel Matcher & Composite Risk Fusion
Objective: Implement heuristics for anchor-dragging, subsea loitering, and ship-to-ship rendezvous; integrate an automated Copernicus Sentinel-1 SAR dark-vessel extraction pipeline governed by strict budget limits; and combine these signals into an explainable 0–100 risk score.
Target Modules: packages/ml/src/ml/behaviors.py, packages/ingest/src/ingest/cdse_sar.py, packages/ml/src/ml/sar_cfar.py, packages/ml/src/ml/risk_fusion.py, packages/ml/tests/test_sar_risk.py.
Technical Specifications:
Behavioral Heuristics Engine:
Cable Anchor-Dragging/Loitering: Detect vessels within EMODnet 2-nm infrastructure buffers traveling at 0.5–4.0 knots exhibiting persistent angular divergence between course and heading ($|\text{COG} - \text{Heading}| > 15^\circ$) or rapid velocity decreases (> 40% deceleration over a 20-minute window).
Ship-to-Ship (STS) Rendezvous Graph: Detect vessel pairs operating outside port boundaries maintaining distances < 500 m with speeds < 3 knots continuously for > 2 hours.
AIS Blackout Detection: Flag missing transponder intervals exceeding 2 hours when positioned inside high-coverage H3 cells near critical pipelines, cables, or chokepoint straits.
Quota-Governed CDSE SAR Retrieval: Manage OAuth2 authentication against the Copernicus Data Space API. Maintain a persistent DuckDB transaction ledger (sar_quota_ledger) recording request allocations against a monthly ceiling (CDSE_MONTHLY_PU_LIMIT = 8000). Restrict Sentinel-1 IW GRD radar chip queries to alerts triggered by cable-proximity AIS blackouts, top-decile NFA anomalies, or scheduled sweeps.
2D Adaptive Clutter CFAR & Hungarian Association: Mask land geometries using high-resolution coastal polygon masks. Execute an adaptive 2D Cell-Averaging / Greatest-Of Constant False Alarm Rate (CFAR) algorithm across VV+VH backscatter channels to segment bright marine targets. Group contiguous pixels to calculate target centroids and estimate hull dimensions. Extrapolate active AIS tracks linearly to the radar capture epoch (incorporating Doppler shift corrections) and solve the bipartite association problem using the Hungarian algorithm (scipy.optimize.linear_sum_assignment) with a 500 m gating cutoff. Mark unassigned radar returns as DarkVesselCandidate entries.
Composite Multi-Source Risk Engine: Synthesize indicators into a calibrated 0–100 integer score:
Trajectory NFA Anomaly Score (30% weight)
Physical Behavioral Violations: Anchor-drag / STS / Blackouts (25% weight)
Correlation with Unmatched SAR Radar Detections (25% weight)
Sanctions Exposure & Ownership Obfuscation: 2-hop graph distance & flag volatility (20% weight)
Retain full structural provenance links (RiskEvidenceItem) for each contributing factor.
Definition of Done: Quota controls prevent API calls beyond the configured limit. The CFAR and Hungarian association routines separate matched from uncoordinated targets on synthetic radar tests. The risk aggregation pipeline generates explainable, validated score profiles across all active entities.
