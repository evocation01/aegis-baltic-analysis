"""Tests for exporter module."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import duckdb
import polars as pl
import pytest
from ml.exporter import (
    ExportOptions,
    ExportResult,
    ParquetExporter,
    SarChipsOptions,
    _estimate_size_mb,
    _generate_sar_chip,
    _write_ownership_json,
    write_static_bundle,
)


def test_export_options_defaults() -> None:
    """Test ExportOptions default values."""
    opts = ExportOptions()
    assert opts.compression == "zstd"
    assert opts.hive_partitioning is True
    assert opts.chunk_mb == 10


def test_export_options_custom() -> None:
    """Test ExportOptions with custom values."""
    opts = ExportOptions(compression="lz4", hive_partitioning=False, chunk_mb=5)
    assert opts.compression == "lz4"
    assert opts.hive_partitioning is False
    assert opts.chunk_mb == 5


def test_sar_chips_options_defaults() -> None:
    """Test SarChipsOptions default values."""
    opts = SarChipsOptions()
    assert opts.chip_size == 256
    assert opts.dtypes is None
    assert opts.crs == "EPSG:4326"


def test_parquet_exporter_init() -> None:
    """Test ParquetExporter initialization."""
    exporter = ParquetExporter()
    assert exporter._options.compression == "zstd"

    custom_opts = ExportOptions(compression="lz4")
    exporter2 = ParquetExporter(custom_opts)
    assert exporter2._options.compression == "lz4"


def test_parquet_exporter_export_dataframe(tmp_path: Path) -> None:
    """Test exporting a Polars DataFrame."""
    df = pl.DataFrame({"a": [1, 2, 3], "b": [4.0, 5.0, 6.0]})
    out_path = tmp_path / "test.parquet"

    exporter = ParquetExporter(ExportOptions(compression="zstd"))
    result = exporter.export_dataframe(df, out_path)

    assert result == out_path
    assert out_path.exists()

    # Verify data can be read back
    read_df = pl.read_parquet(out_path)
    assert read_df.shape == (3, 2)


def test_parquet_exporter_export_lazyframe(tmp_path: Path) -> None:
    """Test exporting a Polars LazyFrame."""
    lf = pl.LazyFrame({"a": [1, 2], "b": [3.0, 4.0]})
    out_path = tmp_path / "test_lazy.parquet"

    exporter = ParquetExporter()
    result = exporter.export_lazyframe(lf, out_path)

    assert result == out_path
    assert out_path.exists()

    read_df = pl.read_parquet(out_path)
    assert read_df.shape == (2, 2)


def test_parquet_exporter_export_relation(tmp_path: Path) -> None:
    """Test exporting a DuckDB relation."""
    conn = duckdb.connect()
    conn.execute("CREATE TABLE test (a INTEGER, b DOUBLE, c TEXT)")
    conn.execute("INSERT INTO test VALUES (1, 1.0, 'x'), (2, 2.0, 'y')")
    relation = conn.table("test")

    # Without partition_by
    out_path1 = tmp_path / "test_duckdb1.parquet"
    exporter = ParquetExporter()
    result1 = exporter.export_relation(relation, out_path1)
    assert result1 == out_path1
    assert out_path1.exists()

    # With partition_by
    out_path2 = tmp_path / "test_duckdb2.parquet"
    result2 = exporter.export_relation(relation, out_path2, partition_by=["c"])
    assert result2 == out_path2
    assert out_path2.exists()


def test_estimate_size_mb_file(tmp_path: Path) -> None:
    """Test _estimate_size_mb for a file."""
    test_file = tmp_path / "test.txt"
    test_file.write_text("x" * 1024 * 1024)  # 1 MB

    size = _estimate_size_mb(test_file)
    assert abs(size - 1.0) < 0.01


def test_estimate_size_mb_dir(tmp_path: Path) -> None:
    """Test _estimate_size_mb for a directory."""
    subdir = tmp_path / "sub"
    subdir.mkdir()
    (subdir / "a.txt").write_text("x" * 512 * 1024)  # 0.5 MB
    (subdir / "b.txt").write_text("x" * 512 * 1024)  # 0.5 MB

    size = _estimate_size_mb(tmp_path)
    assert abs(size - 1.0) < 0.01


def test_estimate_size_mb_nonexistent(tmp_path: Path) -> None:
    """Test _estimate_size_mb for non-existent path."""
    size = _estimate_size_mb(tmp_path / "nonexistent")
    assert size == 0.0


def test_write_ownership_json(tmp_path: Path) -> None:
    """Test writing ownership JSON."""
    records = [{"lei": "123", "name": "Test Corp"}, {"lei": "456", "name": "Another"}]
    out_path = tmp_path / "ownership.json"

    result = _write_ownership_json(records, out_path)

    assert result == out_path
    assert out_path.exists()

    with out_path.open() as f:
        data = json.load(f)
    assert data == records


def test_generate_sar_chip() -> None:
    """Test SAR chip metadata generation."""
    chip = _generate_sar_chip(lon=10.0, lat=55.0, chip_size=256, dt="VV")

    assert chip["chip_id"] == "chip_10.000_55.000"
    assert chip["lon"] == 10.0
    assert chip["lat"] == 55.0
    assert chip["dt"] == "VV"
    assert chip["crs"] == "EPSG:4326"
    assert chip["chip_size"] == 256
    assert "backscatter_db" in chip
    assert isinstance(chip["backscatter_db"], float)


def test_write_static_bundle_basic(tmp_path: Path) -> None:
    """Test basic static bundle generation."""
    tracks = pl.DataFrame({
        "timestamp": ["2024-01-01T00:00:00", "2024-01-01T01:00:00"],
        "lat": [55.0, 55.1],
        "lon": [10.0, 10.1],
        "sog": [10.0, 10.5],
        "cog": [90.0, 95.0],
        "mmsi": [123456789, 123456789],
        "year": [2024, 2024],
        "month": [1, 1],
        "day": [1, 1],
    })
    alerts = pl.DataFrame({"alert_id": ["A1"], "severity": ["high"]})
    cables = pl.DataFrame({"cable_id": ["C1"], "name": ["Test Cable"]})
    ownership = [{"lei": "123", "name": "Test"}]

    result = write_static_bundle(
        tracks_df=tracks,
        alerts_df=alerts,
        cables_df=cables,
        ownership_records=ownership,
        export_dir=tmp_path / "data",
    )

    assert isinstance(result, ExportResult)
    assert result.tracks_parquet.exists()
    assert result.alerts_parquet.exists()
    assert result.cables_parquet.exists()
    assert result.ownership_json.exists()
    assert result.sar_chips_dir.exists()
    assert result.total_size_mb >= 0

    # Verify default chips created (5 default chokepoints)
    chip_files = list(result.sar_chips_dir.glob("*.json"))
    assert len(chip_files) == 5


def test_write_static_bundle_custom_chips(tmp_path: Path) -> None:
    """Test static bundle with custom SAR chips."""
    tracks = pl.DataFrame({
        "timestamp": ["2024-01-01T00:00:00"],
        "lat": [55.0],
        "lon": [10.0],
        "sog": [10.0],
        "cog": [90.0],
        "mmsi": [123456789],
        "year": [2024],
        "month": [1],
        "day": [1],
    })
    alerts = pl.DataFrame({"alert_id": ["A1"], "severity": ["high"]})
    cables = pl.DataFrame({"cable_id": ["C1"], "name": ["Test Cable"]})
    ownership = [{"lei": "123", "name": "Test"}]
    custom_chips = [(15.0, 55.0), (20.0, 60.0)]

    result = write_static_bundle(
        tracks_df=tracks,
        alerts_df=alerts,
        cables_df=cables,
        ownership_records=ownership,
        export_dir=tmp_path / "data",
        sar_chips=custom_chips,
    )

    chip_files = list(result.sar_chips_dir.glob("*.json"))
    assert len(chip_files) == 2


def test_write_static_bundle_no_partition_cols(tmp_path: Path) -> None:
    """Test bundle when tracks_df lacks partition columns."""
    tracks = pl.DataFrame({
        "timestamp": ["2024-01-01T00:00:00"],
        "lat": [55.0],
        "lon": [10.0],
        "sog": [10.0],
        "cog": [90.0],
        "mmsi": [123456789],  # No year/month/day columns
    })
    alerts = pl.DataFrame({"alert_id": ["A1"]})
    cables = pl.DataFrame({"cable_id": ["C1"]})
    ownership = [{"lei": "123"}]

    result = write_static_bundle(
        tracks_df=tracks,
        alerts_df=alerts,
        cables_df=cables,
        ownership_records=ownership,
        export_dir=tmp_path / "data",
        options=ExportOptions(hive_partitioning=True),
    )

    assert result.tracks_parquet.exists()


def test_write_static_bundle_size_adjustment(tmp_path: Path) -> None:
    """Test size measurement path in write_static_bundle."""
    n = 100
    tracks = pl.DataFrame({
        "timestamp": [f"2024-01-01T{i:02d}:00:00" for i in range(n)],
        "lat": [55.0 + i * 0.001 for i in range(n)],
        "lon": [10.0 + i * 0.001 for i in range(n)],
        "sog": [10.0 + i * 0.01 for i in range(n)],
        "cog": [90.0 + i for i in range(n)],
        "mmsi": [123456789] * n,
        "year": [2024] * n,
        "month": [1] * n,
        "day": [1] * n,
    })
    alerts = pl.DataFrame({"alert_id": [f"A{i}" for i in range(n)], "severity": ["high"] * n})
    cables = pl.DataFrame({
        "cable_id": [f"C{i}" for i in range(n)],
        "name": [f"Cable {i}" for i in range(n)],
    })
    ownership = [{"lei": f"LEI{i}"} for i in range(100)]

    result = write_static_bundle(
        tracks_df=tracks,
        alerts_df=alerts,
        cables_df=cables,
        ownership_records=ownership,
        export_dir=tmp_path / "data",
        options=ExportOptions(compression="lz4", chunk_mb=1),
    )

    assert isinstance(result, ExportResult)
    assert result.total_size_mb < 50.0
    assert result.tracks_parquet.exists()


def test_export_result_dataclass() -> None:
    """Test ExportResult dataclass creation."""
    result = ExportResult(
        tracks_parquet=Path("a.parquet"),
        alerts_parquet=Path("b.parquet"),
        cables_parquet=Path("c.parquet"),
        ownership_json=Path("d.json"),
        sar_chips_dir=Path("chips"),
        total_size_mb=10.5,
    )
    assert result.total_size_mb == 10.5
