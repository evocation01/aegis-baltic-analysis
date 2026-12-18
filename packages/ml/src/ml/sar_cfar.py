"""SAR Constant False Alarm Rate (CFAR) detection with Hungarian track association.

Implements 2D adaptive CA-CFAR (Cell-Averaging CFAR) for ship detection
in Sentinel-1 GRD imagery, with Hungarian algorithm for associating
detections to AIS tracks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import numpy as np
from scipy.ndimage import uniform_filter
from scipy.optimize import linear_sum_assignment

__all__ = [
    "AssociationConfig",
    "AssociationResult",
    "CFARConfig",
    "CFARDetection",
    "SARCFARDetector",
]


@dataclass(frozen=True)
class CFARConfig:
    """Configuration for 2D CA-CFAR detector."""

    guard_size: tuple[int, int] = (3, 3)
    window_size: tuple[int, int] = (15, 15)
    pfa: float = 1e-6
    rank: float | None = None
    min_distance_pixels: int = 5


@dataclass(frozen=True)
class AssociationConfig:
    """Configuration for Hungarian track association."""

    max_distance_km: float = 5.0
    max_time_diff_seconds: float = 3600.0
    cost_weight_distance: float = 1.0
    cost_weight_time: float = 0.1


@dataclass(frozen=True)
class CFARDetection:
    """A single CFAR detection."""

    row: int
    col: int
    lat: float
    lon: float
    snr_db: float
    timestamp: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AssociationResult:
    """Result of Hungarian association between detections and tracks."""

    matched_pairs: list[tuple[int, int]]
    unmatched_detections: list[int]
    unmatched_tracks: list[int]
    cost_matrix: np.ndarray


def _estimate_noise_floor(
    image: np.ndarray,
    guard_size: tuple[int, int],
    window_size: tuple[int, int],
    rank: float | None = None,
) -> np.ndarray:
    """Estimate local noise floor using sliding window excluding guard cells."""
    g_r, g_c = guard_size
    w_r, w_c = window_size

    if rank is not None and 0 < rank < 1:
        from scipy.ndimage import percentile_filter

        local_median = percentile_filter(image, percentile=rank * 100, size=window_size)
        return local_median

    total_kernel = np.ones((2 * w_r + 1, 2 * w_c + 1))
    guard_kernel = np.zeros((2 * w_r + 1, 2 * w_c + 1))
    gr_start = w_r - g_r
    gc_start = w_c - g_c
    guard_kernel[gr_start : gr_start + 2 * g_r + 1, gc_start : gc_start + 2 * g_c + 1] = 1
    valid_kernel = total_kernel - guard_kernel
    valid_count = np.sum(valid_kernel)

    local_sum = (
        uniform_filter(image, size=(2 * w_r + 1, 2 * w_c + 1), mode="reflect")
        * (2 * w_r + 1)
        * (2 * w_c + 1)
    )
    guard_sum = (
        uniform_filter(image, size=(2 * g_r + 1, 2 * g_c + 1), mode="reflect")
        * (2 * g_r + 1)
        * (2 * g_c + 1)
    )
    noise_estimate = (local_sum - guard_sum) / valid_count
    return noise_estimate


def _compute_threshold_factor(pfa: float, n_cells: int) -> float:
    """Compute CFAR threshold factor T for given Pfa and reference cells."""
    return n_cells * (pfa ** (-1.0 / n_cells) - 1.0)


def _find_local_maxima(mask: np.ndarray, min_distance: int) -> list[tuple[int, int]]:
    """Find local maxima in a boolean mask with minimum distance constraint."""
    from scipy.ndimage import maximum_filter

    local_max = maximum_filter(
        mask.astype(float), size=2 * min_distance + 1, mode="constant"
    ) == mask.astype(float)
    coords = np.argwhere(local_max & mask)
    return [(int(r), int(c)) for r, c in coords]


class SARCFARDetector:
    """2D Adaptive CA-CFAR detector for SAR imagery."""

    def __init__(self, config: CFARConfig | None = None) -> None:
        self._config = config or CFARConfig()

    def detect(
        self,
        image_db: np.ndarray,
        georef: dict[str, Any],
        timestamp: str,
    ) -> list[CFARDetection]:
        """Run CA-CFAR detection on a dB-scaled SAR image."""
        if image_db.ndim != 2:
            raise ValueError("image_db must be 2D array")

        g_r, g_c = self._config.guard_size
        w_r, w_c = self._config.window_size
        n_ref = (2 * w_r + 1) * (2 * w_c + 1) - (2 * g_r + 1) * (2 * g_c + 1)
        if n_ref <= 0:
            raise ValueError("Window size must be larger than guard size")

        T = _compute_threshold_factor(self._config.pfa, n_ref)
        noise_floor = _estimate_noise_floor(
            image_db, self._config.guard_size, self._config.window_size, self._config.rank
        )
        threshold = noise_floor + 10 * np.log10(T)

        detections_mask = image_db > threshold
        peaks = _find_local_maxima(detections_mask, self._config.min_distance_pixels)

        detections: list[CFARDetection] = []
        lat0 = georef.get("lat0", 0.0)
        lon0 = georef.get("lon0", 0.0)
        dlat = georef.get("dlat", 1.0)
        dlon = georef.get("dlon", 1.0)

        for r, c in peaks:
            snr_db = float(image_db[r, c] - noise_floor[r, c])
            lat = lat0 + r * dlat
            lon = lon0 + c * dlon
            detections.append(
                CFARDetection(
                    row=r,
                    col=c,
                    lat=lat,
                    lon=lon,
                    snr_db=snr_db,
                    timestamp=timestamp,
                    metadata={
                        "threshold_db": float(threshold[r, c]),
                        "noise_floor_db": float(noise_floor[r, c]),
                    },
                )
            )
        return detections


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine distance in km."""
    r = 6371.0
    lat1_r = np.radians(lat1)
    lon1_r = np.radians(lon1)
    lat2_r = np.radians(lat2)
    lon2_r = np.radians(lon2)
    dlat = lat2_r - lat1_r
    dlon = lon2_r - lon1_r
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1_r) * np.cos(lat2_r) * np.sin(dlon / 2) ** 2
    return float(2 * r * np.arcsin(np.sqrt(a)))


def associate_detections_to_tracks(
    detections: list[CFARDetection],
    tracks: list[dict[str, Any]],
    config: AssociationConfig | None = None,
) -> AssociationResult:
    """Associate CFAR detections to AIS tracks using Hungarian algorithm."""
    cfg = config or AssociationConfig()
    if not detections or not tracks:
        return AssociationResult(
            matched_pairs=[],
            unmatched_detections=list(range(len(detections))),
            unmatched_tracks=list(range(len(tracks))),
            cost_matrix=np.empty((len(detections), len(tracks))),
        )

    n_det = len(detections)
    n_trk = len(tracks)
    cost_matrix = np.full((n_det, n_trk), 1e9)

    for i, det in enumerate(detections):
        for j, trk in enumerate(tracks):
            trk_lat = float(trk.get("lat", 0.0))
            trk_lon = float(trk.get("lon", 0.0))
            trk_ts = trk.get("timestamp")
            if trk_ts is None:
                continue
            if isinstance(trk_ts, str):
                trk_dt = datetime.fromisoformat(trk_ts.replace("Z", "+00:00"))
            else:
                trk_dt = trk_ts
            det_dt = datetime.fromisoformat(det.timestamp.replace("Z", "+00:00"))
            dt_sec = abs((det_dt - trk_dt).total_seconds())
            if dt_sec > cfg.max_time_diff_seconds:
                continue
            dist_km = _haversine_km(det.lat, det.lon, trk_lat, trk_lon)
            if dist_km > cfg.max_distance_km:
                continue
            cost_matrix[i, j] = cfg.cost_weight_distance * dist_km + cfg.cost_weight_time * dt_sec

    row_ind, col_ind = linear_sum_assignment(cost_matrix)
    matched_pairs: list[tuple[int, int]] = []
    for r, c in zip(row_ind, col_ind):
        if cost_matrix[r, c] < 1e9:
            matched_pairs.append((int(r), int(c)))

    matched_det = {r for r, _ in matched_pairs}
    matched_trk = {c for _, c in matched_pairs}
    unmatched_detections = [i for i in range(n_det) if i not in matched_det]
    unmatched_tracks = [j for j in range(n_trk) if j not in matched_trk]

    return AssociationResult(
        matched_pairs=matched_pairs,
        unmatched_detections=unmatched_detections,
        unmatched_tracks=unmatched_tracks,
        cost_matrix=cost_matrix,
    )


