"""Adversarial telemetry robustness testing for detection models.

Injects bounded coordinate and speed perturbations to quantify performance
degradation across each model tier (kinematic, isolation forest, transformer NFA).

Test scenario: gradual GPS drift from 200 m to 2 km over a 24-hour test period,
with associated speed (SOG) variance to simulate degraded sensor conditions.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from typing import Any

import numpy as np

from .benchmark import (
    BenchmarkResult,
    Tier,
    generate_default_trajectories,
    inject_gps_drift,
    run_tier1_kinematic_baseline,
    run_tier2_isolation_forest,
    run_tier3_traisformer_nfa,
)


def run_adversarial_robustness_test(
    trajectories: np.ndarray,
    *,
    drift_max_degrees: float = 0.03,  # ~330 m at equator
    speed_variance_kmh: float = 8.0,
    drift_time_constant: float = 7200.0,  # ~2h time constant
    perturbation_steps: int = 5,
    model: Any | None = None,
) -> list[BenchmarkResult]:
    """Run adversarial robustness test across perturbation steps.

    At each step, GPS drift and speed variance are incrementally increased,
    and all three benchmark tiers are re-evaluated.

    Parameters
    ----------
    trajectories:
        Baseline trajectories of shape (n_timesteps, 4) with [lat, lon, sog, cog].
    drift_max_degrees:
        Maximum GPS drift in degrees (≈ 330 m at equator for 0.03°).
    speed_variance_kmh:
        Standard deviation of SOG perturbation in km/h.
    drift_time_constant:
        Exponential drift time constant in seconds.
    perturbation_steps:
        Number of incremental perturbation steps (final drift ≈ max_degrees).
    model:
        Optional pre-trained model for Tier 3 evaluation (passed to run_tier3_traisformer_nfa).

    Returns
    -------
    List[BenchmarkResult]
        Benchmark results at each perturbation step, showing performance degradation.

    """
    results: list[BenchmarkResult] = []

    current_trajectories = trajectories.copy()

    for step in range(1, perturbation_steps + 1):
        # Compute perturbation magnitude for this step
        step_factor = step / perturbation_steps

        # Inject GPS drift and speed variance
        perturbed = inject_gps_drift(
            current_trajectories,
            max_degrees=drift_max_degrees * step_factor,
            speed_kmh_variance=speed_variance_kmh * step_factor,
            drift_time_constant=drift_time_constant,
        )

        # Run all three tiers on perturbed data
        tier1_result = run_tier1_kinematic_baseline(perturbed)
        tier2_result = run_tier2_isolation_forest(perturbed)
        tier3_result = run_tier3_traisformer_nfa(perturbed, model=model)

        # Store results with step annotation
        tier1_result.notes = f"[Adversarial step {step}/{perturbation_steps}] " + tier1_result.notes
        tier2_result.notes = f"[Adversarial step {step}/{perturbation_steps}] " + tier2_result.notes
        tier3_result.notes = f"[Adversarial step {step}/{perturbation_steps}] " + tier3_result.notes

        results.extend([tier1_result, tier2_result, tier3_result])

    return results


def quantify_degradation(
    baseline_results: list[BenchmarkResult],
    adversarial_results: list[BenchmarkResult],
) -> dict[str, float]:
    """Quantify performance degradation between baseline and adversarial runs.

    Parameters
    ----------
    baseline_results:
        BenchmarkResults from unperturbed trajectories.
    adversarial_results:
        BenchmarkResults from perturbed trajectories (same order/tier structure).

    Returns
    -------
    Dict[str, float]
        Degradation percentages per metric (MAE increase, PR-AUC decrease, etc.).

    """
    degradation: dict[str, float] = {}

    # Compare Tier 1 MAE
    baseline_t1 = [r for r in baseline_results if r.tier == Tier.KINEMATIC]
    adv_t1 = [r for r in adversarial_results if r.tier == Tier.KINEMATIC]

    if baseline_t1 and adv_t1:
        baseline_mae = baseline_t1[0].mae_nm or 0.0
        adv_mae = adv_t1[0].mae_nm or 0.0
        if baseline_mae > 0:
            degradation["mae_increase_pct"] = ((adv_mae - baseline_mae) / baseline_mae) * 100.0
        else:
            degradation["mae_increase_pct"] = 0.0
    else:
        degradation["mae_increase_pct"] = 0.0

    # Compare Tier 2 PR-AUC
    baseline_t2 = [r for r in baseline_results if r.tier == Tier.ISOLATION_FOREST]
    adv_t2 = [r for r in adversarial_results if r.tier == Tier.ISOLATION_FOREST]

    if baseline_t2 and adv_t2:
        baseline_pr_auc = baseline_t2[0].pr_auc or 0.0
        adv_pr_auc = adv_t2[0].pr_auc or 0.0
        if baseline_pr_auc > 0:
            degradation["pr_auc_decrease_pct"] = (
                (baseline_pr_auc - adv_pr_auc) / baseline_pr_auc * 100.0
            )
        else:
            degradation["pr_auc_decrease_pct"] = 0.0
    else:
        degradation["pr_auc_decrease_pct"] = 0.0

    # Compare Tier 3 NFA score (lower score means more anomalous; degradation = score increases)
    baseline_t3 = [r for r in baseline_results if r.tier == Tier.TRANSFORMER_NFA]
    adv_t3 = [r for r in adversarial_results if r.tier == Tier.TRANSFORMER_NFA]

    if baseline_t3 and adv_t3:
        baseline_meta = baseline_t3[0].metadata
        adv_meta = adv_t3[0].metadata
        baseline_nfa_raw = baseline_meta.get("nfa_score", 0.0) if baseline_meta else 0.0
        adv_nfa_raw = adv_meta.get("nfa_score", 0.0) if adv_meta else 0.0
        baseline_nfa = float(baseline_nfa_raw)
        adv_nfa = float(adv_nfa_raw)
        if baseline_nfa > 0:
            degradation["nfa_score_increase_pct"] = (
                (adv_nfa - baseline_nfa) / baseline_nfa
            ) * 100.0
        else:
            degradation["nfa_score_increase_pct"] = 0.0
    else:
        degradation["nfa_score_increase_pct"] = 0.0

    return degradation


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "run_adversarial_robustness_test"
    if command == "run_adversarial_robustness_test":
        results = run_adversarial_robustness_test(generate_default_trajectories())
        sys.stdout.write(json.dumps([asdict(r) for r in results], indent=2, default=str) + "\n")
    else:
        sys.stderr.write(f"Unknown adversarial command: {command}\n")
        sys.stderr.write("Usage: python -m ml.adversarial [run_adversarial_robustness_test]\n")
        sys.exit(2)
