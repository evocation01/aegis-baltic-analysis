"""Tests for the Ingest streaming pipeline."""

from __future__ import annotations

import tempfile
from pathlib import Path

from ingest.streaming import PipelineConfig, PipelineError, StreamingPipeline


def test_pipeline_config_defaults() -> None:
    """Test PipelineConfig default values."""
    config = PipelineConfig()
    assert config.memory_limit == "6GB"
    assert config.temp_directory is None
    assert config.preserve_insertion_order is False


def test_pipeline_config_custom() -> None:
    """Test PipelineConfig with custom values."""
    config = PipelineConfig(
        memory_limit="4GB",
        temp_directory=tempfile.mkdtemp(),
        preserve_insertion_order=True,
    )
    assert config.memory_limit == "4GB"
    assert config.temp_directory is not None
    assert config.preserve_insertion_order is True


def test_pipeline_error_message() -> None:
    """Test PipelineError formats correctly."""
    error = PipelineError("test error")
    assert "test error" in str(error)


def test_streaming_pipeline_init() -> None:
    """Test StreamingPipeline initialization."""
    pipeline = StreamingPipeline()
    assert pipeline._config is not None


def test_streaming_pipeline_init_with_config() -> None:
    """Test StreamingPipeline with custom config."""
    from pathlib import Path

    config = PipelineConfig(memory_limit="4GB", temp_directory=tempfile.mkdtemp())
    pipeline = StreamingPipeline(config=config)
    assert pipeline._config.memory_limit == "4GB"


def test_streaming_pipeline_connection_creation() -> None:
    """Test StreamingPipeline creates DuckDB connection."""
    pipeline = StreamingPipeline()
    conn = pipeline.connection
    assert conn is not None


def test_streaming_pipeline_sets_memory_limit() -> None:
    """Test StreamingPipeline sets DuckDB memory limit."""
    from ingest.streaming import PipelineConfig

    config = PipelineConfig(memory_limit="2GB")
    pipeline = StreamingPipeline(config=config)
    conn = pipeline.connection
    result = conn.execute(
        "SELECT value FROM duckdb_settings() WHERE name = 'memory_limit'"
    ).fetchall()
    assert len(result) == 1
    assert result[0][0] is not None


def test_streaming_pipeline_csv_streaming() -> None:
    """Test StreamingPipeline streams CSV data."""
    import duckdb

    # Create a temp CSV file
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
        f.write("id,name,value\n1,foo,10.0\n2,bar,20.0\n3,baz,30.0\n")
        csv_path = f.name

    try:
        pipeline = StreamingPipeline()
        result = pipeline.stream_csv(csv_path)
        assert result is not None
        assert len(result) == 3
    finally:
        import os

        Path(csv_path).unlink()


def test_streaming_pipeline_parquet_streaming() -> None:
    """Test StreamingPipeline streams Parquet data."""
    import duckdb

    # Create a temp Parquet file
    with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as f:
        parquet_path = f.name

    try:
        pipeline = StreamingPipeline()
        conn = pipeline.connection
        conn.execute(f"COPY (SELECT 1 AS id) TO '{parquet_path}' (FORMAT PARQUET)").fetchall()
        recon = pipeline.stream_parquet(parquet_path)
        assert recon is not None
    finally:
        import os

        Path(parquet_path).unlink()


def test_streaming_pipeline_execute_streaming() -> None:
    """Test StreamingPipeline executes streaming SQL."""
    pipeline = StreamingPipeline()
    result = pipeline.execute_streaming("SELECT 42 AS value")
    assert result is not None
    assert result.fetchone()[0] == 42


def test_streaming_pipeline_create_view() -> None:
    """Test StreamingPipeline creates a view."""
    pipeline = StreamingPipeline()
    pipeline.create_view("test_view", "SELECT 1 AS val")
    result = pipeline.connection.execute("SELECT * FROM test_view").fetchall()
    assert result == [(1,)]


def test_streaming_pipeline_close() -> None:
    """Test StreamingPipeline closes connection."""
    pipeline = StreamingPipeline()
    pipeline.close()
    assert pipeline._conn is None


def test_streaming_pipeline_context_manager() -> None:
    """Test StreamingPipeline works as context manager."""
    pipeline = StreamingPipeline()
    with pipeline as p:
        # Access connection to trigger creation
        conn = p.connection
        assert conn is not None
    assert pipeline._conn is None
