"""GeoTrackNet-style geospatial a contrario Number of False Alarms (NFA) detector.

Maps trajectory points to H3 resolution-6 cells, fits per-cell empirical
log-likelihood quantiles on a calibration split (with fallback to global
quantiles for sparse cells), and computes exact log-space Binomial tail
NFA(n, k, p) scores over sliding track segments.
"""

from __future__ import annotations

from dataclasses import dataclass

import h3
import numpy as np
from pydantic import BaseModel, Field
from scipy import stats

__all__ = [
    "AnomalousSegment",
    "CellLikelihoodModel",
    "NFAConfig",
    "NfaDetector",
    "compute_nfa",
    "latlng_to_cell",
]


@dataclass(frozen=True, slots=True)
class NFAConfig:
    """Configuration for the NFA detector."""

    h3_resolution: int = 6
    p_quantile: float = 0.05
    nfa_threshold: float = 1e-2
    min_cell_points: int = 50
    n_tests_multiplier: float = 1.0


@dataclass(frozen=True, slots=True)
class CellLikelihoodModel:
    """Per-cell empirical log-likelihood model."""

    cell_id: int
    log_likelihoods: np.ndarray
    quantiles: dict[float, float]
    n_points: int
    is_valid: bool


class AnomalousSegment(BaseModel):
    """Typed result: an anomalous track segment detected by NFA."""

    mmsi: int = Field(..., description="Vessel MMSI identifier")
    start_index: int = Field(..., description="Start index in track sequence")
    end_index: int = Field(..., description="End index (inclusive) in track sequence")
    segment_length: int = Field(..., description="Number of points in segment")
    anomalous_points: int = Field(..., description="Number of anomalous points in segment")
    nfa_score: float = Field(..., description="Exact Binomial tail NFA score")
    n_tests: int = Field(..., description="Number of statistical tests performed")
    threshold: float = Field(..., description="NFA threshold used for detection")

    model_config = {"extra": "forbid"}


def latlng_to_cell(lat: float, lng: float, resolution: int = 6) -> int:
    """Map a lat/lng point to an H3 cell index."""
    return int(h3.latlng_to_cell(lat, lng, resolution), 16)


def compute_nfa(n: int, k: int, p: float, n_tests: int) -> float:
    """Compute exact log-space Binomial tail NFA score.

    NFA(n, k, p) = n_tests * sum_{j=k}^{n} C(n,j) p^j (1-p)^(n-j)

    Returns float('inf') when the event is impossible under the
    Binomial(n, p) model (k > n or p is degenerate).
    """
    if p <= 0.0 or p >= 1.0 or n < k or k < 0:
        return float("inf")

    # scipy.binom.sf(k-1, n, p) = P(X >= k) under Binomial(n, p)
    tail_prob = float(stats.binom.sf(k - 1, n, p)) if k > 0 else 1.0
    return n_tests * tail_prob


def _quantile_from_values(values: np.ndarray, q: float) -> float:
    """Compute empirical quantile of values at probability q."""
    if len(values) == 0:
        return float("nan")
    return float(np.percentile(values, q * 100))


def fit_cell_models(
    cell_ids: np.ndarray,
    likelihoods: np.ndarray,
    min_points: int,
    p_quantile: float = 0.05,
) -> dict[int, CellLikelihoodModel]:
    """Fit per-cell empirical log-likelihood models.

    Cells with fewer than min_points points fall back to a global model.
    Returns mapping from cell_id to CellLikelihoodModel.
    """
    models: dict[int, CellLikelihoodModel] = {}
    if len(cell_ids) == 0 or len(cell_ids) != len(likelihoods):
        return models

    global_quantile = _quantile_from_values(np.sort(likelihoods), p_quantile)

    for cell_id in np.unique(cell_ids):
        cell_id_int = int(cell_id)
        mask = cell_ids == cell_id
        cell_ll = likelihoods[mask]
        n_points = len(cell_ll)

        if n_points < min_points:
            # Fallback: use global quantile for this sparse cell
            quantiles = {p_quantile: global_quantile}
            models[cell_id_int] = CellLikelihoodModel(
                cell_id=cell_id_int,
                log_likelihoods=np.sort(cell_ll),
                quantiles=quantiles,
                n_points=n_points,
                is_valid=False,
            )
        else:
            quantiles = {p_quantile: _quantile_from_values(np.sort(cell_ll), p_quantile)}
            models[cell_id_int] = CellLikelihoodModel(
                cell_id=cell_id_int,
                log_likelihoods=np.sort(cell_ll),
                quantiles=quantiles,
                n_points=n_points,
                is_valid=True,
            )

    return models


def _find_contiguous_segments(is_anomalous: np.ndarray) -> list[tuple[int, int]]:
    """Find contiguous runs of True in a boolean array."""
    segments: list[tuple[int, int]] = []
    n = len(is_anomalous)
    i = 0
    while i < n:
        if not is_anomalous[i]:
            i += 1
            continue
        start = i
        while i + 1 < n and is_anomalous[i + 1]:
            i += 1
        end = i
        segments.append((start, end))
        i += 1
    return segments


def detect_anomalies(
    cell_ids: list[int],
    likelihoods: list[float],
    config: NFAConfig,
) -> list[AnomalousSegment]:
    """Detect anomalous segments in a track based on per-cell quantiles.

    Parameters
    ----------
    cell_ids :
        H3 cell ids for each track point
    likelihoods :
        Per-point log-likelihood under model
    config :
        NFA configuration

    Returns
    -------
    List of AnomalousSegment objects where NFA < threshold

    """
    n_points = len(cell_ids)
    if n_points == 0:
        return []

    cell_ids_arr = np.array(cell_ids, dtype=np.int64)
    likelihoods_arr = np.array(likelihoods, dtype=np.float64)

    cell_models = fit_cell_models(
        cell_ids_arr, likelihoods_arr, config.min_cell_points, config.p_quantile
    )

    # A point is anomalous if its log-likelihood is below the
    # p-quantile of its cell model
    is_anomalous = np.zeros(n_points, dtype=bool)
    for i in range(n_points):
        cell = int(cell_ids_arr[i])
        model = cell_models.get(cell)
        if model is None:
            continue
        q_p = model.quantiles.get(config.p_quantile)
        if q_p is not None and likelihoods_arr[i] < q_p:
            is_anomalous[i] = True

    anomalous_segments = _find_contiguous_segments(is_anomalous)

    results: list[AnomalousSegment] = []
    n_tests = max(int(config.n_tests_multiplier * n_points), 1)

    for start, end in anomalous_segments:
        segment_length = end - start + 1
        k = int(np.sum(is_anomalous[start : end + 1]))
        if k == 0:
            continue

        nfa_score = compute_nfa(segment_length, k, config.p_quantile, n_tests)
        if nfa_score < config.nfa_threshold:
            results.append(
                AnomalousSegment(
                    mmsi=0,
                    start_index=int(start),
                    end_index=int(end),
                    segment_length=int(segment_length),
                    anomalous_points=int(k),
                    nfa_score=float(nfa_score),
                    n_tests=int(n_tests),
                    threshold=float(config.nfa_threshold),
                )
            )

    return results


class NfaDetector:
    """High-level NFA detector for vessel track anomaly detection."""

    def __init__(
        self,
        *,
        h3_resolution: int = 6,
        p_quantile: float = 0.05,
        nfa_threshold: float = 1e-2,
        min_cell_points: int = 50,
    ) -> None:
        self.config = NFAConfig(
            h3_resolution=h3_resolution,
            p_quantile=p_quantile,
            nfa_threshold=nfa_threshold,
            min_cell_points=min_cell_points,
        )

    def detect(
        self,
        mmsi: int,
        lats: list[float],
        lons: list[float],
        likelihoods: list[float],
    ) -> list[AnomalousSegment]:
        """Detect anomalous segments in a vessel track.

        Parameters
        ----------
        mmsi :
            Vessel identifier
        lats :
            Array of lat/lng for each track point
        lons :
            Array of lat/lng for each track point
        likelihoods :
            Per-point log-likelihood under model

        Returns
        -------
        List of anomalous segments

        """
        cell_ids = [
            latlng_to_cell(float(lat), float(lon), self.config.h3_resolution)
            for lat, lon in zip(lats, lons)
        ]

        results = detect_anomalies(
            cell_ids=cell_ids,
            likelihoods=likelihoods,
            config=self.config,
        )

        # Set MMSI on results
        for seg in results:
            seg.mmsi = mmsi

        return results

    def fit_calibration(
        self,
        cell_ids: list[int],
        likelihoods: list[float],
    ) -> dict[int, CellLikelihoodModel]:
        """Fit cell likelihood models on calibration split."""
        return fit_cell_models(
            np.array(cell_ids, dtype=np.int64),
            np.array(likelihoods, dtype=np.float64),
            self.config.min_cell_points,
            self.config.p_quantile,
        )
