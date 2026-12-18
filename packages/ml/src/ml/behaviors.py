"""Vectorized behavioral detection heuristics for AIS tracks.

Detects cable-corridor anchor-dragging, open-water STS rendezvous,
and suspicious AIS blackouts from AIS ping frames using Polars
lazy operations and shapely geospatial predicates.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import h3
import numpy as np
import polars as pl
from shapely.geometry import Point

__all__ = [
    "AnchorDragConfig",
    "BehaviorHit",
    "BlackoutConfig",
    "STSConfig",
    "circular_angular_diff",
    "detect_anchor_drag",
    "detect_blackout",
    "detect_sts_rendezvous",
]


def circular_angular_diff(a_deg: float, b_deg: float) -> float:
    """Compute the smallest circular difference between two compass angles."""
    return abs((a_deg - b_deg + 180.0) % 360.0 - 180.0)


@dataclass(frozen=True)
class AnchorDragConfig:
    """Configuration for the cable-corridor anchor-drag detector."""

    buffer_meters: float = 3_704.0
    sog_min_knots: float = 0.5
    sog_max_knots: float = 4.0
    angular_threshold_deg: float = 15.0
    decel_ratio: float = 0.6
    decel_window_minutes: float = 20.0
    buffers: tuple[Any, ...] = ()


@dataclass(frozen=True)
class STSConfig:
    """Configuration for the open-water STS rendezvous detector."""

    max_distance_m: float = 500.0
    max_sog_knots: float = 3.0
    min_duration_minutes: float = 120.0
    port_boundaries: tuple[Any, ...] = ()


@dataclass(frozen=True)
class BlackoutConfig:
    """Configuration for the AIS blackout detector."""

    min_gap_hours: float = 2.0
    min_cell_points: int = 50
    h3_resolution: int = 6


@dataclass(frozen=True)
class BehaviorHit:
    """A behavioral anomaly hit."""

    flag_type: str
    mmsi: int
    start_index: int
    end_index: int
    detail: dict[str, Any] = field(default_factory=dict)


def _point_in_buffers(lon: float, lat: float, buffers: tuple[Any, ...]) -> bool:
    """Check whether a lon/lat point lies inside any buffer geometry."""
    point = Point(lon, lat)
    for geom in buffers:
        if geom.contains(point):
            return True
    return False


def _is_angular_divergence(cog: float | None, heading: float | None, threshold_deg: float) -> bool:
    """Check whether |COG - Heading| exceeds the circular threshold."""
    if cog is None or heading is None:
        return False
    return circular_angular_diff(cog, heading) > threshold_deg


def _is_deceleration(
    i: int,
    df: pl.DataFrame,
    prev_sog: dict[int, float],
    prev_ts: dict[int, Any],
    config: AnchorDragConfig,
) -> bool:
    """Check if row i exhibits rapid deceleration under config."""
    mmsi = int(df["mmsi"][i])
    if mmsi not in prev_ts:
        return False
    dt_seconds = (df["timestamp_utc"][i] - prev_ts[mmsi]).total_seconds()
    if dt_seconds > config.decel_window_minutes * 60.0:
        return False
    prev = prev_sog.get(mmsi)
    cur = df["sog"][i]
    if prev is None or prev <= 0.0 or cur is None:
        return False
    return cur < prev * config.decel_ratio


def _consecutive_runs(mask: list[bool]) -> list[tuple[int, int]]:
    """Return inclusive (start, end) index runs where mask is True."""
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for i, val in enumerate(mask):
        if val and start is None:
            start = i
        elif not val and start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(mask) - 1))
    return runs


def detect_anchor_drag(
    pings: pl.DataFrame,
    config: AnchorDragConfig | None = None,
    corridor_buffers: tuple[Any, ...] = (),
) -> list[BehaviorHit]:
    """Detect anchor-drag hits: in-buffer, slow, with angular divergence or deceleration."""
    cfg = config or AnchorDragConfig()
    buffers = cfg.buffers if cfg.buffers else corridor_buffers
    if pings.is_empty():
        return []
    rows = pings.sort(["mmsi", "timestamp_utc"])

    n = rows.height
    mask: list[bool] = [False] * n

    prev_sog: dict[int, float] = {}
    prev_ts: dict[int, Any] = {}

    for i in range(n):
        lon = float(rows["lon"][i])
        lat = float(rows["lat"][i])
        sog_val = rows["sog"][i]
        sog = float(sog_val) if sog_val is not None else None
        mmsi = int(rows["mmsi"][i])
        cog_val = rows["cog"][i]
        cog = float(cog_val) if cog_val is not None else None
        heading_val = rows["heading"][i]
        heading = float(heading_val) if heading_val is not None else None
        ts = rows["timestamp_utc"][i]

        in_buffer = _point_in_buffers(lon, lat, buffers)
        sog_ok = sog is not None and cfg.sog_min_knots <= sog <= cfg.sog_max_knots
        ang = _is_angular_divergence(cog, heading, cfg.angular_threshold_deg)
        decel = _is_deceleration(i, rows, prev_sog, prev_ts, cfg)

        if in_buffer and sog_ok and (ang or decel):
            mask[i] = True

        prev_ts[mmsi] = ts
        if sog is not None:
            prev_sog[mmsi] = sog

    runs = _consecutive_runs(mask)
    hits: list[BehaviorHit] = []
    for start, end in runs:
        mmsi = int(rows["mmsi"][start])
        hits.append(
            BehaviorHit(flag_type="anchor_drag", mmsi=mmsi, start_index=start, end_index=end)
        )
    return hits


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float | None:
    """Compute great-circle distance in metres; None if inputs missing."""
    lat1_r = np.radians(lat1)
    lon1_r = np.radians(lon1)
    lat2_r = np.radians(lat2)
    lon2_r = np.radians(lon2)
    dlat = lat2_r - lat1_r
    dlon = lon2_r - lon1_r
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1_r) * np.cos(lat2_r) * np.sin(dlon / 2.0) ** 2
    return float(6371000.0 * 2.0 * np.arcsin(np.sqrt(a)))


def _find_idx(df: pl.DataFrame, mmsi: int, ts: Any) -> int:
    """Find first row index of mmsi at timestamp >= ts."""
    sub = df.filter(pl.col("mmsi") == mmsi).sort("timestamp_utc")
    for idx, row in enumerate(sub.iter_rows(named=True)):
        if row["timestamp_utc"] >= ts:
            return idx
    return sub.height - 1


def detect_sts_rendezvous(
    pings: pl.DataFrame, config: STSConfig | None = None
) -> list[BehaviorHit]:
    """Detect vessel pairs within distance cutoff continuously for min duration."""
    cfg = config or STSConfig()
    if pings.is_empty():
        return []
    df = pings.sort(["timestamp_utc", "mmsi"])
    mmsis = sorted(df["mmsi"].unique().to_list())
    hits: list[BehaviorHit] = []

    for i in range(len(mmsis)):
        for j in range(i + 1, len(mmsis)):
            mmsi_a = mmsis[i]
            mmsi_b = mmsis[j]
            a_df = df.filter(pl.col("mmsi") == mmsi_a).sort("timestamp_utc")
            b_df = df.filter(pl.col("mmsi") == mmsi_b).sort("timestamp_utc")
            if a_df.height == 0 or b_df.height == 0:
                continue
            merged = a_df.join(b_df, on="timestamp_utc", suffix="_a")
            if merged.height == 0:
                continue
            active: list[tuple[Any, int, int]] = []
            for row in merged.iter_rows(named=True):
                d = _haversine_m(
                    float(row["lat"]),
                    float(row["lon"]),
                    float(row["lat_a"]),
                    float(row["lon_a"]),
                )
                sog_a = float(row["sog"]) if row["sog"] is not None else None
                sog_b = float(row["sog_a"]) if row["sog_a"] is not None else None
                if d is None or d > cfg.max_distance_m:
                    continue
                # Port-boundary exclusion: skip if both vessels are inside a port area
                in_port_a = _point_in_buffers(
                    float(row["lon"]), float(row["lat"]), cfg.port_boundaries
                )
                in_port_b = _point_in_buffers(
                    float(row["lon_a"]), float(row["lat_a"]), cfg.port_boundaries
                )
                if in_port_a and in_port_b:
                    continue
                if (
                    sog_a is None
                    or sog_b is None
                    or sog_a > cfg.max_sog_knots
                    or sog_b > cfg.max_sog_knots
                ):
                    continue
                active.append((row["timestamp_utc"], int(mmsi_a), int(mmsi_b)))
            if len(active) < 2:
                continue
            active.sort(key=lambda x: x[0])
            min_duration_sec = cfg.min_duration_minutes * 60.0
            n_active = len(active)
            run_start = 0
            for k in range(1, n_active + 1):
                if k < n_active:
                    gap_sec = (active[k][0] - active[k - 1][0]).total_seconds()
                    if gap_sec <= 1800.0:  # 30 min gap tolerance
                        # Small gap — continue the current run, don't break
                        continue
                # Gap is large or end of list — the current run ends at k-1
                run_sec = (active[k - 1][0] - active[run_start][0]).total_seconds()
                if run_sec >= min_duration_sec:
                    first_ts = active[run_start][0]
                    last_ts = active[k - 1][0]
                    start_idx = _find_idx(df, mmsi_a, first_ts)
                    end_idx = _find_idx(df, mmsi_b, last_ts)
                    hits.append(
                        BehaviorHit(
                            flag_type="sts_rendezvous",
                            mmsi=int(mmsi_a),
                            start_index=start_idx,
                            end_index=end_idx,
                            detail={"paired_mmsi": int(mmsi_b)},
                        )
                    )
                run_start = k
    return hits


def detect_blackout(
    pings: pl.DataFrame,
    config: BlackoutConfig | None = None,
    h3_resolution: int = 6,
) -> list[BehaviorHit]:
    """Detect AIS blackouts (>2h gaps with activity in high-coverage H3 cells)."""
    cfg = config or BlackoutConfig()
    if pings.is_empty():
        return []
    df = pings.sort(["mmsi", "timestamp_utc"])
    mmsis = sorted(df["mmsi"].unique().to_list())
    hits: list[BehaviorHit] = []

    for mmsi in mmsis:
        rows = df.filter(pl.col("mmsi") == mmsi).sort("timestamp_utc")
        if rows.height < 2:
            continue
        cells: list[int] = []
        for lat, lon in zip(rows["lat"].to_list(), rows["lon"].to_list()):
            cells.append(int(h3.latlng_to_cell(float(lat), float(lon), cfg.h3_resolution), 16))
        cell_counts: dict[int, int] = {}
        for c in cells:
            cell_counts[c] = cell_counts.get(c, 0) + 1
        high_cells: set[int] = {c for c, n in cell_counts.items() if n >= cfg.min_cell_points}
        n = rows.height
        for i in range(1, n):
            gap_hours = (
                rows["timestamp_utc"][i] - rows["timestamp_utc"][i - 1]
            ).total_seconds() / 3600.0
            if gap_hours >= cfg.min_gap_hours:
                found_high = False
                for j in range(i):
                    if cells[j] in high_cells:
                        found_high = True
                        break
                if found_high:
                    hits.append(
                        BehaviorHit(
                            flag_type="ais_blackout", mmsi=int(mmsi), start_index=i - 1, end_index=i
                        )
                    )
    return hits
