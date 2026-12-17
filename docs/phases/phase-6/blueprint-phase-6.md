Phase 6: 3-Tier Benchmarking, Adversarial Stress Test & Academic Packaging
Objective: Evaluate model performance across baseline comparisons, ablation experiments, external shadow-fleet cross-validation, and adversarial drift testing, supported by clear technical documentation.
Target Modules: packages/ml/src/ml/benchmark.py, packages/ml/src/ml/adversarial.py, docs/EVALUATION.md, README.md.
Technical Specifications:
Three-Tier Evaluation Suite: Benchmark detection models against identical held-out DMA Baltic trajectory sets:
Tier 1: Kinematic thresholds combined with static H3 spatial density baselines.
Tier 2: Isolation Forest and gradient-boosted trees (LightGBM) trained on rolling track kinematics.
Tier 3: Four-hot TrAISformer architecture paired with geospatial a contrario NFA scoring.
Operational Performance Metrics: Measure trajectory displacement error (MAE in nautical miles) across 1-hour, 4-hour, and 10-hour forecast horizons (targeting < 10 nm at 10 hours). Evaluate synthetic anomaly injections (simulating 3-hour transponder blackouts and low-speed cable loitering) using PR-AUC, F1 scores, and Brier calibration curves rather than unweighted accuracy.
External Ground-Truth Cross-Validation: Evaluate detected entities against the Greenpeace Germany Skagen benchmark (20251002_skagen_passings_shadow_fleet.csv and false-flags list), measuring detection recall over confirmed shadow-fleet transits.
Adversarial Telemetry Robustness: Inject bounded coordinate and speed perturbations (gradual GPS drift from 200 m to 2 km) over a 24-hour test period to quantify performance degradation across each model tier.
Technical Documentation: Produce an evaluation document (docs/EVALUATION.md) outlining operational constraints, Apple Silicon M4 throughput figures, ablation outcomes, and known error profiles (e.g., false positives from inshore fishing fleets or SAR azimuth ambiguities in high seas).
Definition of Done: Automated benchmarks run via uv run poe benchmark, generating reproducible metrics summaries. All continuous integration tests pass, and the public Vercel demonstration is active.
