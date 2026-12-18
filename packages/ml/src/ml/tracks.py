"""Polars 2.1 lazy track builder and four-hot tokenizer for AIS trajectories.

Provides lazy loading of partitioned AIS Parquet, track splitting on temporal gaps,
10-minute resampling with circular COG interpolation, and four-hot tokenization
into discrete bin indices for latitude, longitude, SOG, and COG.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self

import numpy as np
import polars as pl

__all__ = [
    "BalticBounds",
    "FourHotTokenizer",
    "LazyTrackBuilder",
    "LazyTrackConfig",
    "ResampleConfig",
    "TokenizedTrack",
    "TrackSegment",
]


@dataclass(frozen=True, slots=True)
class BalticBounds:
    """Geographic bounds for the Baltic Sea operational area."""

    lat_min: float = 53.5
    lat_max: float = 66.0
    lon_min: float = 10.0
    lon_max: float = 30.0
    sog_max: float = 30.0
    cog_max: float = 360.0


@dataclass(frozen=True, slots=True)
class ResampleConfig:
    """Configuration for temporal resampling."""

    interval_minutes: int = 10
    gap_hours: float = 4.0
    max_points_per_segment: int = 2000


@dataclass(frozen=True, slots=True)
class LazyTrackConfig:
    """Configuration for lazy track building."""

    bounds: BalticBounds
    resample: ResampleConfig
    tokenizer: FourHotTokenizer
    mmsi_col: str = "mmsi"
    timestamp_col: str = "timestamp_utc"
    lat_col: str = "lat"
    lon_col: str = "lon"
    sog_col: str = "sog"
    cog_col: str = "cog"


@dataclass(frozen=True, slots=True)
class TrackSegment:
    """A single continuous track segment for one MMSI."""

    mmsi: int
    timestamps: np.ndarray  # shape (n,), datetime64[ns]
    lats: np.ndarray  # shape (n,)
    lons: np.ndarray  # shape (n,)
    sogs: np.ndarray  # shape (n,)
    cogs: np.ndarray  # shape (n,)


@dataclass(frozen=True, slots=True)
class TokenizedTrack:
    """Tokenized track segment ready for TrAISformer."""

    mmsi: int
    lat_tokens: np.ndarray  # shape (seq_len,), dtype int32
    lon_tokens: np.ndarray  # shape (seq_len,), dtype int32
    sog_tokens: np.ndarray  # shape (seq_len,), dtype int32
    cog_tokens: np.ndarray  # shape (seq_len,), dtype int32
    timestamps: np.ndarray  # shape (seq_len,), datetime64[ns]


class FourHotTokenizer:
    """Serializable four-hot tokenizer for AIS kinematic variables.

    Discretizes continuous AIS variables into fixed bins:
    - Latitude: 250 bins over [53.5, 66.0]
    - Longitude: 300 bins over [10.0, 30.0]
    - SOG: 30 bins over [0, 30.0] knots
    - COG: 72 bins over [0, 360) degrees (5-degree bins)
    """

    LAT_BINS: int = 250
    LON_BINS: int = 300
    SOG_BINS: int = 30
    COG_BINS: int = 72

    def __init__(
        self,
        *,
        lat_min: float = 53.5,
        lat_max: float = 66.0,
        lon_min: float = 10.0,
        lon_max: float = 30.0,
        sog_max: float = 30.0,
    ) -> None:
        self.lat_min = lat_min
        self.lat_max = lat_max
        self.lon_min = lon_min
        self.lon_max = lon_max
        self.sog_max = sog_max

        # Pre-compute bin edges
        self._lat_edges = np.linspace(lat_min, lat_max, self.LAT_BINS + 1, dtype=np.float32)
        self._lon_edges = np.linspace(lon_min, lon_max, self.LON_BINS + 1, dtype=np.float32)
        self._sog_edges = np.linspace(0.0, sog_max, self.SOG_BINS + 1, dtype=np.float32)
        self._cog_edges = np.linspace(0.0, 360.0, self.COG_BINS + 1, dtype=np.float32)

    def encode(
        self,
        lats: np.ndarray,
        lons: np.ndarray,
        sogs: np.ndarray,
        cogs: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Encode continuous values to bin indices.

        Parameters
        ----------
        lats :
            Float array of shape (n,)
        lons :
            Float array of shape (n,)
        sogs :
            Float array of shape (n,)
        cogs :
            Float array of shape (n,)

        Returns
        -------
        Tuple of (lat_tokens, lon_tokens, sog_tokens, cog_tokens) each shape (n,) int32

        """
        lat_idx = np.searchsorted(self._lat_edges, lats, side="right") - 1
        lon_idx = np.searchsorted(self._lon_edges, lons, side="right") - 1
        sog_idx = np.searchsorted(self._sog_edges, sogs, side="right") - 1
        # COG is circular: wrap to [0, 360)
        cogs_wrapped = np.mod(cogs, 360.0)
        cog_idx = np.searchsorted(self._cog_edges, cogs_wrapped, side="right") - 1

        # Clip to valid range
        lat_idx = np.clip(lat_idx, 0, self.LAT_BINS - 1).astype(np.int32)
        lon_idx = np.clip(lon_idx, 0, self.LON_BINS - 1).astype(np.int32)
        sog_idx = np.clip(sog_idx, 0, self.SOG_BINS - 1).astype(np.int32)
        cog_idx = np.clip(cog_idx, 0, self.COG_BINS - 1).astype(np.int32)

        return lat_idx, lon_idx, sog_idx, cog_idx

    def decode(
        self,
        lat_idx: np.ndarray,
        lon_idx: np.ndarray,
        sog_idx: np.ndarray,
        cog_idx: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Decode bin indices to continuous values (bin centers)."""
        lat_centers = (self._lat_edges[:-1] + self._lat_edges[1:]) / 2
        lon_centers = (self._lon_edges[:-1] + self._lon_edges[1:]) / 2
        sog_centers = (self._sog_edges[:-1] + self._sog_edges[1:]) / 2
        cog_centers = (self._cog_edges[:-1] + self._cog_edges[1:]) / 2

        return (
            lat_centers[lat_idx],
            lon_centers[lon_idx],
            sog_centers[sog_idx],
            cog_centers[cog_idx],
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize tokenizer configuration to dictionary."""
        return {
            "lat_min": self.lat_min,
            "lat_max": self.lat_max,
            "lon_min": self.lon_min,
            "lon_max": self.lon_max,
            "sog_max": self.sog_max,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Deserialize tokenizer from dictionary."""
        return cls(
            lat_min=data["lat_min"],
            lat_max=data["lat_max"],
            lon_min=data["lon_min"],
            lon_max=data["lon_max"],
            sog_max=data["sog_max"],
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, FourHotTokenizer):
            return NotImplemented
        return (
            self.lat_min == other.lat_min
            and self.lat_max == other.lat_max
            and self.lon_min == other.lon_min
            and self.lon_max == other.lon_max
            and self.sog_max == other.sog_max
        )

    def __hash__(self) -> int:
        return hash((self.lat_min, self.lat_max, self.lon_min, self.lon_max, self.sog_max))


class LazyTrackBuilder:
    """Lazy builder for AIS track segments from partitioned Parquet.

    Loads data lazily via Polars, splits tracks on temporal gaps > 4 hours,
    resamples to 10-minute intervals with circular COG interpolation,
    and tokenizes using FourHotTokenizer.
    """

    def __init__(self, config: LazyTrackConfig) -> None:
        self.config = config
        self.bounds = config.bounds
        self.resample = config.resample
        self.tokenizer = config.tokenizer

    def build_tracks_lazy(self, parquet_path: Path | str) -> pl.LazyFrame:
        """Build track segments lazily from partitioned Parquet.

        Returns a LazyFrame with columns:
        mmsi, segment_id, timestamp_utc, lat, lon, sog, cog
        """
        lazy = pl.scan_parquet(parquet_path)

        # Ensure required columns exist
        required = [
            self.config.mmsi_col,
            self.config.timestamp_col,
            self.config.lat_col,
            self.config.lon_col,
            self.config.sog_col,
            self.config.cog_col,
        ]
        for col in required:
            if col not in lazy.collect_schema().names():
                msg = f"Required column '{col}' not found in Parquet"
                raise ValueError(msg)

        # Sort by MMSI then timestamp
        lazy = lazy.sort([self.config.mmsi_col, self.config.timestamp_col])

        # Compute time differences within each MMSI
        lazy = lazy.with_columns([
            pl.col(self.config.timestamp_col)
            .diff()
            .over(self.config.mmsi_col)
            .dt.total_seconds()
            .alias("_dt_sec"),
        ])

        # Mark segment boundaries where gap > threshold
        gap_sec = self.resample.gap_hours * 3600
        lazy = lazy.with_columns([
            (pl.col("_dt_sec") > gap_sec).cast(pl.Int32).alias("_is_gap"),
        ])

        # Cumulative sum of gaps gives segment_id per MMSI
        lazy = lazy.with_columns([
            pl.col("_is_gap").cum_sum().over(self.config.mmsi_col).alias("segment_id"),
        ])

        # Filter out rows before first valid timestamp in segment (NaT from diff)
        lazy = lazy.filter(pl.col(self.config.timestamp_col).is_not_null())

        # Keep only needed columns
        keep = [
            self.config.mmsi_col,
            "segment_id",
            self.config.timestamp_col,
            self.config.lat_col,
            self.config.lon_col,
            self.config.sog_col,
            self.config.cog_col,
        ]
        return lazy.select(keep)

    def resample_segments(
        self,
        segments: pl.LazyFrame,
    ) -> pl.LazyFrame:
        """Resample track segments to regular 10-minute intervals.

        Uses linear interpolation for lat, lon, sog and circular interpolation for COG.
        """
        # Group by mmsi, segment_id and resample
        # We'll use Polars' upsample/resample capabilities
        return segments.group_by([
            self.config.mmsi_col,
            "segment_id",
        ]).map_groups(
            self._resample_group,
            schema={
                self.config.mmsi_col: pl.Int64,
                "segment_id": pl.Int32,
                self.config.timestamp_col: pl.Datetime("us"),
                self.config.lat_col: pl.Float64,
                self.config.lon_col: pl.Float64,
                self.config.sog_col: pl.Float64,
                self.config.cog_col: pl.Float64,
            },
        )

    def _resample_group(self, df: pl.DataFrame) -> pl.DataFrame:
        """Resample a single (mmsi, segment_id) group to regular intervals."""
        if df.is_empty():
            return df

        # Convert to numpy for interpolation
        timestamps = df[self.config.timestamp_col].to_numpy()
        lats = df[self.config.lat_col].to_numpy()
        lons = df[self.config.lon_col].to_numpy()
        sogs = df[self.config.sog_col].to_numpy()
        cogs = df[self.config.cog_col].to_numpy()

        # Create regular time grid
        t0 = timestamps[0]
        t1 = timestamps[-1]
        interval_ns = self.resample.interval_minutes * 60 * 1_000_000_000  # ns
        regular_ts = np.arange(t0, t1 + interval_ns, interval_ns, dtype="datetime64[ns]")

        # Interpolate lat, lon, sog linearly
        # Convert timestamps to seconds since epoch for interpolation
        ts_sec = timestamps.astype("datetime64[s]").astype(np.float64)
        regular_ts_sec = regular_ts.astype("datetime64[s]").astype(np.float64)

        lat_interp = np.interp(regular_ts_sec, ts_sec, lats)
        lon_interp = np.interp(regular_ts_sec, ts_sec, lons)
        sog_interp = np.interp(regular_ts_sec, ts_sec, sogs)

        # Circular interpolation for COG
        # Convert to unit vectors, interpolate, convert back
        cog_rad = np.deg2rad(cogs)
        x = np.cos(cog_rad)
        y = np.sin(cog_rad)
        x_interp = np.interp(regular_ts_sec, ts_sec, x)
        y_interp = np.interp(regular_ts_sec, ts_sec, y)
        cog_interp = np.rad2deg(np.arctan2(y_interp, x_interp))
        cog_interp = np.mod(cog_interp, 360.0)

        # Clip to valid ranges
        lat_interp = np.clip(lat_interp, self.bounds.lat_min, self.bounds.lat_max)
        lon_interp = np.clip(lon_interp, self.bounds.lon_min, self.bounds.lon_max)
        sog_interp = np.clip(sog_interp, 0.0, self.bounds.sog_max)

        # Create output DataFrame
        mmsi = df[self.config.mmsi_col][0]
        seg_id = df["segment_id"][0]

        return pl.DataFrame({
            self.config.mmsi_col: np.full(len(regular_ts), mmsi, dtype=np.int64),
            "segment_id": np.full(len(regular_ts), seg_id, dtype=np.int32),
            self.config.timestamp_col: regular_ts,
            self.config.lat_col: lat_interp,
            self.config.lon_col: lon_interp,
            self.config.sog_col: sog_interp,
            self.config.cog_col: cog_interp,
        })

    def tokenize_segments(self, segments: pl.LazyFrame) -> pl.LazyFrame:
        """Add four-hot token columns to resampled segments."""
        # Materialize to numpy for tokenization
        return segments.map_groups(
            self._tokenize_group,
            schema={
                self.config.mmsi_col: pl.Int64,
                "segment_id": pl.Int32,
                self.config.timestamp_col: pl.Datetime("us"),
                self.config.lat_col: pl.Float64,
                self.config.lon_col: pl.Float64,
                self.config.sog_col: pl.Float64,
                self.config.cog_col: pl.Float64,
                "lat_token": pl.Int32,
                "lon_token": pl.Int32,
                "sog_token": pl.Int32,
                "cog_token": pl.Int32,
            },
        )

    def _tokenize_group(self, df: pl.DataFrame) -> pl.DataFrame:
        """Tokenize a single resampled segment group."""
        lats = df[self.config.lat_col].to_numpy()
        lons = df[self.config.lon_col].to_numpy()
        sogs = df[self.config.sog_col].to_numpy()
        cogs = df[self.config.cog_col].to_numpy()

        lat_idx, lon_idx, sog_idx, cog_idx = self.tokenizer.encode(lats, lons, sogs, cogs)

        return df.with_columns([
            pl.Series("lat_token", lat_idx),
            pl.Series("lon_token", lon_idx),
            pl.Series("sog_token", sog_idx),
            pl.Series("cog_token", cog_idx),
        ])

    def collect_tokenized_tracks(
        self,
        parquet_path: Path | str,
        max_segments: int | None = None,
    ) -> list[TokenizedTrack]:
        """Build complete pipeline and collect tokenized tracks as list."""
        lazy = self.build_tracks_lazy(parquet_path)
        lazy = self.resample_segments(lazy)
        lazy = self.tokenize_segments(lazy)

        df = lazy.collect()

        if max_segments is not None:
            unique_segs = df.select([self.config.mmsi_col, "segment_id"]).unique()
            if len(unique_segs) > max_segments:
                df = df.join(
                    unique_segs.head(max_segments),
                    on=[self.config.mmsi_col, "segment_id"],
                    how="semi",
                )

        # Group by mmsi, segment_id and collect token arrays
        tracks = []
        for (mmsi, _seg_id), group in df.group_by([self.config.mmsi_col, "segment_id"]):
            tracks.append(
                TokenizedTrack(
                    mmsi=int(mmsi),
                    lat_tokens=group["lat_token"].to_numpy(dtype=np.int32),
                    lon_tokens=group["lon_token"].to_numpy(dtype=np.int32),
                    sog_tokens=group["sog_token"].to_numpy(dtype=np.int32),
                    cog_tokens=group["cog_token"].to_numpy(dtype=np.int32),
                    timestamps=group[self.config.timestamp_col].to_numpy(),
                )
            )

        return tracks
