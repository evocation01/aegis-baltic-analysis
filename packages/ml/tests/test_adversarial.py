"""Tests for adversarial module."""

from __future__ import annotations

import numpy as np
import pytest
from ml.adversarial import quantify_degradation, run_adversarial_robustness_test
from ml.benchmark import BenchmarkResult


def test_run_adversarial_robustness_test() -> None:
    """Test adversarial robustness test on synthetic trajectories."""
    np.random.seed(42)
    n = 200
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    results = run_adversarial_robustness_test(
        trajectories,
        drift_max_degrees=0.02,
        speed_variance_kmh=5.0,
        perturbation_steps=3,
    )

    # 3 steps * 3 tiers = 9 results
    assert len(results) == 9
    assert all(isinstance(r, BenchmarkResult) for r in results)

    # Check tiers are present
    tiers = [r.tier for r in results]
    assert tiers.count("kinematic") == 3
    assert tiers.count("isolation_forest") == 3
    assert tiers.count("transformer_nfa") == 3

    # Check step annotations in notes
    for r in results:
        assert "Adversarial step" in r.notes


def test_run_adversarial_robustness_test_custom_params() -> None:
    """Test adversarial test with custom parameters."""
    np.random.seed(42)
    n = 100
    trajectories = np.column_stack([
        np.linspace(53.5, 60.0, n),
        np.linspace(7.5, 20.0, n),
        np.random.uniform(3, 12, n),
        np.random.uniform(0, 360, n),
    ])

    results = run_adversarial_robustness_test(
        trajectories,
        drift_max_degrees=0.05,
        speed_variance_kmh=10.0,
        drift_time_constant=3600.0,
        perturbation_steps=2,
    )

    assert len(results) == 6  # 2 steps * 3 tiers
    for r in results:
        assert "Adversarial step" in r.notes


def test_quantify_degradation() -> None:
    """Test performance degradation quantification."""
    # Baseline results (Tier 1 only for simplicity)
    baseline = [
        BenchmarkResult(
            tier="kinematic",
            mae_nm=10.0,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.5,
            notes="baseline",
        ),
        BenchmarkResult(
            tier="isolation_forest",
            mae_nm=None,
            pr_auc=0.9,
            f1=0.8,
            brier=0.1,
            runtime_s=1.0,
            notes="baseline",
        ),
        BenchmarkResult(
            tier="transformer_nfa",
            mae_nm=None,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.8,
            notes="baseline",
            metadata={"nfa_score": 50.0, "nfa_pass": True},
        ),
    ]

    # Adversarial results (degraded)
    adversarial = [
        BenchmarkResult(
            tier="kinematic",
            mae_nm=15.0,  # Worse MAE
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.5,
            notes="adversarial",
        ),
        BenchmarkResult(
            tier="isolation_forest",
            mae_nm=None,
            pr_auc=0.6,  # Worse PR-AUC
            f1=0.5,  # Worse F1
            brier=0.2,  # Worse Brier
            runtime_s=1.0,
            notes="adversarial",
        ),
        BenchmarkResult(
            tier="transformer_nfa",
            mae_nm=None,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.8,
            notes="adversarial",
            metadata={"nfa_score": 70.0, "nfa_pass": False},
        ),
    ]

    degradation = quantify_degradation(baseline, adversarial)

    assert "mae_increase_pct" in degradation
    assert degradation["mae_increase_pct"] > 0  # MAE increased (worse)
    assert "pr_auc_decrease_pct" in degradation
    assert degradation["pr_auc_decrease_pct"] > 0  # PR-AUC decreased (worse)
    assert "nfa_score_increase_pct" in degradation
    assert degradation["nfa_score_increase_pct"] > 0  # NFA score increased (more anomalous)


def test_quantify_degradation_empty_results() -> None:
    """Test quantify_degradation with empty lists."""
    degradation = quantify_degradation([], [])
    assert degradation["mae_increase_pct"] == 0.0
    assert degradation["pr_auc_decrease_pct"] == 0.0
    assert degradation["nfa_score_increase_pct"] == 0.0


def test_quantify_degradation_no_matching_tiers() -> None:
    """Test quantify_degradation with no matching tiers."""
    baseline = [
        BenchmarkResult(
            tier="kinematic",
            mae_nm=10.0,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.5,
            notes="baseline",
        ),
    ]
    adversarial = [
        BenchmarkResult(
            tier="transformer_nfa",
            mae_nm=None,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.8,
            notes="adversarial",
        ),
    ]

    degradation = quantify_degradation(baseline, adversarial)
    # No matching tiers -> all deltas are 0
    assert degradation["mae_increase_pct"] == 0.0
    assert degradation["pr_auc_decrease_pct"] == 0.0
    assert degradation["nfa_score_increase_pct"] == 0.0


def test_quantify_degradation_zero_baselines() -> None:
    """Test quantify_degradation with zero-valued baselines."""
    baseline = [
        BenchmarkResult(
            tier="kinematic",
            mae_nm=None,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.5,
            notes="baseline",
        ),
        BenchmarkResult(
            tier="isolation_forest",
            mae_nm=None,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=1.0,
            notes="baseline",
        ),
        BenchmarkResult(
            tier="transformer_nfa",
            mae_nm=None,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.8,
            notes="baseline",
        ),
    ]
    adversarial = [
        BenchmarkResult(
            tier="kinematic",
            mae_nm=None,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.5,
            notes="adversarial",
        ),
        BenchmarkResult(
            tier="isolation_forest",
            mae_nm=None,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=1.0,
            notes="adversarial",
        ),
        BenchmarkResult(
            tier="transformer_nfa",
            mae_nm=None,
            pr_auc=None,
            f1=None,
            brier=None,
            runtime_s=0.8,
            notes="adversarial",
        ),
    ]

    degradation = quantify_degradation(baseline, adversarial)
    assert degradation["mae_increase_pct"] == 0.0
    assert degradation["pr_auc_decrease_pct"] == 0.0
    assert degradation["nfa_score_increase_pct"] == 0.0
