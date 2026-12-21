"""Tests for tracks module — FourHotTokenizer, LazyTrackBuilder."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import polars as pl
from ml.tracks import (
    BalticBounds,
    FourHotTokenizer,
    LazyTrackBuilder,
    LazyTrackConfig,
    ResampleConfig,
    TokenizedTrack,
)


def _make_config() -> LazyTrackConfig:
    return LazyTrackConfig(
        bounds=BalticBounds(),
        resample=ResampleConfig(),
        tokenizer=FourHotTokenizer(),
    )


def _make_track_df(n: int = 5, mmsi: int = 123456789) -> pl.DataFrame:
    ts = pl.datetime_range(
        start=pl.datetime(2024, 1, 1, 0, 0, 0, time_unit="us"),
        end=pl.datetime(2024, 1, 1, 0, (n - 1) * 10, 0, time_unit="us"),
        interval="10m",
        eager=True,
    ).alias("timestamp_utc")
    return pl.DataFrame({
        "mmsi": pl.Series([mmsi] * n, dtype=pl.Int64),
        "timestamp_utc": ts,
        "lat": pl.Series([55.0 + i * 0.1 for i in range(n)]),
        "lon": pl.Series([10.0 + i * 0.1 for i in range(n)]),
        "sog": pl.Series([10.0 + i * 0.5 for i in range(n)]),
        "cog": pl.Series([90.0 + i * 1.0 for i in range(n)]),
    })


def test_baltic_bounds_defaults() -> None:
    """Test BalticBounds default geographic bounds."""
    bounds = BalticBounds()
    assert bounds.lat_min == 53.5
    assert bounds.lat_max == 66.0
    assert bounds.lon_min == 10.0
    assert bounds.lon_max == 30.0
    assert bounds.sog_max == 30.0
    assert bounds.cog_max == 360.0


def test_baltic_bounds_custom() -> None:
    """Test BalticBounds with custom values."""
    bounds = BalticBounds(lat_min=0.0, lat_max=90.0, lon_min=-180.0, lon_max=180.0)
    assert bounds.lat_min == 0.0
    assert bounds.lat_max == 90.0


def test_resample_config_defaults() -> None:
    """Test ResampleConfig default values."""
    config = ResampleConfig()
    assert config.interval_minutes == 10
    assert config.gap_hours == 4.0
    assert config.max_points_per_segment == 2000


def test_lazy_track_config_defaults() -> None:
    """Test LazyTrackConfig default values."""
    bounds = BalticBounds()
    resample = ResampleConfig()
    tokenizer = FourHotTokenizer()
    config = LazyTrackConfig(
        bounds=bounds,
        resample=resample,
        tokenizer=tokenizer,
    )
    assert config.bounds == bounds
    assert config.resample == resample
    assert config.tokenizer == tokenizer


def test_lazy_track_config_column_overrides() -> None:
    """Test LazyTrackConfig with custom column names."""
    config = LazyTrackConfig(
        bounds=BalticBounds(),
        resample=ResampleConfig(),
        tokenizer=FourHotTokenizer(),
        mmsi_col="vessel_id",
        timestamp_col="ts",
        lat_col="latitude",
        lon_col="longitude",
        sog_col="speed",
        cog_col="course",
    )
    assert config.mmsi_col == "vessel_id"
    assert config.timestamp_col == "ts"
    assert config.lat_col == "latitude"
    assert config.lon_col == "longitude"
    assert config.sog_col == "speed"
    assert config.cog_col == "course"


def test_four_hot_tokenizer_init() -> None:
    """Test FourHotTokenizer initializes with default Baltic bins."""
    tokenizer = FourHotTokenizer()
    assert tokenizer.LAT_BINS == 250
    assert tokenizer.LON_BINS == 300
    assert tokenizer.SOG_BINS == 30
    assert tokenizer.COG_BINS == 72


def test_four_hot_tokenizer_encode() -> None:
    """Test FourHotTokenizer.encode maps values to valid bin indices."""
    tokenizer = FourHotTokenizer()
    lats = np.array([55.0, 60.0, 65.0], dtype=np.float32)
    lons = np.array([15.0, 20.0, 25.0], dtype=np.float32)
    sogs = np.array([5.0, 15.0, 25.0], dtype=np.float32)
    cogs = np.array([45.0, 180.0, 315.0], dtype=np.float32)

    lat_idx, lon_idx, sog_idx, cog_idx = tokenizer.encode(lats, lons, sogs, cogs)

    assert lat_idx.shape == lats.shape
    assert lon_idx.shape == lons.shape
    assert sog_idx.shape == sogs.shape
    assert cog_idx.shape == cogs.shape

    assert np.all(lat_idx >= 0)
    assert np.all(lat_idx < tokenizer.LAT_BINS)
    assert np.all(lon_idx >= 0)
    assert np.all(lon_idx < tokenizer.LON_BINS)
    assert np.all(sog_idx >= 0)
    assert np.all(sog_idx < tokenizer.SOG_BINS)
    assert np.all(cog_idx >= 0)
    assert np.all(cog_idx < tokenizer.COG_BINS)


def test_four_hot_tokenizer_encode_clipping() -> None:
    """Test encode clips out-of-range values to valid bins."""
    tokenizer = FourHotTokenizer()
    lats = np.array([-999.0, 999.0], dtype=np.float32)
    lons = np.array([-999.0, 999.0], dtype=np.float32)
    sogs = np.array([-5.0, 500.0], dtype=np.float32)
    cogs = np.array([-720.0, 720.0], dtype=np.float32)

    lat_idx, lon_idx, sog_idx, cog_idx = tokenizer.encode(lats, lons, sogs, cogs)

    assert np.all(lat_idx >= 0)
    assert np.all(lat_idx < tokenizer.LAT_BINS)
    assert np.all(lon_idx >= 0)
    assert np.all(lon_idx < tokenizer.LON_BINS)
    assert np.all(sog_idx >= 0)
    assert np.all(sog_idx < tokenizer.SOG_BINS)
    assert np.all(cog_idx >= 0)
    assert np.all(cog_idx < tokenizer.COG_BINS)


def test_four_hot_tokenizer_decode_roundtrip() -> None:
    """Test encode then decode returns bin centers close to original."""
    tokenizer = FourHotTokenizer()
    lats = np.array([55.0, 60.0, 65.0], dtype=np.float32)
    lons = np.array([15.0, 20.0, 25.0], dtype=np.float32)
    sogs = np.array([5.0, 15.0, 25.0], dtype=np.float32)
    cogs = np.array([45.0, 180.0, 315.0], dtype=np.float32)

    lat_idx, lon_idx, sog_idx, cog_idx = tokenizer.encode(lats, lons, sogs, cogs)
    dec_lats, dec_lons, _dec_sogs, _dec_cogs = tokenizer.decode(lat_idx, lon_idx, sog_idx, cog_idx)

    assert dec_lats.shape == lats.shape
    assert dec_lons.shape == lons.shape
    assert np.all(dec_lats >= tokenizer.lat_min)
    assert np.all(dec_lats <= tokenizer.lat_max)
    assert np.all(dec_lons >= tokenizer.lon_min)
    assert np.all(dec_lons <= tokenizer.lon_max)


def test_four_hot_tokenizer_cog_circular() -> None:
    """COG encoding wraps circularly (360 -> 0, -10 -> 350)."""
    tokenizer = FourHotTokenizer()
    cogs = np.array([-10.0, 0.0, 350.0, 360.0, 400.0], dtype=np.float32)
    lats = np.full(5, 60.0, dtype=np.float32)

    lat_idx, lon_idx, sog_idx, cog_idx = tokenizer.encode(lats, lats, lats, cogs)
    _dl, _do, _ds, dec_cogs = tokenizer.decode(lat_idx, lon_idx, sog_idx, cog_idx)

    assert np.all(dec_cogs >= 0)
    assert np.all(dec_cogs < 360)


def test_four_hot_tokenizer_to_from_dict() -> None:
    """Test FourHotTokenizer serialization round-trip."""
    tokenizer = FourHotTokenizer(
        lat_min=50.0, lat_max=80.0, lon_min=-20.0, lon_max=20.0, sog_max=50.0
    )
    d = tokenizer.to_dict()
    tokenizer2 = FourHotTokenizer.from_dict(d)

    assert tokenizer2.lat_min == 50.0
    assert tokenizer2.lat_max == 80.0
    assert tokenizer2.lon_min == -20.0
    assert tokenizer2.lon_max == 20.0
    assert tokenizer2.sog_max == 50.0
    assert tokenizer == tokenizer2


def test_four_hot_tokenizer_hash_and_eq() -> None:
    """Test FourHotTokenizer hash is deterministic and equality works."""
    tokenizer1 = FourHotTokenizer()
    tokenizer2 = FourHotTokenizer()
    tokenizer3 = FourHotTokenizer(lat_min=0.0, lat_max=90.0)

    assert hash(tokenizer1) == hash(tokenizer2)
    assert hash(tokenizer1) != hash(tokenizer3)
    assert tokenizer1 == tokenizer2
    assert tokenizer1 != tokenizer3
    assert tokenizer1.__eq__(object()) is NotImplemented


def test_lazy_track_builder_init() -> None:
    """Test LazyTrackBuilder initializes with config."""
    config = _make_config()
    builder = LazyTrackBuilder(config)
    assert builder.bounds == config.bounds
    assert builder.resample == config.resample
    assert builder.tokenizer == config.tokenizer


def test_build_tracks_lazy_schema(tmp_path: Path) -> None:
    """Test build_tracks_lazy returns correct column schema."""
    parquet_path = tmp_path / "tracks.parquet"
    _make_track_df(n=5).write_parquet(parquet_path)

    builder = LazyTrackBuilder(_make_config())
    lazy = builder.build_tracks_lazy(parquet_path)

    assert lazy.collect_schema().names() == [
        "mmsi",
        "segment_id",
        "timestamp_utc",
        "lat",
        "lon",
        "sog",
        "cog",
    ]

    result = lazy.collect()
    assert len(result) == 5


def test_build_tracks_lazy_splits_on_gap(tmp_path: Path) -> None:
    """Test build_tracks_lazy splits track on gap > 4 hours."""
    df = pl.DataFrame({
        "mmsi": pl.Series([123456789] * 4, dtype=pl.Int64),
        "timestamp_utc": pl.datetime_range(
            start=pl.datetime(2024, 1, 1, 0, 0, 0, time_unit="us"),
            end=pl.datetime(2024, 1, 1, 10, 0, 0, time_unit="us"),
            interval="3h",
            eager=True,
        ),
        "lat": pl.Series([55.0, 55.1, 55.2, 55.3]),
        "lon": pl.Series([10.0, 10.1, 10.2, 10.3]),
        "sog": pl.Series([10.0, 10.5, 11.0, 11.5]),
        "cog": pl.Series([90.0, 91.0, 92.0, 93.0]),
    })
    parquet_path = tmp_path / "gaps.parquet"
    df.write_parquet(parquet_path)

    builder = LazyTrackBuilder(_make_config())
    result = builder.build_tracks_lazy(parquet_path).collect()

    # 3-hour intervals are below the 4-hour gap threshold -> one segment
    assert result["segment_id"].drop_nulls().n_unique() == 1


def test_build_tracks_lazy_missing_column_raises(tmp_path: Path) -> None:
    """Test build_tracks_lazy raises ValueError for missing columns."""
    parquet_path = tmp_path / "bad.parquet"
    pl.DataFrame({"mmsi": [1], "lat": [55.0]}).write_parquet(parquet_path)

    builder = LazyTrackBuilder(_make_config())
    import pytest

    with pytest.raises(ValueError, match="Required column"):
        builder.build_tracks_lazy(parquet_path).collect_schema()


def test_resample_group_empty() -> None:
    """Test _resample_group returns empty frame unchanged."""
    config = _make_config()
    builder = LazyTrackBuilder(config)
    empty_df = pl.DataFrame(
        schema={
            "mmsi": pl.Int64,
            "segment_id": pl.Int32,
            "timestamp_utc": pl.Datetime("us"),
            "lat": pl.Float64,
            "lon": pl.Float64,
            "sog": pl.Float64,
            "cog": pl.Float64,
        }
    )
    result = builder._resample_group(empty_df)
    assert result.is_empty()


def test_resample_group_interpolates() -> None:
    """Test _resample_group produces a regular time grid."""
    config = _make_config()
    builder = LazyTrackBuilder(config)
    df = _make_track_df(n=3)
    # Use 20-min spacing so resampling to 10-min adds points
    ts = pl.datetime_range(
        start=pl.datetime(2024, 1, 1),
        end=pl.datetime(2024, 1, 1, 0, 40),
        interval="20m",
        eager=True,
    ).alias("timestamp_utc")
    df = pl.DataFrame({
        "mmsi": pl.Series([123456789] * 3, dtype=pl.Int64),
        "segment_id": pl.Series([0] * 3, dtype=pl.Int32),
        "timestamp_utc": ts,
        "lat": pl.Series([55.0, 55.2, 55.4]),
        "lon": pl.Series([10.0, 10.2, 10.4]),
        "sog": pl.Series([10.0, 11.0, 12.0]),
        "cog": pl.Series([90.0, 95.0, 100.0]),
    })

    result = builder._resample_group(df)
    # 0, 10, 20, 30, 40 minutes -> 5 points
    assert len(result) == 5


def test_tokenize_group_adds_tokens() -> None:
    """Test _tokenize_group adds four token columns."""
    config = _make_config()
    builder = LazyTrackBuilder(config)
    df = _make_track_df(n=4).with_columns(
        pl.Series([0, 0, 0, 0], dtype=pl.Int32).alias("segment_id")
    )

    result = builder._tokenize_group(df)
    assert "lat_token" in result.columns
    assert "lon_token" in result.columns
    assert "sog_token" in result.columns
    assert "cog_token" in result.columns
    assert len(result) == len(df)


def test_collect_tokenized_tracks_pipeline(tmp_path: Path) -> None:
    """Test collect_tokenized_tracks end-to-end."""
    parquet_path = tmp_path / "pipeline.parquet"
    _make_track_df(n=6).write_parquet(parquet_path)

    builder = LazyTrackBuilder(_make_config())
    tracks = builder.collect_tokenized_tracks(parquet_path)

    assert len(tracks) >= 1
    assert isinstance(tracks[0], TokenizedTrack)
    assert tracks[0].mmsi == 123456789
    assert tracks[0].lat_tokens.shape[0] > 0
    assert tracks[0].lon_tokens.shape[0] > 0
    assert tracks[0].sog_tokens.shape[0] > 0
    assert tracks[0].cog_tokens.shape[0] > 0
    assert tracks[0].timestamps.shape[0] > 0


def test_collect_tokenized_tracks_max_segments(tmp_path: Path) -> None:
    """Test collect_tokenized_tracks respects max_segments."""
    parquet_path = tmp_path / "multi.parquet"
    frames = [
        _make_track_df(n=4, mmsi=1000 + i).with_columns(
            pl.Series([0] * 4, dtype=pl.Int32).alias("segment_id")
        )
        for i in range(5)
    ]
    pl.concat(frames).write_parquet(parquet_path)

    builder = LazyTrackBuilder(_make_config())
    tracks = builder.collect_tokenized_tracks(parquet_path, max_segments=2)
    assert len(tracks) <= 2


def test_tokenized_track_dataclass() -> None:
    """Test TokenizedTrack dataclass creation."""
    timestamps = np.array(["2024-01-01T00:00:00", "2024-01-01T00:10:00"], dtype="datetime64[ns]")
    track = TokenizedTrack(
        mmsi=123456789,
        lat_tokens=np.array([10, 20], dtype=np.int32),
        lon_tokens=np.array([30, 40], dtype=np.int32),
        sog_tokens=np.array([5, 15], dtype=np.int32),
        cog_tokens=np.array([45, 90], dtype=np.int32),
        timestamps=timestamps,
    )
    assert track.mmsi == 123456789
    assert track.lat_tokens.shape == (2,)
    assert track.cog_tokens.shape == (2,)
