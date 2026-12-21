"""Tests for Polars lazy feature loaders."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import polars as pl
import pytest
from ml.features import FeatureLoader, LazyFeatureConfig, LazyScanError


def test_lazy_feature_config_defaults() -> None:
    """Test LazyFeatureConfig default values."""
    config = LazyFeatureConfig()
    assert config.batch_size == 128_000
    assert config.parallel is True


def test_lazy_feature_config_custom() -> None:
    """Test LazyFeatureConfig with custom values."""
    config = LazyFeatureConfig(batch_size=64_000, parallel=False)
    assert config.batch_size == 64_000
    assert config.parallel is False


def test_feature_loader_default_config() -> None:
    """Test FeatureLoader with default config."""
    loader = FeatureLoader()
    assert loader._config is not None


def test_feature_loader_custom_config() -> None:
    """Test FeatureLoader with custom config."""
    from pathlib import Path

    config = LazyFeatureConfig(batch_size=64_000)
    loader = FeatureLoader(config=config)
    assert loader._config.batch_size == 64_000


def test_feature_loader_no_lazy_frame_raises() -> None:
    """Test FeatureLoader raises LazyScanError when no lazy frame loaded."""
    loader = FeatureLoader()
    assert loader.lazy_frame is None
    with pytest.raises(LazyScanError, match="No lazy frame loaded"):
        loader.collect()
    with pytest.raises(LazyScanError, match="No lazy frame loaded"):
        loader.with_columns("x")
    with pytest.raises(LazyScanError, match="No lazy frame loaded"):
        loader.filter(pl.col("x") > 0)
    with pytest.raises(LazyScanError, match="No lazy frame loaded"):
        loader.select("x")
    with pytest.raises(LazyScanError, match="No lazy frame loaded"):
        loader.collect_streaming()
    with pytest.raises(LazyScanError, match="No lazy frame loaded"):
        loader.fetch(n=5)
    with pytest.raises(LazyScanError, match="No lazy frame loaded"):
        loader.get_schema()


def test_feature_loader_scan_csv_glob(tmp_path: Path) -> None:
    """Test FeatureLoader scan_csv with glob parameter."""
    import polars as pl

    csv_path = tmp_path / "test.csv"
    csv_path.write_text("id,name\n1,foo\n2,bar\n")

    loader = FeatureLoader()
    result = loader.scan_csv(str(csv_path), glob=False)
    assert result._lf is not None

    loader2 = FeatureLoader()
    result2 = loader2.scan_csv(str(tmp_path / "*.csv"), glob=True)
    assert result2._lf is not None


def test_feature_loader_scan_parquet() -> None:
    """Test FeatureLoader scan_parquet."""
    import polars as pl

    with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as f:
        import duckdb

        conn = duckdb.connect()
        conn.execute("CREATE TABLE test AS SELECT 1 AS id, 'a' AS name")
        conn.execute(f"COPY test TO '{f.name}' (FORMAT PARQUET)")
        conn.close()

    loader = FeatureLoader()
    result = loader.scan_parquet(f.name)
    assert result._lf is not None


def test_feature_loader_scan_parquet_glob() -> None:
    """Test FeatureLoader scan_parquet with glob parameter."""
    import polars as pl

    with tempfile.TemporaryDirectory() as tmp_dir:
        import duckdb

        conn = duckdb.connect()
        conn.execute("CREATE TABLE test AS SELECT 1 AS id, 'a' AS name")
        conn.execute(f"COPY test TO '{tmp_dir}/test.parquet' (FORMAT PARQUET)")
        conn.close()

        loader = FeatureLoader()
        result = loader.scan_parquet(f"{tmp_dir}/*.parquet", glob=True)
        assert result._lf is not None


def test_feature_loader_scan_csv() -> None:
    """Test FeatureLoader scan_csv."""
    import tempfile

    import polars as pl

    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
        f.write("id,name\n1,foo\n2,bar\n")
        csv_path = f.name

    try:
        loader = FeatureLoader()
        result = loader.scan_csv(csv_path)
        assert result._lf is not None
    finally:
        import os

        Path(csv_path).unlink()


def test_feature_loader_with_columns() -> None:
    """Test FeatureLoader with_columns method."""
    import tempfile

    import polars as pl

    with tempfile.NamedTemporaryFile(mode="w", suffix=".parquet", delete=False) as f:
        import duckdb

        conn = duckdb.connect()
        conn.execute("CREATE TABLE test AS SELECT 1 AS id, 'a' AS name, 10.0 AS val")
        conn.execute(f"COPY test TO '{f.name}' (FORMAT PARQUET)")
        conn.close()

    try:
        loader = FeatureLoader()
        loader.scan_parquet(f.name)
        result = loader.with_columns(pl.col("val").cast(pl.Float64))
        assert result._lf is not None
    finally:
        Path(f.name).unlink()


def test_feature_loader_filter() -> None:
    """Test FeatureLoader filter method."""
    import tempfile

    import polars as pl

    with tempfile.NamedTemporaryFile(mode="w", suffix=".parquet", delete=False) as f:
        import duckdb

        conn = duckdb.connect()
        conn.execute("CREATE TABLE test AS SELECT 1 AS id, 'a' AS name, 5.0 AS val")
        conn.execute(f"COPY test TO '{f.name}' (FORMAT PARQUET)")
        conn.close()

    try:
        loader = FeatureLoader()
        loader.scan_parquet(f.name)
        result = loader.filter(pl.col("val") > 3.0)
        df = result.collect()
        assert len(df) == 1
    finally:
        Path(f.name).unlink()


def test_feature_loader_select() -> None:
    """Test FeatureLoader select method."""
    import tempfile

    import polars as pl

    with tempfile.NamedTemporaryFile(mode="w", suffix=".parquet", delete=False) as f:
        import duckdb

        conn = duckdb.connect()
        conn.execute("CREATE TABLE test AS SELECT 1 AS id, 'a' AS name, 10.0 AS val, 20.0 AS other")
        conn.execute(f"COPY test TO '{f.name}' (FORMAT PARQUET)")
        conn.close()

    try:
        loader = FeatureLoader()
        loader.scan_parquet(f.name)
        result = loader.select("id", "val")
        df = result.collect()
        assert set(df.columns) == {"id", "val"}
    finally:
        Path(f.name).unlink()


def test_feature_loader_fetch() -> None:
    """Test FeatureLoader fetch method."""
    import tempfile

    import polars as pl

    with tempfile.NamedTemporaryFile(mode="w", suffix=".parquet", delete=False) as f:
        import duckdb

        conn = duckdb.connect()
        conn.execute("CREATE TABLE test AS SELECT 1 AS id, 'a' AS name, 10.0 AS val, 20.0 AS other")
        conn.execute(f"COPY test TO '{f.name}' (FORMAT PARQUET)")
        conn.close()

    try:
        loader = FeatureLoader()
        loader.scan_parquet(f.name)
        result = loader.fetch(n=1)
        assert len(result) <= 1
    finally:
        Path(f.name).unlink()


def test_feature_loader_collect() -> None:
    """Test FeatureLoader collect method."""
    import tempfile

    import polars as pl

    with tempfile.NamedTemporaryFile(mode="w", suffix=".parquet", delete=False) as f:
        import duckdb

        conn = duckdb.connect()
        conn.execute("CREATE TABLE test AS SELECT 1 AS id, 'a' AS name, 10.0 AS val")
        conn.execute(f"COPY test TO '{f.name}' (FORMAT PARQUET)")
        conn.close()

    try:
        loader = FeatureLoader()
        loader.scan_parquet(f.name)
        df = loader.collect()
        assert df is not None
        assert len(df) == 1
    finally:
        Path(f.name).unlink()


def test_feature_loader_collect_streaming() -> None:
    """Test FeatureLoader collect_streaming method."""
    import tempfile

    import polars as pl

    with tempfile.NamedTemporaryFile(mode="w", suffix=".parquet", delete=False) as f:
        import duckdb

        conn = duckdb.connect()
        conn.execute("CREATE TABLE test AS SELECT 1 AS id, 'a' AS name, 10.0 AS val")
        conn.execute(f"COPY test TO '{f.name}' (FORMAT PARQUET)")
        conn.close()

    try:
        loader = FeatureLoader()
        loader.scan_parquet(f.name)
        df = loader.collect_streaming()
        assert df is not None
    finally:
        Path(f.name).unlink()


def test_feature_loader_get_schema() -> None:
    """Test FeatureLoader get_schema method."""
    import tempfile

    import polars as pl

    with tempfile.NamedTemporaryFile(mode="w", suffix=".parquet", delete=False) as f:
        import duckdb

        conn = duckdb.connect()
        conn.execute("CREATE TABLE test AS SELECT 1 AS id, 'a' AS name, 10.0 AS val")
        conn.execute(f"COPY test TO '{f.name}' (FORMAT PARQUET)")
        conn.close()

    try:
        loader = FeatureLoader()
        loader.scan_parquet(f.name)
        schema = loader.get_schema()
        assert schema is not None
        assert "id" in schema
    finally:
        Path(f.name).unlink()
