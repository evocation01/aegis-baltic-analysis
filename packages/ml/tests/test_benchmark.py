"""Tests for benchmark module."""

from __future__ import annotations

import pathlib

import numpy as np
import pytest
from ml.benchmark import (
    BenchmarkResult,
    Tier,
    _haversine_nm,
    compute_classification_metrics,
    compute_pr_auc,
    evaluate_against_skagen_benchmark,
    inject_cable_loitering,
    inject_gps_drift,
    inject_transponder_blackout,
    render_markdown_summary,
    run_full_benchmark,
    run_tier1_kinematic_baseline,
    run_tier2_isolation_forest,
    run_tier3_traisformer_nfa,
)


def test_tier_enum() -> None:
    """Test Tier enumeration values."""
    assert Tier.KINEMATIC == "kinematic"
    assert Tier.ISOLATION_FOREST == "isolation_forest"
    assert Tier.TRANSFORMER_NFA == "transformer_nfa"
    assert Tier.ALL == ["kinematic", "isolation_forest", "transformer_nfa"]


def test_benchmark_result_dataclass() -> None:
    """Test BenchmarkResult dataclass creation and defaults."""
    result = BenchmarkResult(
        tier="kinematic",
        mae_nm=10.0,
        pr_auc=None,
        f1=None,
        brier=None,
        runtime_s=1.5,
        notes="test",
    )
    assert result.tier == "kinematic"
    assert result.mae_nm == 10.0
    assert result.pr_auc is None
    assert result.metadata == {}


def test_haversine_nm_basic() -> None:
    """Test haversine distance calculation."""
    # Same point -> 0 nm
    assert (
        _haversine_nm(np.array([0.0]), np.array([0.0]), np.array([0.0]), np.array([0.0]))[0] == 0.0
    )

    # Known distance: 1 degree latitude ≈ 60 nm
    dist = _haversine_nm(np.array([0.0]), np.array([0.0]), np.array([1.0]), np.array([0.0]))[0]
    assert 59 < dist < 61


def test_tier1_kinematic_baseline() -> None:
    """Test Tier 1 kinematic baseline on synthetic trajectories."""
    np.random.seed(42)
    n = 100
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    result = run_tier1_kinematic_baseline(trajectories)

    assert isinstance(result, BenchmarkResult)
    assert result.tier == Tier.KINEMATIC
    assert result.mae_nm is not None
    assert result.mae_nm > 0
    assert result.pr_auc is None
    assert result.f1 is None
    assert result.brier is None
    assert result.runtime_s >= 0
    assert "H3 resolution" in result.notes
    assert "MAE@" in result.notes
    assert "mae_per_horizon" in result.metadata
    assert len(result.metadata["mae_per_horizon"]) == 3


def test_tier1_kinematic_baseline_custom_horizons() -> None:
    """Test Tier 1 with custom forecast horizons."""
    np.random.seed(42)
    n = 100
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    result = run_tier1_kinematic_baseline(trajectories, horizon_hours=(1, 2))

    assert len(result.metadata["mae_per_horizon"]) == 2


def test_tier1_kinematic_baseline_small_trajectories() -> None:
    """Test Tier 1 with trajectories shorter than horizon step count (line 135: `continue`)."""
    np.random.seed(42)
    # Only 5 timesteps, but horizon 10h = 60 steps at 10-min cadence
    trajectories = np.column_stack([
        np.full(5, 55.0),
        np.full(5, 10.0),
        np.full(5, 8.0),
        np.full(5, 90.0),
    ])

    result = run_tier1_kinematic_baseline(trajectories)

    assert isinstance(result, BenchmarkResult)
    assert result.tier == Tier.KINEMATIC
    # When n_timesteps <= k for all horizons, mae_nm should be None
    assert result.mae_nm is None


def test_tier2_isolation_forest_no_sklearn() -> None:
    """Test Tier 2 gracefully handles missing sklearn/lightgbm."""
    np.random.seed(42)
    n = 100
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    result = run_tier2_isolation_forest(trajectories)

    assert isinstance(result, BenchmarkResult)
    assert result.tier == Tier.ISOLATION_FOREST
    assert result.mae_nm is None
    assert result.pr_auc is None
    assert "unavailable" in result.notes.lower()


def test_tier3_traisformer_nfa() -> None:
    """Test Tier 3 TrAISformer NFA on synthetic trajectories."""
    np.random.seed(42)
    n = 200
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    result = run_tier3_traisformer_nfa(trajectories)

    assert isinstance(result, BenchmarkResult)
    assert result.tier == Tier.TRANSFORMER_NFA
    assert result.mae_nm is None
    assert "nfa_score" in result.metadata
    assert "nfa_pass" in result.metadata


def test_inject_gps_drift() -> None:
    """Test GPS drift injection."""
    np.random.seed(42)
    n = 50
    trajectories = np.column_stack([
        np.full(n, 55.0),
        np.full(n, 10.0),
        np.full(n, 10.0),
        np.full(n, 90.0),
    ])

    perturbed = inject_gps_drift(
        trajectories,
        max_degrees=0.01,
        speed_kmh_variance=2.0,
        drift_time_constant=3600.0,
    )

    assert perturbed.shape == trajectories.shape
    # Lat/lon should have drifted
    assert not np.allclose(perturbed[:, 0], trajectories[:, 0])
    assert not np.allclose(perturbed[:, 1], trajectories[:, 1])
    # SOG should have noise
    assert not np.allclose(perturbed[:, 2], trajectories[:, 2])
    # COG should be unchanged
    assert np.allclose(perturbed[:, 3], trajectories[:, 3])


def test_inject_transponder_blackout() -> None:
    """Test transponder blackout injection."""
    np.random.seed(42)
    n = 100
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    perturbed = inject_transponder_blackout(
        trajectories,
        blackout_start_step=10,
        blackout_steps=18,
    )

    assert perturbed.shape == trajectories.shape
    # SOG zeroed during blackout window [10, 28)
    assert np.all(perturbed[10:28, 2] == 0.0)
    # SOG unchanged outside window
    assert np.allclose(perturbed[:10, 2], trajectories[:10, 2])
    assert np.allclose(perturbed[34:, 2], trajectories[34:, 2])
    # Lat/lon unchanged
    assert np.allclose(perturbed[:, 0], trajectories[:, 0])
    assert np.allclose(perturbed[:, 1], trajectories[:, 1])


def test_inject_transponder_blackout_early_return() -> None:
    """Test transponder blackout early return when blackout_start_step >= n_timesteps (line 362)."""
    np.random.seed(42)
    # Only 5 timesteps, blackout starts at step 10
    trajectories = np.column_stack([
        np.full(5, 55.0),
        np.full(5, 10.0),
        np.full(5, 8.0),
        np.full(5, 90.0),
    ])

    perturbed = inject_transponder_blackout(
        trajectories,
        blackout_start_step=10,
        blackout_steps=18,
    )

    assert perturbed.shape == trajectories.shape
    # No modification when start_step >= n_timesteps
    assert np.allclose(perturbed, trajectories)


def test_inject_cable_loitering() -> None:
    """Test cable loitering injection."""
    np.random.seed(42)
    n = 100
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    perturbed = inject_cable_loitering(
        trajectories,
        loiter_start_step=10,
        loiter_steps=24,
        speed_kn=0.5,
    )

    assert perturbed.shape == trajectories.shape
    # SOG fixed at 0.5 during loiter window [10, 34)
    assert np.all(perturbed[10:34, 2] == 0.5)
    # SOG unchanged outside window
    assert np.allclose(perturbed[:10, 2], trajectories[:10, 2])
    assert np.allclose(perturbed[34:, 2], trajectories[34:, 2])
    # Lat/lon unchanged
    assert np.allclose(perturbed[:, 0], trajectories[:, 0])
    assert np.allclose(perturbed[:, 1], trajectories[:, 1])


def test_inject_cable_loitering_early_return() -> None:
    """Test cable loitering early return when loiter_start_step >= n_timesteps (line 396)."""
    np.random.seed(42)
    # Only 5 timesteps, loiter starts at step 10
    trajectories = np.column_stack([
        np.full(5, 55.0),
        np.full(5, 10.0),
        np.full(5, 8.0),
        np.full(5, 90.0),
    ])

    perturbed = inject_cable_loitering(
        trajectories,
        loiter_start_step=10,
        loiter_steps=24,
        speed_kn=0.5,
    )

    assert perturbed.shape == trajectories.shape
    # No modification when start_step >= n_timesteps
    assert np.allclose(perturbed, trajectories)


def test_compute_pr_auc_perfect() -> None:
    """Test PR-AUC with more anomalies than normals (better score)."""
    y_true = np.array([1, 1, 1, 1, 0, 0])
    y_scores = np.array([0.9, 0.8, 0.7, 0.6, 0.1, 0.2])

    pr_auc = compute_pr_auc(y_scores, y_true)
    assert pr_auc > 0.9


def test_compute_pr_auc_random() -> None:
    """Test PR-AUC with random predictions."""
    np.random.seed(42)
    y_true = np.random.randint(0, 2, 100)
    y_scores = np.random.rand(100)

    pr_auc = compute_pr_auc(y_scores, y_true)
    assert 0.0 <= pr_auc <= 1.0


def test_compute_pr_auc_degenerate_single_class() -> None:
    """Test PR-AUC returns None when only one class present (line 421)."""
    y_true = np.array([1, 1, 1, 1, 1, 1])  # All anomalies, no normals
    y_scores = np.array([0.9, 0.8, 0.7, 0.6, 0.5, 0.1])

    pr_auc = compute_pr_auc(y_scores, y_true)
    assert pr_auc is None


def test_compute_pr_auc_empty_labels() -> None:
    """Test PR-AUC returns None when y_true is empty (line 421)."""
    y_true = np.array([])
    y_scores = np.array([0.9, 0.8, 0.7])

    pr_auc = compute_pr_auc(y_scores, y_true)
    assert pr_auc is None


def test_compute_pr_auc_no_pr_points() -> None:
    """Test PR-AUC returns None when no precision-recall points can be computed (line 436)."""
    y_true = np.array([0, 0, 0, 0])  # No anomalies, but labels has only one class
    y_scores = np.array([0.1, 0.2, 0.3, 0.4])

    pr_auc = compute_pr_auc(y_scores, y_true)
    assert pr_auc is None


def test_compute_classification_metrics() -> None:
    """Test classification metrics computation."""
    y_true = np.array([0, 0, 1, 1, 0, 1])
    y_pred = np.array([0.1, 0.2, 0.8, 0.9, 0.3, 0.7])

    pr_auc, f1, brier = compute_classification_metrics(y_true, y_pred)

    assert 0.0 <= pr_auc <= 1.0
    assert 0.0 <= f1 <= 1.0
    assert 0.0 <= brier <= 1.0


def test_compute_classification_metrics_degenerate() -> None:
    """Test classification metrics returns None for degenerate case (line 462)."""
    y_true = np.array([1, 1, 1, 1])  # All same class
    y_pred = np.array([0.1, 0.2, 0.8, 0.9])

    pr_auc, f1, brier = compute_classification_metrics(y_true, y_pred)
    assert pr_auc is None
    assert f1 is None
    assert brier is None


def test_compute_classification_metrics_empty() -> None:
    """Test classification metrics returns None for empty input (line 462)."""
    y_true = np.array([])
    y_pred = np.array([])

    pr_auc, f1, brier = compute_classification_metrics(y_true, y_pred)
    assert pr_auc is None
    assert f1 is None
    assert brier is None


def test_evaluate_against_skagen_benchmark() -> None:
    """Test Skagen benchmark evaluation."""
    np.random.seed(42)
    n = 100
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    result = evaluate_against_skagen_benchmark(trajectories)

    assert "n_skagen_entities" in result
    assert "n_trajectory_mmsis" in result
    assert "n_intersection" in result
    assert "recall" in result
    assert isinstance(result["recall"], float)
    assert 0.0 <= result["recall"] <= 1.0


def test_evaluate_against_skagen_benchmark_with_false_flags() -> None:
    """Test Skagen benchmark with custom false flags."""
    np.random.seed(42)
    n = 100
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    result = evaluate_against_skagen_benchmark(
        trajectories,
        false_flags={123456789},
    )

    assert "n_skagen_entities" in result
    assert isinstance(result["recall"], float)


def test_evaluate_against_skagen_benchmark_with_csv(tmp_path: pathlib.Path) -> None:
    """Test Skagen benchmark with a valid CSV file (lines 517-528)."""
    import csv
    import tempfile

    # Create a temporary Skagen CSV
    csv_path = tmp_path / "test_skagen.csv"
    with csv_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["mmsi", "timestamp", "event_type"])
        writer.writeheader()
        writer.writerow({"mmsi": "123456789", "timestamp": "2025-01-01", "event_type": "passing"})
        writer.writerow({"mmsi": "987654321", "timestamp": "2025-01-02", "event_type": "passing"})

    np.random.seed(42)
    n = 100
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    result = evaluate_against_skagen_benchmark(
        trajectories,
        skagen_csv=csv_path,
    )

    assert "n_skagen_entities" in result
    # The two MMSIs from CSV should be loaded
    assert result["n_skagen_entities"] >= 1


def test_evaluate_against_skagen_benchmark_with_detected_mmsis() -> None:
    """Test Skagen benchmark with detected_mmsis parameter (line 535)."""
    np.random.seed(42)
    n = 100
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    result = evaluate_against_skagen_benchmark(
        trajectories,
        detected_mmsis={123456789, 987654321},
    )

    assert "n_trajectory_mmsis" in result


def test_evaluate_against_skagen_benchmark_with_5column_trajectories() -> None:
    """Test Skagen benchmark with trajectories having 5th MMSI column (line 537)."""
    np.random.seed(42)
    n = 100
    # 5 columns: lat, lon, sog, cog, mmsi
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
        np.random.choice([123456789, 987654321, 0], n),
    ])

    result = evaluate_against_skagen_benchmark(
        trajectories,
    )

    assert "n_trajectory_mmsis" in result


def test_render_markdown_summary() -> None:
    """Test markdown summary rendering."""
    results = [
        BenchmarkResult(
            tier="kinematic",
            mae_nm=10.0,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.5,
            notes="test note",
        ),
        BenchmarkResult(
            tier="isolation_forest",
            mae_nm=None,
            pr_auc=0.85,
            f1=0.75,
            brier=0.1,
            runtime_s=1.2,
            notes="test note 2",
        ),
    ]

    md = render_markdown_summary(results)

    assert "| Tier | MAE (nm) | PR-AUC | F1 | Brier | Runtime (s) | Notes |" in md
    assert "kinematic" in md
    assert "isolation_forest" in md
    assert "10.0" in md
    assert "0.85" in md


def test_run_full_benchmark(tmp_path: pathlib.Path) -> None:
    """Test full benchmark pipeline with file outputs."""
    np.random.seed(42)
    n = 200
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    output_json = pathlib.Path(tmp_path) / "test_report.json"
    output_markdown = pathlib.Path(tmp_path) / "test_report.md"
    report = run_full_benchmark(
        trajectories,
        output_json=output_json,
        output_markdown=output_markdown,
    )

    assert "tiers" in report
    assert "summary" in report
    assert len(report["tiers"]) == 3
    assert output_json.exists()
    assert output_markdown.exists()


def test_run_full_benchmark_no_output() -> None:
    """Test full benchmark without file outputs."""
    np.random.seed(42)
    n = 200
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    report = run_full_benchmark(trajectories)

    assert "tiers" in report
    assert "summary" in report
    assert len(report["tiers"]) == 3
